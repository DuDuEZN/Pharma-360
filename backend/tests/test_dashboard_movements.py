"""Tableau de bord : période des mouvements, entrées de livraison et verrouillage."""

import asyncio
from datetime import date, datetime, timedelta
from decimal import Decimal
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from backend.api.v1 import settings as settings_api
from backend.core.database import get_db
from backend.core.security import get_current_user
from backend.main import app
from backend.models.base import Base as ModelBase
from backend.models.batch import Batch
from backend.models.movement import Movement
from backend.models.order import Delivery, DeliveryItem, Order
from backend.models.product import Product
from backend.modules.orders.service import DeliveryService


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
def manager_client(isolated_db):
    user = Mock()
    user.id = 1
    user.username = "gestionnaire"
    user.role = "manager"
    user.is_active = True
    app.dependency_overrides[get_current_user] = lambda: user
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.pop(get_current_user, None)


@pytest.fixture
def cashier_client(isolated_db):
    user = Mock()
    user.id = 2
    user.username = "caissiere"
    user.role = "cashier"
    user.is_active = True
    app.dependency_overrides[get_current_user] = lambda: user
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.pop(get_current_user, None)


def _seed_movements(session_maker, offsets_and_changes):
    async def seed():
        async with session_maker() as db:
            for offset, change in offsets_and_changes:
                db.add(
                    Movement(
                        type="purchase" if change > 0 else "sale",
                        reference_id=1,
                        reference_type="batch" if change > 0 else "sale",
                        old_quantity=0,
                        new_quantity=abs(change),
                        quantity_change=change,
                        created_at=datetime.combine(
                            date.today() - timedelta(days=offset), datetime.min.time()
                        ),
                    )
                )
            await db.commit()

    asyncio.run(seed())


def test_overview_movements_use_requested_period(manager_client, isolated_db):
    # Deux entrées dans la fenêtre demandée, une entrée et une sortie dehors.
    _seed_movements(
        isolated_db,
        [(2, 12), (3, -5), (10, 99), (40, 50)],
    )

    start = date.today() - timedelta(days=3)
    end = date.today() - timedelta(days=1)
    response = manager_client.get(
        "/api/v1/dashboard/overview",
        params={"start_date": start.isoformat(), "end_date": end.isoformat()},
    )
    assert response.status_code == 200
    movements = response.json()["movements"]

    assert movements["start_date"] == start.isoformat()
    assert movements["end_date"] == end.isoformat()
    assert movements["days"] == 3
    assert [day["date"] for day in movements["daily"]] == [
        start.isoformat(),
        (start + timedelta(days=1)).isoformat(),
        end.isoformat(),
    ]
    assert movements["totals"] == {"inbound": 12, "outbound": 5}


def test_overview_movements_default_to_fourteen_days(manager_client, isolated_db):
    _seed_movements(isolated_db, [(2, 7), (20, 100)])

    response = manager_client.get("/api/v1/dashboard/overview")
    assert response.status_code == 200
    movements = response.json()["movements"]
    assert movements["days"] == 14
    assert movements["daily"][0]["date"] == (date.today() - timedelta(days=13)).isoformat()
    assert movements["totals"]["inbound"] == 7


def _seed_untraced_batch(session_maker):
    async def seed():
        async with session_maker() as db:
            product = Product(name="Lot historique", price=5, cost_price=2, unit="unité")
            db.add(product)
            await db.flush()
            batch = Batch(
                product_id=product.id,
                batch_number="LOT-HISTORIQUE",
                quantity=30,
                initial_quantity=30,
                received_date=date.today() - timedelta(days=2),
                expiry_date=date.today() + timedelta(days=365),
            )
            db.add(batch)
            await db.commit()
            return batch.id, product.id

    return asyncio.run(seed())


def test_untraced_batch_counts_as_inbound_once(manager_client, isolated_db):
    batch_id, product_id = _seed_untraced_batch(isolated_db)

    start = date.today() - timedelta(days=3)
    end = date.today() - timedelta(days=1)
    params = {"start_date": start.isoformat(), "end_date": end.isoformat()}

    response = manager_client.get("/api/v1/dashboard/overview", params=params)
    assert response.status_code == 200
    assert response.json()["movements"]["totals"]["inbound"] == 30

    # Dès qu'un mouvement de lot existe, le lot n'est plus compté à part.
    async def trace():
        async with isolated_db() as db:
            db.add(
                Movement(
                    type="purchase",
                    reference_id=batch_id,
                    reference_type="batch",
                    product_id=product_id,
                    batch_id=batch_id,
                    old_quantity=0,
                    new_quantity=30,
                    quantity_change=30,
                    created_at=datetime.combine(
                        date.today() - timedelta(days=2), datetime.min.time()
                    ),
                )
            )
            await db.commit()

    asyncio.run(trace())
    response = manager_client.get("/api/v1/dashboard/overview", params=params)
    assert response.status_code == 200
    assert response.json()["movements"]["totals"]["inbound"] == 30


def _seed_delivery(session_maker):
    async def seed():
        async with session_maker() as db:
            product = Product(name="Produit livré", price=20, cost_price=10, unit="unité")
            db.add(product)
            await db.flush()

            order = Order(order_date=date.today(), status="pending")
            db.add(order)
            await db.flush()

            delivery = Delivery(
                order_id=order.id,
                reference="BL-TEST-1",
                delivery_date=date.today(),
                status="pending",
            )
            db.add(delivery)
            await db.flush()

            db.add(
                DeliveryItem(
                    delivery_id=delivery.id,
                    product_id=product.id,
                    quantity=15,
                    unit_price=Decimal("10.00"),
                    total_price=Decimal("150.00"),
                    received_quantity=15,
                    non_conforming_quantity=3,
                    batch_number="LOT-TEST-1",
                    expiry_date=date.today() + timedelta(days=365),
                )
            )
            await db.commit()
            return delivery.id, product.id

    return asyncio.run(seed())


def _delivery_state(session_maker, delivery_id, product_id):
    async def read():
        async with session_maker() as db:
            delivery = await db.get(Delivery, delivery_id)
            movements = (
                await db.execute(
                    select(Movement).where(Movement.product_id == product_id)
                )
            ).scalars().all()
            inbound = (
                await db.execute(select(Movement).where(Movement.quantity_change > 0))
            ).scalars().all()
            return delivery.status, delivery.stock_applied, movements, inbound

    return asyncio.run(read())


def test_delivery_validation_records_inbound_movement_once(isolated_db):
    delivery_id, product_id = _seed_delivery(isolated_db)

    async def validate():
        async with isolated_db() as db:
            return await DeliveryService.validate_delivery(db, delivery_id, user_id=1)

    asyncio.run(validate())

    status, stock_applied, movements, positive = _delivery_state(
        isolated_db, delivery_id, product_id
    )
    assert status == "delivered"
    assert stock_applied is True
    assert len(movements) == 1
    assert len(positive) == 1
    movement = movements[0]
    assert movement.type == "purchase"
    assert movement.reference_type == "batch"
    assert movement.old_quantity == 0
    assert movement.new_quantity == 12
    assert movement.quantity_change == 12
    assert movement.batch_id is not None

    # Un second passage (changement de statut) ne doit pas dupliquer l'entrée.
    async def reapply():
        async with isolated_db() as db:
            await DeliveryService.update_status(db, delivery_id, "delivered")

    asyncio.run(reapply())
    _, _, movements_after, _ = _delivery_state(isolated_db, delivery_id, product_id)
    assert len(movements_after) == 1


def test_security_settings_are_public_and_normalised(cashier_client, monkeypatch):
    defaults = cashier_client.get("/api/v1/settings/security")
    assert defaults.status_code == 200
    assert defaults.json() == {
        "session_lock": True,
        "session_timeout": 30,
        "lockout_duration": 15,
    }

    monkeypatch.setattr(
        settings_api,
        "_load_settings",
        lambda: {"session_lock": False, "session_timeout": "45", "lockout_duration": "oops"},
    )
    updated = cashier_client.get("/api/v1/settings/security")
    assert updated.status_code == 200
    assert updated.json() == {
        "session_lock": False,
        "session_timeout": 45,
        "lockout_duration": 15,
    }
