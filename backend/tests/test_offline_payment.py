"""Réconciliation idempotente des encaissements validés hors ligne."""

import asyncio
from datetime import datetime, timezone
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
from backend.models.cash_session import CashSession
from backend.models.offline_sale import OfflineSalePayment
from backend.models.sale import Sale
from backend.models.user import User


@pytest.fixture
def isolated_db():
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


@pytest.fixture
def client(isolated_db):
    user = Mock()
    user.id = 1
    user.username = "caissiere"
    user.role = "cashier"
    user.is_active = True
    app.dependency_overrides[get_current_user] = lambda: user
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.pop(get_current_user, None)


def _seed_pending_sale(session_maker):
    suffix = uuid4().hex[:10]

    async def seed():
        async with session_maker() as db:
            user = User(
                id=1,
                username=f"caissiere-{suffix}",
                email=f"caissiere-{suffix}@example.com",
                password_hash="not-used",
                role="cashier",
                is_active=True,
            )
            db.add(user)
            await db.flush()

            session = CashSession(
                user_id=1,
                status="open",
                opening_amount=0,
                opening_at=datetime.now(timezone.utc),
            )
            db.add(session)
            await db.flush()

            sale = Sale(
                sale_number=f"VTE-{suffix}",
                user_id=1,
                status="pending",
                subtotal=100,
                tax_amount=0,
                total=100,
            )
            db.add(sale)
            await db.commit()
            return sale.id

    return asyncio.run(seed())


def _state(session_maker, sale_id):
    async def read():
        async with session_maker() as db:
            sale = await db.get(Sale, sale_id)
            records = (await db.execute(select(OfflineSalePayment))).scalars().all()
            return sale.status, sale.payment_reference, len(records)

    return asyncio.run(read())


def test_offline_payment_is_reconciled_once(client, isolated_db):
    sale_id = _seed_pending_sale(isolated_db)
    payload = {
        "local_reference": "offline-20261129-abc12345",
        "sale_id": sale_id,
        "payment_method": "cash",
        "amount_paid": 100,
        "payment_date": "2026-11-29T18:00:00Z",
    }

    first = client.post("/api/v1/sales/reconcile-payment", json=payload)
    assert first.status_code == 200
    body = first.json()
    assert body["success"] is True
    assert body["already_reconciled"] is False
    assert body["sale_id"] == sale_id

    second = client.post("/api/v1/sales/reconcile-payment", json=payload)
    assert second.status_code == 200
    replay = second.json()
    assert replay["success"] is True
    assert replay["already_reconciled"] is True
    assert replay["sale_id"] == sale_id

    status, reference, record_count = _state(isolated_db, sale_id)
    assert status == "paid"
    assert reference == payload["local_reference"]
    assert record_count == 1
