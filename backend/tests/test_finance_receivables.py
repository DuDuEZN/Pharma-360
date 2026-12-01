"""Tests d'intégration des créances et encaissements (brique 2)."""

from __future__ import annotations

import asyncio
from datetime import date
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
    FinanceReceivable,
    FinanceReceivableCollection,
    FinanceTransaction,
    FinanceTransactionLine,
    FinanceWallet,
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
    user.id = 3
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


def _receivable(client, **overrides):
    payload = {
        "receivable_type": "CLIENT",
        "debtor": {"kind": "CLIENT", "name": "Client Awa"},
        "reference": "FACT-001",
        "original_amount": 100000,
        "issue_date": "2026-11-01",
        "due_date": "2026-12-15",
    }
    payload.update(overrides)
    response = client.post("/api/v1/finance/receivables", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def _integration(client, **overrides):
    payload = {
        "source_module": "insurance",
        "external_ref": "BORD-2026-11-001",
        "receivable_type": "INSURER",
        "debtor": {"kind": "INSURER", "external_id": 5, "name": "Mutuelle Z"},
        "reference": "Bordereau 2026-11",
        "original_amount": 100000,
        "issue_date": "2026-11-01",
        "due_date": "2026-12-15",
    }
    payload.update(overrides)
    return client.post("/api/v1/finance/integrations/receivable", json=payload)


def test_create_manual_receivable(client):
    receivable = _receivable(client)
    assert receivable["status"] == "OPEN"
    assert receivable["outstanding_amount"] == 100000
    assert receivable["account_code"] == "411000"
    assert receivable["is_overdue"] is False
    assert receivable["duplicate"] is False


def test_manual_creation_idempotent(client):
    payload = {
        "receivable_type": "OTHER",
        "debtor": {"kind": "OTHER", "name": "Avance caution"},
        "original_amount": 50000,
        "issue_date": "2026-11-10",
        "idempotency_key": "recv:manual:1",
    }
    first = client.post("/api/v1/finance/receivables", json=payload)
    assert first.status_code == 201
    replay = client.post("/api/v1/finance/receivables", json=payload)
    assert replay.status_code == 200
    assert replay.json()["duplicate"] is True
    assert replay.json()["id"] == first.json()["id"]

    conflict = client.post(
        "/api/v1/finance/receivables",
        json={**payload, "original_amount": 60000},
    )
    assert conflict.status_code == 409


def test_integration_upsert_preserves_collections(client):
    first = _integration(client, idempotency_key="recv:ins:1")
    assert first.status_code == 201, first.text
    receivable_id = first.json()["id"]

    replay = _integration(client, idempotency_key="recv:ins:1")
    assert replay.status_code == 200
    assert replay.json()["duplicate"] is True

    wallet = _wallet(client, "Banque", 0)
    collection = client.post(
        f"/api/v1/finance/receivables/{receivable_id}/collections",
        json={
            "wallet_id": wallet["id"],
            "amount": 30000,
            "collection_date": "2026-11-20",
            "method": "BANK",
        },
    )
    assert collection.status_code == 201, collection.text

    updated = _integration(
        client,
        idempotency_key="recv:ins:2",
        original_amount=120000,
        reference="Bordereau corrigé",
    )
    assert updated.status_code == 200, updated.text
    body = updated.json()
    assert body["updated"] is True
    assert body["original_amount"] == 120000
    assert body["collected_amount"] == 30000
    assert body["outstanding_amount"] == 90000
    assert body["status"] == "PARTIAL"

    refused = _integration(
        client,
        idempotency_key="recv:ins:3",
        original_amount=20000,
    )
    assert refused.status_code == 409
    assert refused.json()["detail"]["code"] == "receivable_amount_below_collected"


def test_partial_collection_with_write_off(client, isolated_db):
    wallet = _wallet(client, "Caisse", 0)
    receivable = _receivable(client)

    response = client.post(
        f"/api/v1/finance/receivables/{receivable['id']}/collections",
        json={
            "wallet_id": wallet["id"],
            "amount": 40000,
            "write_off_amount": 5000,
            "collection_date": "2026-11-25",
            "method": "CASH",
            "notes": "Retenue 5 % de l'assureur",
        },
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["amount"] == 40000
    assert body["write_off_amount"] == 5000

    detail = client.get(f"/api/v1/finance/receivables/{receivable['id']}").json()
    assert detail["collected_amount"] == 40000
    assert detail["written_off_amount"] == 5000
    assert detail["outstanding_amount"] == 55000
    assert detail["status"] == "PARTIAL"

    wallet_after = client.get(f"/api/v1/finance/wallets/{wallet['id']}").json()
    assert wallet_after["current_balance"] == 40000

    async def check_ledger():
        async with isolated_db() as db:
            transaction = await db.get(FinanceTransaction, body["transaction_id"])
            lines = (
                await db.execute(
                    select(FinanceTransactionLine).where(
                        FinanceTransactionLine.transaction_id == transaction.id
                    )
                )
            ).scalars().all()
            total_in = sum(
                (line.amount for line in lines if line.direction == "IN"), Decimal("0")
            )
            total_out = sum(
                (line.amount for line in lines if line.direction == "OUT"), Decimal("0")
            )
            return total_in, total_out, len(lines)

    total_in, total_out, line_count = asyncio.run(check_ledger())
    assert total_in == total_out == Decimal("45000.00")
    assert line_count == 3


def test_collection_cannot_exceed_outstanding(client):
    wallet = _wallet(client, "Caisse", 0)
    receivable = _receivable(client)
    response = client.post(
        f"/api/v1/finance/receivables/{receivable['id']}/collections",
        json={"wallet_id": wallet["id"], "amount": 120000},
    )
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "overpayment"
    assert (
        client.get(f"/api/v1/finance/wallets/{wallet['id']}").json()["current_balance"]
        == 0
    )


def test_full_collection_marks_paid(client):
    wallet = _wallet(client, "Caisse", 0)
    receivable = _receivable(client)
    first = client.post(
        f"/api/v1/finance/receivables/{receivable['id']}/collections",
        json={"wallet_id": wallet["id"], "amount": 60000},
    )
    assert first.status_code == 201

    second = client.post(
        f"/api/v1/finance/receivables/{receivable['id']}/collections",
        json={"wallet_id": wallet["id"], "amount": 40000},
    )
    assert second.status_code == 201

    detail = client.get(f"/api/v1/finance/receivables/{receivable['id']}").json()
    assert detail["status"] == "PAID"
    assert detail["outstanding_amount"] == 0
    assert detail["collected_amount"] == 100000

    extra = client.post(
        f"/api/v1/finance/receivables/{receivable['id']}/collections",
        json={"wallet_id": wallet["id"], "amount": 1000},
    )
    assert extra.status_code == 409
    assert extra.json()["detail"]["code"] == "receivable_paid"


def test_write_off_remaining_balance(client):
    wallet = _wallet(client, "Caisse", 0)
    receivable = _receivable(client)
    client.post(
        f"/api/v1/finance/receivables/{receivable['id']}/collections",
        json={"wallet_id": wallet["id"], "amount": 40000},
    )

    response = client.post(
        f"/api/v1/finance/receivables/{receivable['id']}/write-off",
        json={"amount": 60000, "reason": "Assureur insolvable"},
    )
    assert response.status_code == 201, response.text
    assert response.json()["method"] == "WRITE_OFF"

    detail = client.get(f"/api/v1/finance/receivables/{receivable['id']}").json()
    assert detail["written_off_amount"] == 60000
    assert detail["outstanding_amount"] == 0
    assert detail["status"] == "PAID"

    history = client.get(
        f"/api/v1/finance/receivables/{receivable['id']}/collections"
    ).json()
    assert history["total"] == 2


def test_collection_idempotent(client):
    wallet = _wallet(client, "Caisse", 0)
    receivable = _receivable(client)
    payload = {
        "wallet_id": wallet["id"],
        "amount": 25000,
        "idempotency_key": "collect:1",
    }
    first = client.post(
        f"/api/v1/finance/receivables/{receivable['id']}/collections", json=payload
    )
    assert first.status_code == 201
    replay = client.post(
        f"/api/v1/finance/receivables/{receivable['id']}/collections", json=payload
    )
    assert replay.status_code == 200
    assert replay.json()["duplicate"] is True
    assert replay.json()["id"] == first.json()["id"]

    wallet_after = client.get(f"/api/v1/finance/wallets/{wallet['id']}").json()
    assert wallet_after["current_balance"] == 25000

    conflict = client.post(
        f"/api/v1/finance/receivables/{receivable['id']}/collections",
        json={**payload, "amount": 30000},
    )
    assert conflict.status_code == 409


def test_cancel_only_without_collections(client):
    wallet = _wallet(client, "Caisse", 0)
    receivable = _receivable(client)
    cancelled = client.post(
        f"/api/v1/finance/receivables/{receivable['id']}/cancel",
        json={"reason": "Erreur de saisie"},
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "CANCELLED"
    assert cancelled.json()["outstanding_amount"] == 100000

    again = client.post(
        f"/api/v1/finance/receivables/{receivable['id']}/cancel", json={}
    )
    assert again.status_code == 409

    other = _receivable(client, reference="FACT-002")
    client.post(
        f"/api/v1/finance/receivables/{other['id']}/collections",
        json={"wallet_id": wallet["id"], "amount": 10000},
    )
    refused = client.post(
        f"/api/v1/finance/receivables/{other['id']}/cancel", json={}
    )
    assert refused.status_code == 409
    assert refused.json()["detail"]["code"] == "receivable_has_collections"


def test_list_filters_and_summary(client):
    client.post(
        "/api/v1/finance/receivables",
        json={
            "receivable_type": "CLIENT",
            "debtor": {"kind": "CLIENT", "name": "Client Ancien"},
            "reference": "OLD-1",
            "original_amount": 100000,
            "issue_date": "2026-10-01",
            "due_date": "2026-11-01",
        },
    )
    client.post(
        "/api/v1/finance/receivables",
        json={
            "receivable_type": "INSURER",
            "debtor": {"kind": "INSURER", "name": "Mutuelle Z"},
            "reference": "ASSUR-1",
            "original_amount": 250000,
            "issue_date": "2026-11-15",
            "due_date": "2026-12-15",
        },
    )
    client.post(
        "/api/v1/finance/receivables",
        json={
            "receivable_type": "OTHER",
            "debtor": {"kind": "OTHER", "name": "Caution"},
            "original_amount": 50000,
            "issue_date": "2026-11-20",
        },
    )

    overdue = client.get(
        "/api/v1/finance/receivables", params={"overdue": "true"}
    ).json()
    assert overdue["total"] == 1
    assert overdue["receivables"][0]["debtor_name"] == "Client Ancien"
    assert overdue["receivables"][0]["is_overdue"] is True
    assert overdue["receivables"][0]["days_overdue"] == (date.today() - date(2026, 11, 1)).days

    insurers = client.get(
        "/api/v1/finance/receivables", params={"receivable_type": "INSURER"}
    ).json()
    assert insurers["total"] == 1
    assert insurers["summary"]["by_type"]["INSURER"] == 250000

    search = client.get(
        "/api/v1/finance/receivables", params={"search": "Mutuelle"}
    ).json()
    assert search["total"] == 1

    everything = client.get("/api/v1/finance/receivables").json()
    assert everything["summary"]["outstanding"] == 400000
    assert everything["summary"]["overdue"] == 100000


def test_receivables_require_manager_role(client):
    app.dependency_overrides[get_current_user] = lambda: _user("seller")
    try:
        response = client.get("/api/v1/finance/receivables")
        assert response.status_code == 403
    finally:
        app.dependency_overrides[get_current_user] = lambda: _user()
