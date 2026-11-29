"""Tests de l'intégration e-MECeF / code MECeF-DGI.

Les appels à la plateforme DGI sont simulés : aucun appel réseau n'est fait
pendant les tests. Le code MECeF, le NIM et la chaîne QR proviennent de la
réponse de confirmation et ne sont jamais générés localement.
"""

import asyncio
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from backend.core.database import get_db
from backend.core.security import get_current_user
from backend.main import app
from backend.models.base import Base as ModelBase
from backend.models.product import Product
from backend.models.sale import Sale
from backend.models.sale_item import SaleItem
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
    user.role = "admin"
    user.is_active = True
    app.dependency_overrides[get_current_user] = lambda: user
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.pop(get_current_user, None)


def _seed_paid_sale(session_maker):
    suffix = uuid4().hex[:10]

    async def seed():
        async with session_maker() as db:
            user = User(
                username=f"vendeur-{suffix}",
                email=f"vendeur-{suffix}@example.com",
                password_hash="not-used",
                role="seller",
                is_active=True,
            )
            db.add(user)
            await db.flush()

            product = Product(
                name=f"Paracétamol {suffix}",
                code=f"P-{suffix}",
                price=100,
                cost_price=50,
                apply_tax=True,
                tax_rate=18,
            )
            db.add(product)
            await db.flush()

            sale = Sale(
                sale_number=f"VTE-{suffix}",
                user_id=user.id,
                status="paid",
                payment_method="cash",
                subtotal=100,
                tax_amount=18,
                total=118,
            )
            db.add(sale)
            await db.flush()

            line = SaleItem(
                sale_id=sale.id,
                product_id=product.id,
                quantity=1,
                unit_price=100,
                total_price=100,
                tax_rate=18,
                tax_amount=18,
            )
            db.add(line)
            await db.commit()
            return sale.id

    return asyncio.run(seed())


def _enabled_config():
    return {
        "emecef_enabled": True,
        "emecef_environment": "test",
        "emecef_api_token": "token-de-test",
        "emecef_ifu": "123456789",
        "emecef_nim": "NIM-PHARMACIE",
        "emecef_operator_name": "Caissière Test",
        "emecef_default_tax_group": "A",
        "emecef_tax_group_mapping": {"0": "A", "18": "B"},
        "emecef_invoice_type": "FV",
        "emecef_aib": "A",
    }


def test_issue_invoice_persists_dgi_security_elements(client, isolated_db, monkeypatch):
    from backend.modules.emecef import service as emecef_service

    sale_id = _seed_paid_sale(isolated_db)
    monkeypatch.setattr(emecef_service, "load_settings", lambda: dict(_enabled_config()))

    submitted = {
        "uid": "uid-dgi-001",
        "total": 118,
        "ta": 100,
        "tb": 18,
        "errorCode": None,
    }
    confirmed = {
        "dateTime": "2026-11-29T19:30:00",
        "qrCode": "QR-CODE-OFFICIEL-DGI",
        "codeMECeFDGI": "MECEF-2026-00000001",
        "counters": "1/1 FV",
        "nim": "NIM-PHARMACIE",
        "errorCode": None,
    }
    request_mock = AsyncMock(side_effect=[submitted, confirmed])
    monkeypatch.setattr(emecef_service.EmecefClient, "_request", request_mock)

    response = client.post(f"/api/v1/emecef/sales/{sale_id}/issue")
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["uid"] == "uid-dgi-001"
    assert data["code_mecef_dgi"] == "MECEF-2026-00000001"
    assert data["qr_code"] == "QR-CODE-OFFICIEL-DGI"
    assert data["nim"] == "NIM-PHARMACIE"
    assert data["counters"] == "1/1 FV"
    assert data["already_issued"] is False
    assert request_mock.await_count == 2

    # Un second appel ne doit ni recréer la facture ni recontacter la DGI.
    second = client.post(f"/api/v1/emecef/sales/{sale_id}/issue")
    assert second.status_code == 200, second.text
    assert second.json()["already_issued"] is True
    assert request_mock.await_count == 2

    reread = client.get(f"/api/v1/emecef/sales/{sale_id}/invoice")
    assert reread.status_code == 200, reread.text
    assert reread.json()["code_mecef_dgi"] == "MECEF-2026-00000001"


def test_invoice_payload_uses_dgi_tax_groups_and_payment_type(client, isolated_db, monkeypatch):
    from backend.modules.emecef import service as emecef_service

    sale_id = _seed_paid_sale(isolated_db)
    monkeypatch.setattr(emecef_service, "load_settings", lambda: dict(_enabled_config()))

    captured = {}

    async def fake_request(self, method, path, json_body=None):
        captured["method"] = method
        captured["path"] = path
        if method == "POST":
            captured["payload"] = json_body
            return {"uid": "uid-dgi-002", "total": 118}
        return {
            "codeMECeFDGI": "MECEF-2026-00000002",
            "qrCode": "QR-2",
            "nim": "NIM-PHARMACIE",
        }

    monkeypatch.setattr(emecef_service.EmecefClient, "_request", fake_request)

    response = client.post(f"/api/v1/emecef/sales/{sale_id}/issue")
    assert response.status_code == 200, response.text
    payload = captured["payload"]
    assert payload["type"] == "FV"
    assert payload["ifu"] == "123456789"
    assert payload["items"][0]["taxGroup"] == "B"
    assert payload["payment"] == [{"name": "ESPECES", "amount": 118}]


def test_config_endpoint_never_returns_token_in_clear(client, monkeypatch):
    from backend.modules.emecef import service as emecef_service

    store = {}

    def fake_save(data):
        store.clear()
        store.update(data)

    monkeypatch.setattr(emecef_service, "load_settings", lambda: dict(store))
    monkeypatch.setattr(emecef_service, "save_settings", fake_save)

    response = client.put(
        "/api/v1/emecef/config",
        json={
            "enabled": True,
            "environment": "test",
            "api_token": "jeton-super-secret",
            "ifu": "123456789",
        },
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["has_api_token"] is True
    assert data["api_token"] != "jeton-super-secret"
    assert store["emecef_api_token"] == "jeton-super-secret"

    reread = client.get("/api/v1/emecef/config")
    assert reread.status_code == 200, reread.text
    assert reread.json()["api_token"] != "jeton-super-secret"


def test_disabled_integration_returns_400(client, isolated_db, monkeypatch):
    from backend.modules.emecef import service as emecef_service

    sale_id = _seed_paid_sale(isolated_db)
    monkeypatch.setattr(
        emecef_service, "load_settings", lambda: {"emecef_enabled": False}
    )

    response = client.post(f"/api/v1/emecef/sales/{sale_id}/issue")
    assert response.status_code == 400
    assert "désactivée" in response.json()["detail"]
