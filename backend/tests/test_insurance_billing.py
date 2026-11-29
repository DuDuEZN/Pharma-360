"""Tests de non-régression de la facturation assureur.

Vérifient notamment que ``POST /insurance/invoices/generate`` retourne une
facture immédiatement sérialisable, avec ses lignes et le nom de l'assureur.

La base est isolée en mémoire : ces tests ne doivent pas polluer la base
partagée utilisée par les autres suites.
"""

import asyncio
from datetime import date, timedelta
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from backend.core.database import get_db
from backend.core.security import get_current_user
from backend.main import app
from backend.models.base import Base as ModelBase
from backend.models.insurance import InsuranceStructure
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
def client_with_auth(isolated_db):
    mock_user = Mock()
    mock_user.id = 1
    mock_user.username = "testuser"
    mock_user.role = "admin"
    mock_user.is_active = True

    app.dependency_overrides[get_current_user] = lambda: mock_user
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.pop(get_current_user, None)


def _seed_insurance_sale(session_maker):
    """Crée une vente assurée non encore facturée dans la base isolée."""
    suffix = uuid4().hex[:10]

    async def seed():
        async with session_maker() as db:
            user = User(
                username=f"billing-{suffix}",
                email=f"billing-{suffix}@example.com",
                password_hash="not-used",
                role="seller",
                is_active=True,
            )
            db.add(user)
            await db.flush()

            structure = InsuranceStructure(
                name=f"Assureur test {suffix}",
                code=f"ASS-{suffix}",
                is_active=True,
            )
            db.add(structure)
            await db.flush()

            sale = Sale(
                sale_number=f"VTE-{suffix}",
                user_id=user.id,
                insurance_structure_id=structure.id,
                is_insurance_sale=True,
                insurance_amount=80,
                patient_amount=20,
                subtotal=100,
                total=100,
                status="paid",
            )
            db.add(sale)
            await db.commit()
            return structure.id, sale.id

    return asyncio.run(seed())


def test_generate_insurance_invoice_returns_loaded_lines(client_with_auth, isolated_db):
    structure_id, sale_id = _seed_insurance_sale(isolated_db)
    today = date.today()

    response = client_with_auth.post(
        "/api/v1/insurance/invoices/generate",
        json={
            "insurance_structure_id": structure_id,
            "period_start": (today - timedelta(days=1)).isoformat(),
            "period_end": (today + timedelta(days=1)).isoformat(),
            "notes": "Facture de test",
        },
    )

    assert response.status_code == 201, response.text
    data = response.json()
    assert data["insurance_structure_id"] == structure_id
    assert data["structure_name"].startswith("Assureur test")
    assert data["total_amount"] == 80
    assert [line["sale_id"] for line in data["lines"]] == [sale_id]
    assert data["lines"][0]["insurance_amount"] == 80


def test_generated_invoice_blocks_duplicate_sale(client_with_auth, isolated_db):
    structure_id, _ = _seed_insurance_sale(isolated_db)
    today = date.today()
    payload = {
        "insurance_structure_id": structure_id,
        "period_start": (today - timedelta(days=1)).isoformat(),
        "period_end": (today + timedelta(days=1)).isoformat(),
    }

    first = client_with_auth.post("/api/v1/insurance/invoices/generate", json=payload)
    assert first.status_code == 201, first.text

    second = client_with_auth.post("/api/v1/insurance/invoices/generate", json=payload)
    assert second.status_code == 400
    assert "non facturée" in second.json()["detail"]


def test_generate_invoice_rejects_unknown_structure(client_with_auth, isolated_db):
    today = date.today()
    response = client_with_auth.post(
        "/api/v1/insurance/invoices/generate",
        json={
            "insurance_structure_id": 999_999,
            "period_start": today.isoformat(),
            "period_end": today.isoformat(),
        },
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "Assureur introuvable"
