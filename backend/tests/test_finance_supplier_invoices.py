"""Tests d'intégration des factures fournisseurs (brique 4)."""

from __future__ import annotations

import asyncio
from decimal import Decimal
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from backend.core.database import get_db
from backend.core.security import get_current_user
from backend.main import app
from backend.models.base import Base as ModelBase
from backend.modules.finance.models import (
    FinanceSupplierInvoice,
    FinanceSupplierPayment,
    FinanceTransaction,
    FinanceTransactionLine,
)


@pytest.fixture
def isolated_db():
    import backend.modules.finance.models  # noqa: F401

    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    session_maker = async_sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False, autoflush=False
    )

    async def prepare():
        async with engine.begin() as connection:
            await connection.run_sync(ModelBase.metadata.create_all)

    asyncio.run(prepare())

    async def override_get_db():
        async with session_maker() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    app.dependency_overrides[get_db] = override_get_db
    yield session_maker
    app.dependency_overrides.pop(get_db, None)
    asyncio.run(engine.dispose())


def _user(role: str = "manager") -> Mock:
    user = Mock()
    user.id = 4
    user.username = "gerant"
    user.role = role
    user.is_active = True
    return user


@pytest.fixture
def client(isolated_db):
    app.dependency_overrides[get_current_user] = lambda: _user()
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.pop(get_current_user, None)


def _wallet(client, name="Caisse", balance=0):
    response = client.post(
        "/api/v1/finance/wallets",
        json={"name": name, "wallet_type": "CASH", "opening_balance": balance},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _invoice(client, **overrides):
    payload = {
        "supplier_name": "Grossiste Pharma",
        "reference": "FF-2026-001",
        "original_amount": 100000,
        "issue_date": "2026-11-01",
        "due_date": "2026-11-30",
        "description": "Achat de médicaments",
    }
    payload.update(overrides)
    return client.post("/api/v1/finance/supplier-invoices", json=payload)


def _pay(client, invoice_id, wallet_id, amount, **overrides):
    payload = {
        "wallet_id": wallet_id,
        "amount": amount,
        "payment_date": "2026-11-15",
        "method": "CASH",
    }
    payload.update(overrides)
    return client.post(
        f"/api/v1/finance/supplier-invoices/{invoice_id}/payments", json=payload
    )


def test_create_invoice_records_payable_without_touching_wallet(client, isolated_db):
    wallet = _wallet(client, "Caisse", 500000)

    response = _invoice(client)
    assert response.status_code == 201, response.text
    invoice = response.json()
    assert invoice["supplier_name"] == "Grossiste Pharma"
    assert invoice["original_amount"] == 100000
    assert invoice["paid_amount"] == 0
    assert invoice["outstanding_amount"] == 100000
    assert invoice["status"] == "OPEN"
    assert invoice["account_code"] == "600000"

    wallet_after = client.get(f"/api/v1/finance/wallets/{wallet['id']}").json()
    assert wallet_after["current_balance"] == 500000

    async def check_ledger():
        async with isolated_db() as db:
            transaction = await db.get(FinanceTransaction, invoice["transaction_id"])
            lines = (
                (
                    await db.execute(
                        select(FinanceTransactionLine).where(
                            FinanceTransactionLine.transaction_id == transaction.id
                        )
                    )
                )
                .scalars()
                .all()
            )
            return transaction.transaction_type, [
                (line.account_kind, line.direction, line.amount) for line in lines
            ]

    transaction_type, lines = asyncio.run(check_ledger())
    assert transaction_type == "SUPPLIER_INVOICE"
    assert ("EXPENSE", "IN", Decimal("100000.00")) in lines
    assert ("PAYABLE", "OUT", Decimal("100000.00")) in lines


def test_partial_then_full_payment(client, isolated_db):
    wallet = _wallet(client, "Caisse", 500000)
    invoice = _invoice(client).json()

    partial = _pay(client, invoice["id"], wallet["id"], 40000)
    assert partial.status_code == 201, partial.text
    assert partial.json()["amount"] == 40000
    assert partial.json()["wallet_name"] == "Caisse"

    after_partial = client.get(
        f"/api/v1/finance/supplier-invoices/{invoice['id']}"
    ).json()
    assert after_partial["status"] == "PARTIAL"
    assert after_partial["paid_amount"] == 40000
    assert after_partial["outstanding_amount"] == 60000
    assert (
        client.get(f"/api/v1/finance/wallets/{wallet['id']}").json()[
            "current_balance"
        ]
        == 460000
    )

    final = _pay(
        client, invoice["id"], wallet["id"], 60000, reference="VIR-002", method="BANK"
    )
    assert final.status_code == 201, final.text

    after_full = client.get(
        f"/api/v1/finance/supplier-invoices/{invoice['id']}"
    ).json()
    assert after_full["status"] == "PAID"
    assert after_full["paid_amount"] == 100000
    assert after_full["outstanding_amount"] == 0
    assert (
        client.get(f"/api/v1/finance/wallets/{wallet['id']}").json()[
            "current_balance"
        ]
        == 400000
    )

    payments = client.get(
        f"/api/v1/finance/supplier-invoices/{invoice['id']}/payments"
    ).json()
    assert payments["total"] == 2

    async def check_ledger():
        async with isolated_db() as db:
            transaction = await db.get(FinanceTransaction, final.json()["transaction_id"])
            lines = (
                (
                    await db.execute(
                        select(FinanceTransactionLine).where(
                            FinanceTransactionLine.transaction_id == transaction.id
                        )
                    )
                )
                .scalars()
                .all()
            )
            total_in = sum(
                (line.amount for line in lines if line.direction == "IN"),
                Decimal("0"),
            )
            total_out = sum(
                (line.amount for line in lines if line.direction == "OUT"),
                Decimal("0"),
            )
            return (
                transaction.transaction_type,
                total_in,
                total_out,
                {(line.account_kind, line.direction) for line in lines},
            )

    transaction_type, total_in, total_out, kinds = asyncio.run(check_ledger())
    assert transaction_type == "SUPPLIER_PAYMENT"
    assert total_in == total_out == Decimal("60000.00")
    assert kinds == {("WALLET", "OUT"), ("PAYABLE", "IN")}


def test_overpayment_and_inactive_wallet_are_refused(client):
    wallet = _wallet(client, "Caisse", 500000)
    invoice = _invoice(client).json()

    over = _pay(client, invoice["id"], wallet["id"], 100001)
    assert over.status_code == 409
    assert over.json()["detail"]["code"] == "overpayment"
    assert (
        client.get(f"/api/v1/finance/supplier-invoices/{invoice['id']}").json()[
            "paid_amount"
        ]
        == 0
    )

    client.patch(f"/api/v1/finance/wallets/{wallet['id']}", json={"is_active": False})
    inactive = _pay(client, invoice["id"], wallet["id"], 1000)
    assert inactive.status_code == 409
    assert inactive.json()["detail"]["code"] == "wallet_inactive"


def test_supplier_invoice_idempotency(client):
    wallet = _wallet(client, "Caisse", 500000)
    payload = {
        "supplier_name": "Grossiste Pharma",
        "original_amount": 80000,
        "issue_date": "2026-11-02",
        "idempotency_key": "supplier-invoice:manual:1",
    }
    first = client.post("/api/v1/finance/supplier-invoices", json=payload)
    assert first.status_code == 201, first.text
    replay = client.post("/api/v1/finance/supplier-invoices", json=payload)
    assert replay.status_code == 200
    assert replay.json()["duplicate"] is True
    assert replay.json()["id"] == first.json()["id"]

    conflict = client.post(
        "/api/v1/finance/supplier-invoices",
        json={**payload, "original_amount": 90000},
    )
    assert conflict.status_code == 409
    assert conflict.json()["detail"]["code"] == "idempotency_payload_mismatch"

    payment_payload = {
        "wallet_id": wallet["id"],
        "amount": 30000,
        "payment_date": "2026-11-16",
        "idempotency_key": "supplier-payment:1",
    }
    payment = client.post(
        f"/api/v1/finance/supplier-invoices/{first.json()['id']}/payments",
        json=payment_payload,
    )
    assert payment.status_code == 201, payment.text
    payment_replay = client.post(
        f"/api/v1/finance/supplier-invoices/{first.json()['id']}/payments",
        json=payment_payload,
    )
    assert payment_replay.status_code == 200
    assert payment_replay.json()["duplicate"] is True
    assert payment_replay.json()["id"] == payment.json()["id"]
    assert (
        client.get(f"/api/v1/finance/supplier-invoices/{first.json()['id']}").json()[
            "paid_amount"
        ]
        == 30000
    )


def test_integration_upsert_preserves_payments(client):
    wallet = _wallet(client, "Caisse", 500000)
    base = {
        "source_module": "purchases",
        "external_ref": "PO-2026-77",
        "supplier_name": "Laboratoire Z",
        "original_amount": 200000,
        "issue_date": "2026-11-03",
        "idempotency_key": "supplier-invoice:purchases:PO-2026-77",
    }
    created = client.post("/api/v1/finance/integrations/supplier-invoice", json=base)
    assert created.status_code == 201, created.text
    invoice = created.json()
    assert invoice["source_module"] == "purchases"
    assert invoice["external_ref"] == "PO-2026-77"

    _pay(client, invoice["id"], wallet["id"], 50000)

    # Rejeu strict de la même requête : aucune écriture supplémentaire.
    replay = client.post("/api/v1/finance/integrations/supplier-invoice", json=base)
    assert replay.status_code == 200
    assert replay.json()["duplicate"] is True

    # Correction de montant : nouvelle reconnaissance, paiements conservés.
    correction = client.post(
        "/api/v1/finance/integrations/supplier-invoice",
        json={
            **base,
            "original_amount": 180000,
            "idempotency_key": "supplier-invoice:purchases:PO-2026-77:v2",
        },
    )
    assert correction.status_code == 200, correction.text
    body = correction.json()
    assert body["updated"] is True
    assert body["original_amount"] == 180000
    assert body["paid_amount"] == 50000
    assert body["outstanding_amount"] == 130000
    assert body["status"] == "PARTIAL"

    too_low = client.post(
        "/api/v1/finance/integrations/supplier-invoice",
        json={
            **base,
            "original_amount": 40000,
            "idempotency_key": "supplier-invoice:purchases:PO-2026-77:v3",
        },
    )
    assert too_low.status_code == 409
    assert too_low.json()["detail"]["code"] == "supplier_invoice_amount_below_paid"


def test_cancel_invoice(client, isolated_db):
    wallet = _wallet(client, "Caisse", 500000)
    invoice = _invoice(client).json()

    cancelled = client.post(
        f"/api/v1/finance/supplier-invoices/{invoice['id']}/cancel",
        json={"reason": "Facture erronée"},
    )
    assert cancelled.status_code == 200, cancelled.text
    body = cancelled.json()
    assert body["status"] == "CANCELLED"
    assert body["cancelled_transaction_id"] is not None

    again = client.post(
        f"/api/v1/finance/supplier-invoices/{invoice['id']}/cancel", json={}
    )
    assert again.status_code == 409
    assert again.json()["detail"]["code"] == "already_cancelled"

    paid_invoice = _invoice(client, reference="FF-2026-002").json()
    _pay(client, paid_invoice["id"], wallet["id"], 10000)
    refused = client.post(
        f"/api/v1/finance/supplier-invoices/{paid_invoice['id']}/cancel", json={}
    )
    assert refused.status_code == 409
    assert refused.json()["detail"]["code"] == "supplier_invoice_has_payments"

    async def check_reversal():
        async with isolated_db() as db:
            original = await db.get(FinanceTransaction, invoice["transaction_id"])
            reversal = await db.get(
                FinanceTransaction, body["cancelled_transaction_id"]
            )
            return original.status, reversal.transaction_type

    original_status, reversal_type = asyncio.run(check_reversal())
    assert original_status == "REVERSED"
    assert reversal_type == "REVERSAL"


def test_list_filters_and_summary(client):
    wallet = _wallet(client, "Caisse", 500000)
    open_invoice = _invoice(
        client,
        supplier_name="Grossiste A",
        reference="A-1",
        original_amount=50000,
        issue_date="2026-10-01",
        due_date="2026-11-10",
    ).json()
    _invoice(
        client,
        supplier_name="Grossiste B",
        reference="B-1",
        original_amount=90000,
        issue_date="2026-12-05",
        due_date="2027-01-05",
    )
    paid_invoice = _invoice(
        client,
        supplier_name="Grossiste A",
        reference="A-2",
        original_amount=30000,
        issue_date="2026-11-20",
    ).json()
    _pay(client, paid_invoice["id"], wallet["id"], 30000)

    everything = client.get("/api/v1/finance/supplier-invoices").json()
    assert everything["total"] == 3
    assert everything["summary"]["count"] == 2
    assert everything["summary"]["outstanding"] == 140000

    overdue = client.get(
        "/api/v1/finance/supplier-invoices", params={"overdue": True}
    ).json()
    assert overdue["total"] == 1
    assert overdue["invoices"][0]["id"] == open_invoice["id"]
    assert overdue["summary"]["overdue"] == 50000

    supplier_a = client.get(
        "/api/v1/finance/supplier-invoices",
        params={"search": "A-2"},
    ).json()
    assert supplier_a["total"] == 1
    assert supplier_a["invoices"][0]["status"] == "PAID"

    december = client.get(
        "/api/v1/finance/supplier-invoices",
        params={"from": "2026-12-01", "to": "2026-12-31"},
    ).json()
    assert december["total"] == 1
    assert december["summary"]["outstanding"] == 90000
    assert december["summary"]["by_supplier"] == {"Grossiste B": 90000}

    status_partial = client.get(
        "/api/v1/finance/supplier-invoices", params={"status": "PARTIAL"}
    ).json()
    assert status_partial["total"] == 0


def test_supplier_invoices_require_manager_role(client):
    app.dependency_overrides[get_current_user] = lambda: _user("seller")
    try:
        assert client.get("/api/v1/finance/supplier-invoices").status_code == 403
    finally:
        app.dependency_overrides[get_current_user] = lambda: _user()
