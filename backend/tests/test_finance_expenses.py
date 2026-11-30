"""Tests d'intégration des catégories et dépenses courantes (brique 3)."""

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
    FinanceCategory,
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


def _category(client, name="Loyer", account_code=None, category_type="EXPENSE"):
    payload = {"name": name, "category_type": category_type}
    if account_code:
        payload["account_code"] = account_code
    response = client.post("/api/v1/finance/categories", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def _expense(client, wallet_id, category_id, **overrides):
    payload = {
        "wallet_id": wallet_id,
        "category_id": category_id,
        "amount": 25000,
        "expense_date": "2026-11-10",
        "beneficiary": "Propriétaire",
        "payment_method": "CASH",
        "reference": "DEP-001",
        "description": "Loyer du mois",
    }
    payload.update(overrides)
    return client.post("/api/v1/finance/expenses", json=payload)


def test_create_list_and_duplicate_category(client):
    created = _category(client, "Loyer", account_code="622000")
    assert created["name"] == "Loyer"
    assert created["account_code"] == "622000"
    assert created["is_system"] is False

    listing = client.get("/api/v1/finance/categories").json()
    assert listing["total"] == 1
    assert listing["categories"][0]["id"] == created["id"]

    duplicate = client.post(
        "/api/v1/finance/categories", json={"name": "loyer", "category_type": "EXPENSE"}
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["detail"]["code"] == "category_exists"

    income = _category(client, "Subvention", category_type="INCOME")
    assert income["category_type"] == "INCOME"
    expenses_only = client.get(
        "/api/v1/finance/categories", params={"category_type": "EXPENSE"}
    ).json()
    assert expenses_only["total"] == 1


def test_update_and_delete_category(client, isolated_db):
    category = _category(client, "Fournitures")
    updated = client.patch(
        f"/api/v1/finance/categories/{category['id']}",
        json={"name": "Fournitures de bureau", "account_code": "604000"},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["name"] == "Fournitures de bureau"
    assert updated.json()["account_code"] == "604000"

    deactivated = client.patch(
        f"/api/v1/finance/categories/{category['id']}", json={"is_active": False}
    )
    assert deactivated.status_code == 200
    assert deactivated.json()["is_active"] is False
    visible = client.get("/api/v1/finance/categories").json()
    assert visible["total"] == 0
    all_categories = client.get(
        "/api/v1/finance/categories", params={"include_inactive": True}
    ).json()
    assert all_categories["total"] == 1

    deleted = client.delete(f"/api/v1/finance/categories/{category['id']}")
    assert deleted.status_code == 204

    # Une catégorie proposée par défaut est protégée contre la suppression.
    async def add_system_category() -> int:
        async with isolated_db() as db:
            row = FinanceCategory(
                name="Loyer système", category_type="EXPENSE", is_system=True
            )
            db.add(row)
            await db.commit()
            await db.refresh(row)
            return row.id

    system_id = asyncio.run(add_system_category())
    refused = client.delete(f"/api/v1/finance/categories/{system_id}")
    assert refused.status_code == 409
    assert refused.json()["detail"]["code"] == "category_system"


def test_expense_debits_wallet_and_ledger_is_balanced(client, isolated_db):
    wallet = _wallet(client, "Caisse", 100000)
    category = _category(client, "Loyer", account_code="622000")

    response = _expense(client, wallet["id"], category["id"], amount=25000)
    assert response.status_code == 201, response.text
    expense = response.json()
    assert expense["amount"] == 25000
    assert expense["status"] == "POSTED"
    assert expense["category_name"] == "Loyer"
    assert expense["wallet_name"] == "Caisse"
    assert expense["account_code"] == "622000"

    wallet_after = client.get(f"/api/v1/finance/wallets/{wallet['id']}").json()
    assert wallet_after["current_balance"] == 75000

    async def check_ledger():
        async with isolated_db() as db:
            transaction = await db.get(FinanceTransaction, expense["transaction_id"])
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
            return total_in, total_out, len(lines), transaction.transaction_type

    total_in, total_out, line_count, transaction_type = asyncio.run(check_ledger())
    assert total_in == total_out == Decimal("25000.00")
    assert line_count == 2
    assert transaction_type == "EXPENSE"


def test_expense_idempotent(client):
    wallet = _wallet(client, "Caisse", 100000)
    category = _category(client, "Loyer")
    payload = {
        "wallet_id": wallet["id"],
        "category_id": category["id"],
        "amount": 15000,
        "expense_date": "2026-11-12",
        "idempotency_key": "expense:1",
    }
    first = client.post("/api/v1/finance/expenses", json=payload)
    assert first.status_code == 201, first.text
    replay = client.post("/api/v1/finance/expenses", json=payload)
    assert replay.status_code == 200
    assert replay.json()["duplicate"] is True
    assert replay.json()["id"] == first.json()["id"]

    wallet_after = client.get(f"/api/v1/finance/wallets/{wallet['id']}").json()
    assert wallet_after["current_balance"] == 85000

    conflict = client.post(
        "/api/v1/finance/expenses", json={**payload, "amount": 16000}
    )
    assert conflict.status_code == 409
    assert conflict.json()["detail"]["code"] == "idempotency_payload_mismatch"


def test_expense_insufficient_funds(client):
    wallet = _wallet(client, "Caisse", 10000)
    category = _category(client, "Transport")
    response = _expense(client, wallet["id"], category["id"], amount=20000)
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "insufficient_funds"
    assert (
        client.get(f"/api/v1/finance/wallets/{wallet['id']}").json()[
            "current_balance"
        ]
        == 10000
    )
    assert client.get("/api/v1/finance/expenses").json()["total"] == 0


def test_expense_reverse_restores_balance(client):
    wallet = _wallet(client, "Caisse", 100000)
    category = _category(client, "Loyer")
    expense = _expense(client, wallet["id"], category["id"], amount=30000).json()

    reversed_response = client.post(
        f"/api/v1/finance/expenses/{expense['id']}/reverse",
        json={"reason": "Erreur de montant"},
    )
    assert reversed_response.status_code == 200, reversed_response.text
    body = reversed_response.json()
    assert body["status"] == "REVERSED"
    assert body["reversal_transaction_id"] is not None

    wallet_after = client.get(f"/api/v1/finance/wallets/{wallet['id']}").json()
    assert wallet_after["current_balance"] == 100000

    again = client.post(
        f"/api/v1/finance/expenses/{expense['id']}/reverse", json={}
    )
    assert again.status_code == 409
    assert again.json()["detail"]["code"] == "already_reversed"


def test_expense_list_filters_and_summary(client):
    wallet = _wallet(client, "Caisse", 500000)
    loyer = _category(client, "Loyer")
    transport = _category(client, "Transport")
    _expense(
        client,
        wallet["id"],
        loyer["id"],
        amount=100000,
        expense_date="2026-10-05",
        reference="LOY-10",
    )
    _expense(
        client,
        wallet["id"],
        loyer["id"],
        amount=100000,
        expense_date="2026-11-05",
        reference="LOY-11",
    )
    reversed_expense = _expense(
        client,
        wallet["id"],
        transport["id"],
        amount=30000,
        expense_date="2026-11-08",
        reference="TRA-11",
    ).json()
    client.post(
        f"/api/v1/finance/expenses/{reversed_expense['id']}/reverse", json={}
    )

    everything = client.get("/api/v1/finance/expenses").json()
    assert everything["total"] == 3
    assert everything["summary"]["total"] == 200000
    assert everything["summary"]["count"] == 2
    assert everything["summary"]["by_category"]["Loyer"] == 200000

    november = client.get(
        "/api/v1/finance/expenses",
        params={"from": "2026-11-01", "to": "2026-11-30"},
    ).json()
    assert november["total"] == 2
    assert november["summary"]["total"] == 100000

    by_category = client.get(
        "/api/v1/finance/expenses", params={"category_id": transport["id"]}
    ).json()
    assert by_category["total"] == 1
    assert by_category["summary"]["total"] == 0

    reversed_only = client.get(
        "/api/v1/finance/expenses", params={"status": "REVERSED"}
    ).json()
    assert reversed_only["total"] == 1
    assert reversed_only["summary"]["total"] == 30000

    search = client.get(
        "/api/v1/finance/expenses", params={"search": "LOY-11"}
    ).json()
    assert search["total"] == 1


def test_expense_requires_active_category_and_wallet(client):
    wallet = _wallet(client, "Caisse", 100000)
    category = _category(client, "Loyer")
    client.patch(
        f"/api/v1/finance/categories/{category['id']}", json={"is_active": False}
    )
    inactive_category = _expense(client, wallet["id"], category["id"])
    assert inactive_category.status_code == 409
    assert inactive_category.json()["detail"]["code"] == "category_inactive"

    active_category = _category(client, "Transport")
    client.patch(f"/api/v1/finance/wallets/{wallet['id']}", json={"is_active": False})
    inactive_wallet = _expense(client, wallet["id"], active_category["id"])
    assert inactive_wallet.status_code == 409
    assert inactive_wallet.json()["detail"]["code"] == "wallet_inactive"


def test_category_in_use_cannot_be_deleted(client):
    wallet = _wallet(client, "Caisse", 100000)
    category = _category(client, "Loyer")
    _expense(client, wallet["id"], category["id"])
    response = client.delete(f"/api/v1/finance/categories/{category['id']}")
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "category_in_use"


def test_expenses_require_manager_role(client):
    app.dependency_overrides[get_current_user] = lambda: _user("seller")
    try:
        assert client.get("/api/v1/finance/expenses").status_code == 403
        assert client.get("/api/v1/finance/categories").status_code == 403
    finally:
        app.dependency_overrides[get_current_user] = lambda: _user()
