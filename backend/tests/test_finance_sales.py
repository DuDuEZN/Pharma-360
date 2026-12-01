"""Tests d'intégration des ventes dans la gestion financière (brique 5)."""

from __future__ import annotations

import asyncio
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from backend.core.database import get_db
from backend.core.security import get_current_user
from backend.main import app
from backend.models.base import Base as ModelBase
from backend.models.sale import Sale
from backend.models.user import User
from backend.modules.finance.models import (
    FinanceReceivable,
    FinanceSale,
    FinanceTransaction,
    FinanceWallet,
)
from backend.modules.finance.schemas import FinanceSaleIn
from backend.modules.finance.services import SalesService
from backend.modules.sales.finance_bridge import build_payload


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
    user.id = 7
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


def _payload(**overrides) -> dict:
    payload = {
        "sale_external_id": 1,
        "sale_number": "SALE-2026-001",
        "sale_date": "2026-11-20",
        "payment_method": "CASH",
        "total_amount": 10000,
        "paid_amount": 10000,
        "client_credit_amount": 0,
        "insurance_amount": 0,
        "customer_external_id": 11,
        "customer_name": "Awa Client",
        "source": "LIVE",
    }
    payload.update(overrides)
    return payload


def _record(session_maker, **overrides):
    payload = FinanceSaleIn(**_payload(**overrides))

    async def run():
        async with session_maker() as db:
            data = await SalesService.record(db, payload, actor=_user())
            await db.commit()
            return data

    return asyncio.run(run())


def _count(session_maker, model):
    async def run():
        async with session_maker() as db:
            return len((await db.execute(select(model))).scalars().all())

    return asyncio.run(run())


def _wallet_balance(session_maker, wallet_type="CASH"):
    async def run():
        async with session_maker() as db:
            wallet = await db.scalar(
                select(FinanceWallet).where(FinanceWallet.wallet_type == wallet_type)
            )
            return None if wallet is None else wallet.current_balance

    return asyncio.run(run())


def _receivables(session_maker):
    async def run():
        async with session_maker() as db:
            return (
                await db.execute(
                    select(FinanceReceivable).order_by(FinanceReceivable.id)
                )
            ).scalars().all()

    return asyncio.run(run())


def test_cash_sale_credits_wallet(isolated_db):
    data = _record(isolated_db)

    assert data["duplicate"] is False
    assert data["paid_amount"] == 10000
    assert data["client_credit_amount"] == 0
    assert data["insurance_amount"] == 0
    assert _wallet_balance(isolated_db) == Decimal("10000.00")
    assert _count(isolated_db, FinanceSale) == 1
    assert _count(isolated_db, FinanceReceivable) == 0


def test_credit_sale_creates_client_receivable(isolated_db):
    data = _record(
        isolated_db,
        sale_external_id=2,
        sale_number="SALE-2026-002",
        payment_method="CREDIT",
        total_amount=4154,
        paid_amount=0,
        client_credit_amount=4154,
    )

    assert data["wallet_id"] is None
    assert _wallet_balance(isolated_db) is None
    receivables = _receivables(isolated_db)
    assert len(receivables) == 1
    assert receivables[0].receivable_type == "CLIENT"
    assert receivables[0].outstanding_amount == Decimal("4154.00")
    assert receivables[0].external_ref == "sale-2-client"


def test_insurance_sale_receipts_patient_part_and_insurer_receivable(isolated_db):
    data = _record(
        isolated_db,
        sale_external_id=3,
        sale_number="SALE-2026-003",
        payment_method="CASH",
        total_amount=4071,
        paid_amount=1149,
        client_credit_amount=0,
        insurance_amount=2922,
        insurer_external_id=5,
        insurer_name="Mutuelle Z",
    )

    assert data["paid_amount"] == 1149
    assert _wallet_balance(isolated_db) == Decimal("1149.00")
    receivables = _receivables(isolated_db)
    assert len(receivables) == 1
    assert receivables[0].receivable_type == "INSURER"
    assert receivables[0].outstanding_amount == Decimal("2922.00")
    assert receivables[0].debtor_name == "Mutuelle Z"


def test_credit_insurance_sale_splits_client_and_insurer(isolated_db):
    _record(
        isolated_db,
        sale_external_id=4,
        sale_number="SALE-2026-004",
        payment_method="CREDIT",
        total_amount=4071,
        paid_amount=0,
        client_credit_amount=1149,
        insurance_amount=2922,
        insurer_external_id=5,
        insurer_name="Mutuelle Z",
    )

    receivables = _receivables(isolated_db)
    assert {item.receivable_type for item in receivables} == {"CLIENT", "INSURER"}
    assert {item.receivable_type: item.outstanding_amount for item in receivables} == {
        "CLIENT": Decimal("1149.00"),
        "INSURER": Decimal("2922.00"),
    }


def test_sale_recording_is_idempotent(isolated_db):
    first = _record(isolated_db)
    second = _record(isolated_db)

    assert first["duplicate"] is False
    assert second["duplicate"] is True
    assert _count(isolated_db, FinanceSale) == 1
    assert _count(isolated_db, FinanceTransaction) == 1
    assert _wallet_balance(isolated_db) == Decimal("10000.00")


def test_unbalanced_amounts_are_rejected():
    with pytest.raises(Exception):
        FinanceSaleIn(**_payload(paid_amount=9000))


def test_list_sales_summary_via_api(client, isolated_db):
    _record(isolated_db)
    _record(
        isolated_db,
        sale_external_id=2,
        sale_number="SALE-2026-002",
        payment_method="CREDIT",
        total_amount=4154,
        paid_amount=0,
        client_credit_amount=4154,
    )

    response = client.get("/api/v1/finance/sales")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total"] == 2
    assert body["summary"]["total_sales"] == 14154.0
    assert body["summary"]["total_received"] == 10000.0
    assert body["summary"]["total_credit"] == 4154.0
    assert body["summary"]["count"] == 2

    filtered = client.get("/api/v1/finance/sales", params={"payment_method": "CREDIT"})
    assert filtered.status_code == 200
    assert filtered.json()["total"] == 1


def _seed_paid_sales(session_maker):
    suffix = uuid4().hex[:8]

    async def seed():
        async with session_maker() as db:
            user = User(
                username=f"sales-{suffix}",
                email=f"sales-{suffix}@example.com",
                password_hash="not-used",
                role="seller",
                is_active=True,
            )
            db.add(user)
            await db.flush()

            db.add_all(
                [
                    Sale(
                        sale_number=f"CASH-{suffix}",
                        user_id=user.id,
                        status="paid",
                        total=10000,
                        payment_method="cash",
                    ),
                    Sale(
                        sale_number=f"CREDIT-{suffix}",
                        user_id=user.id,
                        status="paid",
                        total=4000,
                        payment_method="credit",
                    ),
                    Sale(
                        sale_number=f"INS-{suffix}",
                        user_id=user.id,
                        status="paid",
                        total=5000,
                        is_insurance_sale=True,
                        insurance_amount=3500,
                        patient_amount=1500,
                        payment_method="cash",
                    ),
                ]
            )
            await db.commit()

    asyncio.run(seed())


def test_backfill_imports_paid_sales_once(client, isolated_db):
    _seed_paid_sales(isolated_db)

    first = client.post("/api/v1/sales/finance-sync")
    assert first.status_code == 200, first.text
    assert first.json()["scanned"] == 3
    assert first.json()["created"] == 3
    assert first.json()["failed"] == 0

    second = client.post("/api/v1/sales/finance-sync")
    assert second.status_code == 200, second.text
    assert second.json()["created"] == 0
    assert second.json()["already_present"] == 3

    body = client.get("/api/v1/finance/sales").json()
    assert body["total"] == 3
    assert body["summary"]["total_sales"] == 19000.0
    assert body["summary"]["total_received"] == 11500.0
    assert body["summary"]["total_credit"] == 4000.0
    assert body["summary"]["total_insurance"] == 3500.0

    receivables = client.get("/api/v1/finance/receivables").json()
    by_type = {
        item["receivable_type"]: item["outstanding_amount"]
        for item in receivables["receivables"]
    }
    assert by_type == {"CLIENT": 4000.0, "INSURER": 3500.0}


def test_bridge_builds_payload_for_credit_sale():
    sale = SimpleNamespace(
        id=42,
        sale_number="SALE-42",
        total=Decimal("2500.00"),
        is_insurance_sale=False,
        insurance_amount=Decimal("0.00"),
        payment_method="credit",
        payment_reference=None,
        customer_id=3,
        customer=None,
        insurance_structure_id=None,
        insurance_structure=None,
        insured_customer_name="Client test",
        insurer_snapshot=None,
        payment_date=None,
        created_at=None,
    )

    payload = build_payload(sale, source="BACKFILL")

    assert payload.payment_method == "CREDIT"
    assert payload.paid_amount == Decimal("0.00")
    assert payload.client_credit_amount == Decimal("2500.00")
    assert payload.insurance_amount == Decimal("0.00")
    assert payload.source == "BACKFILL"
