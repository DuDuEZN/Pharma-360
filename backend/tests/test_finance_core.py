"""Tests d'intégration du socle finance et de la brique portefeuilles/journal."""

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
from backend.modules import get_module
from backend.modules.finance.models import (
    FinanceTransaction,
    FinanceTransactionLine,
    FinanceWallet,
)


@pytest.fixture
def isolated_db():
    # Enregistre les tables fin_* dans les métadonnées avant create_all.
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
    user.id = 2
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


def _create_wallet(client, name, balance=0, wallet_type="CASH"):
    response = client.post(
        "/api/v1/finance/wallets",
        json={
            "name": name,
            "wallet_type": wallet_type,
            "opening_balance": balance,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _db_state(session_maker, wallet_id):
    async def query():
        async with session_maker() as db:
            wallet = await db.get(FinanceWallet, wallet_id)
            lines = (
                await db.execute(
                    select(FinanceTransactionLine).where(
                        FinanceTransactionLine.wallet_id == wallet_id
                    )
                )
            ).scalars().all()
            net = sum(
                (line.amount if line.direction == "IN" else -line.amount for line in lines),
                Decimal("0.00"),
            )
            return wallet.current_balance, net, len(lines)

    return asyncio.run(query())


def test_finance_module_registered():
    module = get_module("finance")
    assert module is not None
    assert module.license_feature == "finance"
    assert module.enabled is True


def test_finance_flag_parsing(monkeypatch):
    from backend.modules.registry import _module_flag

    monkeypatch.setenv("MODULE_FINANCE_ENABLED", "false")
    assert _module_flag("finance") is False
    monkeypatch.setenv("MODULE_FINANCE_ENABLED", "on")
    assert _module_flag("finance") is True
    monkeypatch.delenv("MODULE_FINANCE_ENABLED", raising=False)
    assert _module_flag("finance") is True


def test_health_is_public(client):
    response = client.get("/api/v1/finance/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["module"] == "finance"
    assert body["currency"] == "XOF"


def test_finance_requires_manager_role(client):
    app.dependency_overrides[get_current_user] = lambda: _user("cashier")
    try:
        response = client.get("/api/v1/finance/wallets")
        assert response.status_code == 403
    finally:
        app.dependency_overrides[get_current_user] = lambda: _user()


def test_wallet_creation_and_duplicate_name(client):
    wallet = _create_wallet(client, "Caisse comptoir", 50000)
    assert wallet["current_balance"] == 50000
    assert wallet["opening_balance"] == 50000

    duplicate = client.post(
        "/api/v1/finance/wallets",
        json={"name": "Caisse comptoir", "wallet_type": "CASH"},
    )
    assert duplicate.status_code == 409

    listing = client.get("/api/v1/finance/wallets")
    assert listing.status_code == 200
    assert listing.json()["total_balance"] == 50000


def test_adjustment_updates_balance_and_is_idempotent(client, isolated_db):
    wallet = _create_wallet(client, "Coffre", 100000)

    payload = {
        "amount": 25000,
        "reason": "Apport du gérant",
        "idempotency_key": "adjust:1",
    }
    first = client.post(
        f"/api/v1/finance/wallets/{wallet['id']}/adjustment", json=payload
    )
    assert first.status_code == 201, first.text
    assert first.json()["new_balance"] == 125000
    assert first.json()["duplicate"] is False

    replay = client.post(
        f"/api/v1/finance/wallets/{wallet['id']}/adjustment", json=payload
    )
    assert replay.status_code == 200
    assert replay.json()["duplicate"] is True
    assert replay.json()["new_balance"] == 125000

    conflicting = client.post(
        f"/api/v1/finance/wallets/{wallet['id']}/adjustment",
        json={**payload, "amount": 30000},
    )
    assert conflicting.status_code == 409

    balance, net, line_count = _db_state(isolated_db, wallet["id"])
    assert float(balance) == 125000
    assert float(net) == 25000
    assert line_count == 1  # une seule ligne portefeuille par ajustement


def test_adjustment_cannot_make_balance_negative(client):
    wallet = _create_wallet(client, "Caisse", 10000)
    response = client.post(
        f"/api/v1/finance/wallets/{wallet['id']}/adjustment",
        json={"amount": -20000, "reason": "Erreur de saisie"},
    )
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "insufficient_funds"


def test_transfer_is_atomic_with_fee(client, isolated_db):
    source = _create_wallet(client, "Caisse", 100000)
    target = _create_wallet(client, "Banque", 0, wallet_type="BANK")

    response = client.post(
        "/api/v1/finance/transfers",
        json={
            "from_wallet_id": source["id"],
            "to_wallet_id": target["id"],
            "amount": 40000,
            "fee_amount": 1000,
            "reference": "TR-001",
        },
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["amount"] == 40000
    assert body["fee_amount"] == 1000
    assert body["from_wallet_name"] == "Caisse"
    assert body["to_wallet_name"] == "Banque"

    source_after = client.get(f"/api/v1/finance/wallets/{source['id']}").json()
    target_after = client.get(f"/api/v1/finance/wallets/{target['id']}").json()
    assert source_after["current_balance"] == 59000
    assert target_after["current_balance"] == 40000

    # Invariant : solde = ouverture + net du journal.
    source_balance, source_net, _ = _db_state(isolated_db, source["id"])
    assert float(source_balance) == 59000
    assert float(source_net) == -41000

    async def check_balanced():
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
            return total_in, total_out

    total_in, total_out = asyncio.run(check_balanced())
    assert total_in == total_out == Decimal("41000.00")


def test_transfer_insufficient_funds(client):
    source = _create_wallet(client, "Caisse", 5000)
    target = _create_wallet(client, "Coffre", 0, wallet_type="SAFE")

    response = client.post(
        "/api/v1/finance/transfers",
        json={
            "from_wallet_id": source["id"],
            "to_wallet_id": target["id"],
            "amount": 6000,
        },
    )
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "insufficient_funds"

    assert (
        client.get(f"/api/v1/finance/wallets/{source['id']}").json()["current_balance"]
        == 5000
    )


def test_transfer_idempotent_replay(client):
    source = _create_wallet(client, "Caisse", 100000)
    target = _create_wallet(client, "Mobile Money", 0, wallet_type="MOBILE_MONEY")
    payload = {
        "from_wallet_id": source["id"],
        "to_wallet_id": target["id"],
        "amount": 20000,
        "idempotency_key": "transfer:42",
    }

    first = client.post("/api/v1/finance/transfers", json=payload)
    assert first.status_code == 201, first.text

    replay = client.post("/api/v1/finance/transfers", json=payload)
    assert replay.status_code == 200
    assert replay.json()["duplicate"] is True
    assert replay.json()["id"] == first.json()["id"]

    assert (
        client.get(f"/api/v1/finance/wallets/{source['id']}").json()["current_balance"]
        == 80000
    )
    assert (
        client.get(f"/api/v1/finance/wallets/{target['id']}").json()["current_balance"]
        == 20000
    )

    conflict = client.post(
        "/api/v1/finance/transfers", json={**payload, "amount": 30000}
    )
    assert conflict.status_code == 409


def test_transfer_cancel_reverses_balances(client):
    source = _create_wallet(client, "Caisse", 100000)
    target = _create_wallet(client, "Coffre", 0, wallet_type="SAFE")
    transfer = client.post(
        "/api/v1/finance/transfers",
        json={
            "from_wallet_id": source["id"],
            "to_wallet_id": target["id"],
            "amount": 25000,
            "fee_amount": 500,
        },
    ).json()

    response = client.post(
        f"/api/v1/finance/transfers/{transfer['id']}/cancel",
        json={"reason": "Mauvais portefeuille"},
    )
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "CANCELLED"

    assert (
        client.get(f"/api/v1/finance/wallets/{source['id']}").json()["current_balance"]
        == 100000
    )
    assert (
        client.get(f"/api/v1/finance/wallets/{target['id']}").json()["current_balance"]
        == 0
    )

    again = client.post(
        f"/api/v1/finance/transfers/{transfer['id']}/cancel",
        json={"reason": "Doublon"},
    )
    assert again.status_code == 409


def test_wallet_movements_are_filtered(client):
    source = _create_wallet(client, "Caisse", 100000)
    target = _create_wallet(client, "Coffre", 0, wallet_type="SAFE")
    client.post(
        "/api/v1/finance/transfers",
        json={
            "from_wallet_id": source["id"],
            "to_wallet_id": target["id"],
            "amount": 15000,
            "transfer_date": "2026-11-15",
        },
    )

    response = client.get(
        f"/api/v1/finance/wallets/{source['id']}/movements",
        params={"from": "2026-11-01", "to": "2026-11-30"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["movements"][0]["signed_amount"] == -15000

    empty = client.get(
        f"/api/v1/finance/wallets/{source['id']}/movements",
        params={"from": "2026-12-01", "to": "2026-12-31"},
    )
    assert empty.json()["total"] == 0
