"""Pont entre les ventes du monolithe et le module Gestion financière.

Ce fichier est volontairement situé dans le module ``sales`` : il connaît le
modèle ``Sale`` du monolithe et transmet au module finance un instantané de
montants déjà validés. Le module finance reste ainsi autonome et ne dépend
d'aucune table métier de la caisse.
"""

from __future__ import annotations

import os
from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ...core.logging import get_logger
from ...models.sale import Sale
from ..finance.models import FinanceSale
from ..finance.schemas import FinanceSaleIn
from ..finance.services.sales import SalesService

logger = get_logger(__name__)

MONEY_QUANT = Decimal("0.01")

PAYMENT_METHOD_MAP = {
    "cash": "CASH",
    "especes": "CASH",
    "espèces": "CASH",
    "bank": "BANK",
    "banque": "BANK",
    "virement": "BANK",
    "transfer": "BANK",
    "card": "CARD",
    "carte": "CARD",
    "mobile": "MOBILE_MONEY",
    "mobile_money": "MOBILE_MONEY",
    "mobile money": "MOBILE_MONEY",
    "momo": "MOBILE_MONEY",
    "mtn": "MOBILE_MONEY",
    "moov": "MOBILE_MONEY",
    "other": "OTHER",
    "autre": "OTHER",
    "credit": "CREDIT",
    "crédit": "CREDIT",
}


def module_enabled() -> bool:
    raw = os.getenv("MODULE_FINANCE_ENABLED")
    if raw is None:
        return True
    return raw.strip().lower() not in {"0", "false", "no", "off", "disabled"}


def _money(value) -> Decimal:
    try:
        return Decimal(str(value or 0)).quantize(MONEY_QUANT)
    except Exception:  # noqa: BLE001 - une vente invalide est signalée à l'appelant
        return Decimal("0.00")


def normalize_payment_method(value: Optional[str], *, paid: bool = True) -> str:
    raw = (value or "").strip().lower()
    mapped = PAYMENT_METHOD_MAP.get(raw)
    if mapped:
        return mapped
    # Moyen inconnu mais de l'argent a été reçu : on ne le perd pas, il part
    # dans le portefeuille « Autre ». Sans encaissement, la vente est à crédit.
    return "OTHER" if paid else "CREDIT"


def _sale_date(sale) -> date:
    value = getattr(sale, "payment_date", None) or getattr(sale, "created_at", None)
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.today()


def _customer_name(sale) -> Optional[str]:
    try:
        customer = sale.customer
    except Exception:  # noqa: BLE001 - relation non chargée : repli sur le snapshot
        customer = None
    if customer is not None:
        name = getattr(customer, "name", None)
        if name:
            return name
    return getattr(sale, "insured_customer_name", None)


def _insurer_name(sale) -> Optional[str]:
    try:
        structure = sale.insurance_structure
    except Exception:  # noqa: BLE001 - relation non chargée : repli sur le snapshot
        structure = None
    if structure is not None:
        name = getattr(structure, "name", None)
        if name:
            return name
    return getattr(sale, "insurer_snapshot", None)


def build_payload(sale, *, source: str = "LIVE") -> FinanceSaleIn:
    """Construit l'instantané financier d'une vente validée.

    La règle « crédit / assurance » reste ici, au plus près de la vente : le
    module finance reçoit ensuite des parts déjà calculées.
    """
    total = _money(getattr(sale, "total", 0))
    if total <= 0:
        raise ValueError("Le montant de la vente est nul.")

    is_insurance = bool(getattr(sale, "is_insurance_sale", False))
    insurance = _money(getattr(sale, "insurance_amount", 0)) if is_insurance else Decimal("0.00")
    if is_insurance:
        patient = (total - insurance).quantize(MONEY_QUANT)
        if patient < 0:
            raise ValueError("La part assurance dépasse le montant de la vente.")
    else:
        patient = total

    raw_method = getattr(sale, "payment_method", None)
    is_credit = (raw_method or "").strip().lower() in {"credit", "crédit"}
    payment_method = normalize_payment_method(raw_method, paid=not is_credit)

    if is_credit:
        paid = Decimal("0.00")
        client_credit = patient
    else:
        paid = patient
        client_credit = Decimal("0.00")

    if paid + client_credit + insurance != total:
        raise ValueError(
            "Les parts de la vente ne totalisent pas son montant : "
            f"encaissé={paid}, crédit={client_credit}, assurance={insurance}, "
            f"total={total}."
        )

    return FinanceSaleIn(
        sale_external_id=int(sale.id),
        sale_number=str(sale.sale_number),
        sale_date=_sale_date(sale),
        payment_method=payment_method,
        payment_reference=getattr(sale, "payment_reference", None),
        total_amount=total,
        paid_amount=paid,
        client_credit_amount=client_credit,
        insurance_amount=insurance,
        customer_external_id=getattr(sale, "customer_id", None),
        customer_name=_customer_name(sale),
        insurer_external_id=(
            getattr(sale, "insurance_structure_id", None) if is_insurance else None
        ),
        insurer_name=_insurer_name(sale) if is_insurance else None,
        source=source,
    )


async def record_sale(db: AsyncSession, sale, *, actor=None, source: str = "LIVE") -> dict:
    payload = build_payload(sale, source=source)
    return await SalesService.record(db, payload, actor=actor)


async def record_sale_safely(
    db: AsyncSession, sale, *, actor=None, source: str = "LIVE"
) -> Optional[dict]:
    """Transmet la vente sans jamais bloquer l'encaissement de la caisse.

    Un incident côté finance (portefeuille, écriture) est isolé dans un point
    de sauvegarde puis journalisé : la vente reste valide et la reprise
    explicite (backfill) pourra la rattraper.
    """
    if not module_enabled():
        return None
    try:
        payload = build_payload(sale, source=source)
    except Exception as exc:  # noqa: BLE001 - vente non transmissible
        logger.warning(
            "Vente %s non transmise à la gestion financière : %s",
            getattr(sale, "id", "?"),
            exc,
        )
        return None

    try:
        async with db.begin_nested():
            return await SalesService.record(db, payload, actor=actor)
    except Exception:  # noqa: BLE001 - la caisse ne doit pas échouer
        logger.exception(
            "Échec de l'enregistrement financier de la vente %s",
            getattr(sale, "id", "?"),
        )
        return None


async def sync_paid_sales(db: AsyncSession, *, actor=None) -> dict:
    """Reprend les ventes payées absentes du suivi financier."""
    existing_ids = set(
        (await db.execute(select(FinanceSale.sale_external_id))).scalars().all()
    )
    sales = (
        await db.execute(
            select(Sale)
            .where(Sale.status == "paid")
            .options(
                selectinload(Sale.customer),
                selectinload(Sale.insurance_structure),
            )
            .order_by(Sale.id)
        )
    ).scalars().all()

    result = {
        "scanned": 0,
        "created": 0,
        "already_present": 0,
        "failed": 0,
        "errors": [],
    }
    for sale in sales:
        result["scanned"] += 1
        if sale.id in existing_ids:
            result["already_present"] += 1
            continue
        data = await record_sale_safely(db, sale, actor=actor, source="BACKFILL")
        if data is None:
            result["failed"] += 1
            if len(result["errors"]) < 10:
                result["errors"].append(
                    f"Vente {sale.sale_number} : transmission financière impossible."
                )
        elif data.get("duplicate"):
            result["already_present"] += 1
        else:
            result["created"] += 1
            existing_ids.add(sale.id)
    return result
