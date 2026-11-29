"""Client et service d'émission de factures normalisées e-MECeF.

La DGI Bénin publie l'API ``e-MCF 1.0`` :
- ``POST /api/invoice`` crée une demande et renvoie un ``uid`` ;
- ``PUT /api/invoice/{uid}/confirm`` renvoie le code MECeF/DGI, le NIM,
  les compteurs et la chaîne QR officielle.

Aucun code fiscal n'est généré localement : toutes les données de sécurité
proviennent de la DGI et sont conservées telles quelles.
"""

import json
import os
from datetime import datetime, timezone
from typing import Any, Dict, Optional

import httpx
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from ...core.settings_store import load_settings, save_settings
from ...models.emecef import EmecefInvoice
from ...models.sale import Sale
from ...models.sale_item import SaleItem
from .schemas import (
    EmecefConfigResponse,
    EmecefConfigUpdate,
    EmecefConnectionTest,
    EmecefIssueResponse,
    TOKEN_MASK,
)

TEST_BASE_URL = "https://developper.impots.bj/sygmef-emcf"
PRODUCTION_BASE_URL = "https://sygmef.impots.bj/emcf"

INVOICE_TYPES = {"FV", "FA", "EV", "EA"}
TAX_GROUPS = {"A", "B", "C", "D", "E", "F"}
AIB_GROUPS = {"A", "B"}
ENVIRONMENTS = {"test", "production"}

PAYMENT_METHOD_MAP = {
    "cash": "ESPECES",
    "especes": "ESPECES",
    "card": "CARTEBANCAIRE",
    "creditcard": "CARTEBANCAIRE",
    "bank_card": "CARTEBANCAIRE",
    "mobile": "MOBILEMONEY",
    "mobile_money": "MOBILEMONEY",
    "orange_money": "MOBILEMONEY",
    "mtn_money": "MOBILEMONEY",
    "bank_transfer": "VIREMENT",
    "transfer": "VIREMENT",
    "check": "CHEQUES",
    "cheque": "CHEQUES",
    "credit": "CREDIT",
}

DEFAULT_TAX_GROUP_MAP = {"0": "A", "18": "B"}


class EmecefError(Exception):
    """Erreur bloquante d'intégration avec la plateforme e-MECeF."""

    def __init__(
        self,
        message: str,
        status_code: int = 502,
        payload: Optional[Dict[str, Any]] = None,
    ):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.payload = payload or {}


def get_config() -> Dict[str, Any]:
    """Lit la configuration e-MECeF (jeton masqué pour l'affichage)."""
    data = load_settings()
    environment = str(data.get("emecef_environment") or "test").strip().lower()
    if environment not in ENVIRONMENTS:
        environment = "test"

    default_base_url = TEST_BASE_URL if environment == "test" else PRODUCTION_BASE_URL
    base_url = os.getenv("EMECEF_BASE_URL") or data.get("emecef_base_url") or default_base_url
    token = os.getenv("EMECEF_API_TOKEN") or data.get("emecef_api_token") or ""

    tax_map = data.get("emecef_tax_group_mapping") or DEFAULT_TAX_GROUP_MAP
    if isinstance(tax_map, str):
        try:
            tax_map = json.loads(tax_map)
        except ValueError:
            tax_map = DEFAULT_TAX_GROUP_MAP
    if not isinstance(tax_map, dict):
        tax_map = DEFAULT_TAX_GROUP_MAP

    return {
        "enabled": bool(data.get("emecef_enabled", False)),
        "environment": environment,
        "base_url": str(base_url).rstrip("/"),
        "api_token": token,
        "has_api_token": bool(token),
        "ifu": str(data.get("emecef_ifu") or data.get("pharmacy_tax_id") or ""),
        "nim": str(data.get("emecef_nim") or ""),
        "operator_name": str(data.get("emecef_operator_name") or ""),
        "operator_id": str(data.get("emecef_operator_id") or ""),
        "default_tax_group": str(data.get("emecef_default_tax_group") or "A"),
        "invoice_type": str(data.get("emecef_invoice_type") or "FV"),
        "aib": str(data.get("emecef_aib") or "A"),
        "payment_reference": str(data.get("emecef_payment_reference") or ""),
        "tax_group_mapping": tax_map,
    }


def public_config() -> EmecefConfigResponse:
    config = get_config()
    return EmecefConfigResponse(
        enabled=config["enabled"],
        environment=config["environment"],
        base_url=config["base_url"],
        ifu=config["ifu"],
        nim=config["nim"],
        operator_name=config["operator_name"],
        operator_id=config["operator_id"],
        default_tax_group=config["default_tax_group"]
        if config["default_tax_group"] in TAX_GROUPS
        else "A",
        invoice_type=config["invoice_type"]
        if config["invoice_type"] in INVOICE_TYPES
        else "FV",
        aib=config["aib"] if config["aib"] in AIB_GROUPS else "A",
        payment_reference=config["payment_reference"],
        has_api_token=config["has_api_token"],
        api_token=TOKEN_MASK if config["has_api_token"] else "",
    )


def update_config(payload: EmecefConfigUpdate) -> EmecefConfigResponse:
    """Met à jour les réglages e-MECeF sans jamais révéler le jeton."""
    data = load_settings()
    field_map = {
        "enabled": "emecef_enabled",
        "environment": "emecef_environment",
        "ifu": "emecef_ifu",
        "nim": "emecef_nim",
        "operator_name": "emecef_operator_name",
        "operator_id": "emecef_operator_id",
        "default_tax_group": "emecef_default_tax_group",
        "invoice_type": "emecef_invoice_type",
        "aib": "emecef_aib",
        "payment_reference": "emecef_payment_reference",
    }
    for field, key in field_map.items():
        value = getattr(payload, field)
        if value is not None:
            data[key] = value

    if payload.api_token is not None and payload.api_token != TOKEN_MASK:
        data["emecef_api_token"] = payload.api_token.strip()

    data["updated_at"] = datetime.utcnow().isoformat()
    save_settings(data)
    return public_config()


class EmecefClient:
    """Client HTTP de l'API e-MCF ; toutes les requêtes passent par le backend."""

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        self.config = config or get_config()
        if not self.config.get("api_token"):
            raise EmecefError(
                "Jeton API e-MECeF non configuré (Paramètres > e-MECeF)", 400
            )

    def _headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.config['api_token']}",
            "Accept": "application/json",
        }

    async def _request(
        self,
        method: str,
        path: str,
        json_body: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        try:
            async with httpx.AsyncClient(
                base_url=self.config["base_url"],
                timeout=httpx.Timeout(15.0),
                headers=self._headers(),
            ) as client:
                response = await client.request(
                    method,
                    path,
                    json=json_body if json_body is not None else None,
                )
        except httpx.HTTPError as exc:
            raise EmecefError(f"Connexion e-MECeF impossible : {exc}", 502) from exc

        try:
            payload = response.json() if response.content else {}
        except ValueError:
            payload = {"raw": response.text}

        if not isinstance(payload, dict):
            payload = {"raw": str(payload)}
        error_desc = payload.get("errorDesc") or payload.get("errorCode")
        if response.status_code >= 400 or error_desc:
            raise EmecefError(
                f"e-MECeF : {error_desc or 'requête refusée'}",
                response.status_code,
                payload,
            )
        return payload

    async def get_status(self) -> Dict[str, Any]:
        return await self._request("GET", "/api/info/status")

    async def get_tax_groups(self) -> Dict[str, Any]:
        return await self._request("GET", "/api/info/taxGroups")

    async def get_invoice_types(self) -> Any:
        return await self._request("GET", "/api/info/invoiceTypes")

    async def get_payment_types(self) -> Any:
        return await self._request("GET", "/api/info/paymentTypes")

    async def submit_invoice(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        return await self._request("POST", "/api/invoice", payload)

    async def confirm_invoice(self, uid: str) -> Dict[str, Any]:
        return await self._request("PUT", f"/api/invoice/{uid}/confirm")


def _integer_amount(value: Any) -> int:
    try:
        return int(round(float(value or 0)))
    except (TypeError, ValueError):
        return 0


def _payment_name(method: Optional[str]) -> str:
    key = str(method or "").strip().lower().replace("-", "_")
    return PAYMENT_METHOD_MAP.get(key, "AUTRE")


def _tax_group(rate: Any, config: Dict[str, Any]) -> str:
    mapping = config.get("tax_group_mapping") or DEFAULT_TAX_GROUP_MAP
    try:
        normalized = f"{float(rate or 0):g}"
    except (TypeError, ValueError):
        normalized = "0"
    group = str(mapping.get(normalized) or config.get("default_tax_group") or "A")
    return group if group in TAX_GROUPS else "A"


def build_invoice_request(
    sale: Sale,
    config: Dict[str, Any],
    *,
    idempotency_key: Optional[str] = None,
) -> Dict[str, Any]:
    """Convertit une vente payée en ``InvoiceRequestDataDto`` DGI."""
    items = []
    for line in sale.items:
        product = getattr(line, "product", None)
        items.append(
            {
                "code": str(getattr(product, "code", None) or line.product_id),
                "name": str(getattr(product, "name", None) or f"Article {line.product_id}")[:200],
                "price": _integer_amount(line.unit_price),
                "quantity": float(line.quantity or 0),
                "taxGroup": _tax_group(line.tax_rate, config),
            }
        )

    customer = getattr(sale, "customer", None)
    client = {}
    if customer is not None:
        candidate = {
            "ifu": getattr(customer, "tax_id", None) or getattr(customer, "ifu", None) or "",
            "name": getattr(customer, "name", None) or "",
            "contact": getattr(customer, "phone", None) or "",
            "address": getattr(customer, "address", None) or "",
        }
        client = {key: str(value) for key, value in candidate.items() if value}

    invoice_type = str(config.get("invoice_type") or "FV")
    if invoice_type not in INVOICE_TYPES:
        invoice_type = "FV"
    aib = str(config.get("aib") or "A")
    if aib not in AIB_GROUPS:
        aib = "A"

    total = _integer_amount(sale.total)
    method = _payment_name(sale.payment_method)
    if sale.is_insurance_sale and _integer_amount(sale.insurance_amount) > 0:
        insurance_part = _integer_amount(sale.insurance_amount)
        patient_part = total - insurance_part
        payments = [
            {"name": "CREDIT", "amount": insurance_part},
            {"name": method, "amount": max(patient_part, 0)},
        ]
    else:
        payments = [{"name": method, "amount": total}]

    prefix = str(config.get("payment_reference") or "").strip()
    reference = str(idempotency_key or sale.sale_number)
    if prefix:
        reference = f"{prefix}-{reference}"

    request: Dict[str, Any] = {
        "ifu": config.get("ifu") or "",
        "aib": aib,
        "type": invoice_type,
        "items": items,
        "operator": {
            "id": config.get("operator_id") or str(sale.user_id),
            "name": config.get("operator_name")
            or getattr(getattr(sale, "user", None), "username", None)
            or "Caisse",
        },
        "payment": payments,
        "reference": reference[:120],
    }
    if client:
        request["client"] = client
    return request


def _response(
    record: EmecefInvoice, sale: Sale, *, already_issued: bool = False
) -> EmecefIssueResponse:
    totals = record.totals_dict()
    return EmecefIssueResponse(
        sale_id=record.sale_id,
        sale_number=sale.sale_number,
        uid=record.uid,
        status=record.status,
        already_issued=already_issued,
        code_mecef_dgi=record.code_mecef_dgi,
        nim=record.nim,
        counters=record.counters,
        qr_code=record.qr_code,
        date_time=record.date_time,
        totals=totals if isinstance(totals, dict) else {},
        error_code=record.error_code,
        error_desc=record.error_desc,
    )


async def test_connection() -> EmecefConnectionTest:
    """Vérifie le jeton et remonte les référentiels publics de la DGI."""
    client = EmecefClient()
    status = await client.get_status()
    tax_groups: Dict[str, Any] = {}
    invoice_types: list = []
    payment_types: list = []

    async def load_tax_groups():
        nonlocal tax_groups
        tax_groups = await client.get_tax_groups()

    async def load_invoice_types():
        invoice_types.extend(await client.get_invoice_types() or [])

    async def load_payment_types():
        payment_types.extend(await client.get_payment_types() or [])

    for loader in (load_tax_groups, load_invoice_types, load_payment_types):
        try:
            await loader()
        except EmecefError:
            # Les référentiels sont facultatifs pour un test de connexion.
            pass
    return EmecefConnectionTest(
        status=bool(status.get("status")),
        version=status.get("version"),
        ifu=status.get("ifu"),
        nim=status.get("nim"),
        tokenValid=status.get("tokenValid"),
        serverDateTime=status.get("serverDateTime"),
        emcfList=status.get("emcfList") or [],
        taxGroups=tax_groups or None,
        invoiceTypes=invoice_types,
        paymentTypes=payment_types,
    )


async def issue_sale_invoice(
    db,
    sale_id: int,
    *,
    idempotency_key: Optional[str] = None,
) -> EmecefIssueResponse:
    """Émet (une seule fois) la facture normalisée d'une vente payée."""
    config = get_config()
    if not config["enabled"]:
        raise EmecefError("L'intégration e-MECeF est désactivée", 400)
    client = EmecefClient(config)

    result = await db.execute(
        select(Sale)
        .options(
            selectinload(Sale.items).selectinload(SaleItem.product),
            selectinload(Sale.customer),
            selectinload(Sale.user),
        )
        .where(Sale.id == sale_id)
    )
    sale = result.scalar_one_or_none()
    if sale is None:
        raise EmecefError("Vente introuvable", 404)
    if sale.status not in {"paid", "completed"}:
        raise EmecefError(
            f"La vente doit être encaissée avant certification (statut : {sale.status})",
            409,
        )

    existing_result = await db.execute(
        select(EmecefInvoice).where(EmecefInvoice.sale_id == sale_id)
    )
    record = existing_result.scalar_one_or_none()
    if record and record.status == "confirmed":
        return _response(record, sale, already_issued=True)

    if record and record.uid and record.status == "pending":
        uid = record.uid
        submitted = record.response_dict()
    else:
        request_payload = build_invoice_request(
            sale, config, idempotency_key=idempotency_key
        )
        submitted = await client.submit_invoice(request_payload)
        uid = submitted.get("uid")
        if not uid:
            raise EmecefError(
                submitted.get("errorDesc") or "La DGI n'a pas renvoyé d'identifiant de facture",
                502,
                submitted,
            )
        expected_total = _integer_amount(sale.total)
        dgi_total = _integer_amount(submitted.get("total"))
        if dgi_total and abs(dgi_total - expected_total) > 1:
            raise EmecefError(
                f"Total DGI ({dgi_total}) différent du total caisse ({expected_total})",
                409,
                submitted,
            )

        record = record or EmecefInvoice(sale_id=sale_id)
        record.uid = str(uid)
        record.reference = request_payload.get("reference")
        record.status = "pending"
        record.totals = EmecefInvoice.dumps(submitted)
        record.request_payload = EmecefInvoice.dumps(request_payload)
        record.response_payload = EmecefInvoice.dumps(submitted)
        db.add(record)
        # Persiste l'uid avant la confirmation : si la DGI coupe la connexion
        # après la soumission, un nouvel appel reprendra ce même uid au lieu
        # de créer une seconde facture.
        await db.commit()

    security = await client.confirm_invoice(str(uid))
    code = security.get("codeMECeFDGI")
    if not code:
        raise EmecefError(
            security.get("errorDesc") or "La DGI n'a pas renvoyé le code MECeF/DGI",
            502,
            security,
        )

    response_payload = dict(record.response_dict() or submitted)
    response_payload["securityElements"] = security
    record.status = "confirmed"
    record.code_mecef_dgi = str(code)
    record.nim = security.get("nim") or config.get("nim") or None
    record.counters = security.get("counters")
    record.qr_code = security.get("qrCode")
    record.date_time = security.get("dateTime")
    record.error_code = security.get("errorCode")
    record.error_desc = security.get("errorDesc")
    record.response_payload = EmecefInvoice.dumps(response_payload)
    record.confirmed_at = datetime.now(timezone.utc)
    await db.flush()
    return _response(record, sale)


async def get_sale_invoice(db, sale_id: int) -> EmecefIssueResponse:
    """Renvoie la certification déjà obtenue pour une vente."""
    result = await db.execute(
        select(Sale)
        .options(selectinload(Sale.items).selectinload(SaleItem.product))
        .where(Sale.id == sale_id)
    )
    sale = result.scalar_one_or_none()
    if sale is None:
        raise EmecefError("Vente introuvable", 404)
    record_result = await db.execute(
        select(EmecefInvoice).where(EmecefInvoice.sale_id == sale_id)
    )
    record = record_result.scalar_one_or_none()
    if record is None:
        raise EmecefError("Aucune facture e-MECeF pour cette vente", 404)
    return _response(record, sale, already_issued=True)
