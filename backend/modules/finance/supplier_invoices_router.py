"""Endpoints des factures fournisseurs et de leur intégration."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.database import get_db
from ...models.user import User
from .deps import finance_error_to_http, require_finance
from .schemas import (
    SupplierInvoiceCancelIn,
    SupplierInvoiceCreate,
    SupplierInvoiceIntegrationIn,
    SupplierInvoiceListOut,
    SupplierInvoiceOut,
    SupplierInvoiceUpdate,
    SupplierPaymentCreate,
    SupplierPaymentListOut,
    SupplierPaymentOut,
)
from .services import FinanceError, SupplierInvoiceService

router = APIRouter(prefix="/finance", tags=["finance"])


def _invoice_out(data: dict) -> SupplierInvoiceOut:
    return SupplierInvoiceOut(**data)


def _payment_out(data: dict) -> SupplierPaymentOut:
    return SupplierPaymentOut(**data)


# ------------------------------------------------------------------- lecture
@router.get(
    "/supplier-invoices",
    response_model=SupplierInvoiceListOut,
    summary="Lister les factures fournisseurs à payer",
)
async def list_supplier_invoices(
    invoice_status: Annotated[Optional[str], Query(alias="status")] = None,
    supplier_external_id: Annotated[Optional[int], Query()] = None,
    source_module: Annotated[Optional[str], Query()] = None,
    overdue: Annotated[Optional[bool], Query()] = None,
    date_from: Annotated[Optional[date], Query(alias="from")] = None,
    date_to: Annotated[Optional[date], Query(alias="to")] = None,
    search: Annotated[Optional[str], Query()] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_finance),
) -> SupplierInvoiceListOut:
    try:
        data = await SupplierInvoiceService.list(
            db,
            status=invoice_status,
            supplier_external_id=supplier_external_id,
            source_module=source_module,
            overdue=overdue,
            date_from=date_from,
            date_to=date_to,
            search=search,
            limit=limit,
            offset=offset,
        )
    except FinanceError as exc:
        raise finance_error_to_http(exc) from exc
    return SupplierInvoiceListOut(**data)


@router.get(
    "/supplier-invoices/{invoice_id}",
    response_model=SupplierInvoiceOut,
    summary="Détail d'une facture fournisseur",
)
async def get_supplier_invoice(
    invoice_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_finance),
) -> SupplierInvoiceOut:
    try:
        invoice = await SupplierInvoiceService.get(db, invoice_id)
    except FinanceError as exc:
        raise finance_error_to_http(exc) from exc
    return _invoice_out(SupplierInvoiceService._to_dict(invoice))


@router.get(
    "/supplier-invoices/{invoice_id}/payments",
    response_model=SupplierPaymentListOut,
    summary="Historique des paiements d'une facture",
)
async def list_supplier_payments(
    invoice_id: int,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_finance),
) -> SupplierPaymentListOut:
    try:
        data = await SupplierInvoiceService.payments(
            db, invoice_id, limit=limit, offset=offset
        )
    except FinanceError as exc:
        raise finance_error_to_http(exc) from exc
    return SupplierPaymentListOut(**data)


# ------------------------------------------------------------------ création
@router.post(
    "/supplier-invoices",
    response_model=SupplierInvoiceOut,
    status_code=status.HTTP_201_CREATED,
    summary="Saisir une facture fournisseur",
)
async def create_supplier_invoice(
    payload: SupplierInvoiceCreate,
    response: Response,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_finance),
) -> SupplierInvoiceOut:
    try:
        data = await SupplierInvoiceService.create(db, payload, actor=current_user)
    except FinanceError as exc:
        raise finance_error_to_http(exc) from exc
    if data.get("duplicate"):
        response.status_code = status.HTTP_200_OK
    return _invoice_out(data)


@router.patch(
    "/supplier-invoices/{invoice_id}",
    response_model=SupplierInvoiceOut,
    summary="Modifier les informations d'une facture fournisseur",
)
async def update_supplier_invoice(
    invoice_id: int,
    payload: SupplierInvoiceUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_finance),
) -> SupplierInvoiceOut:
    try:
        data = await SupplierInvoiceService.update(
            db, invoice_id, payload, actor=current_user
        )
    except FinanceError as exc:
        raise finance_error_to_http(exc) from exc
    return _invoice_out(data)


# ------------------------------------------------------------------ paiement
@router.post(
    "/supplier-invoices/{invoice_id}/payments",
    response_model=SupplierPaymentOut,
    status_code=status.HTTP_201_CREATED,
    summary="Payer une facture fournisseur (total ou partiel)",
    description=(
        "Débite le portefeuille choisi et réduit le reste à payer. Le "
        "surpaiement est refusé. Rejeu idempotent accepté."
    ),
)
async def pay_supplier_invoice(
    invoice_id: int,
    payload: SupplierPaymentCreate,
    response: Response,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_finance),
) -> SupplierPaymentOut:
    try:
        data = await SupplierInvoiceService.pay(
            db, invoice_id, payload, actor=current_user
        )
    except FinanceError as exc:
        raise finance_error_to_http(exc) from exc
    if data.get("duplicate"):
        response.status_code = status.HTTP_200_OK
    return _payment_out(data)


# ------------------------------------------------------------------ annulation
@router.post(
    "/supplier-invoices/{invoice_id}/cancel",
    response_model=SupplierInvoiceOut,
    summary="Annuler une facture fournisseur non payée",
    description="Contre-passe la reconnaissance de dette sans toucher aux paiements.",
)
async def cancel_supplier_invoice(
    invoice_id: int,
    payload: SupplierInvoiceCancelIn,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_finance),
) -> SupplierInvoiceOut:
    try:
        data = await SupplierInvoiceService.cancel(
            db, invoice_id, reason=payload.reason, actor=current_user
        )
    except FinanceError as exc:
        raise finance_error_to_http(exc) from exc
    return _invoice_out(data)


# ---------------------------------------------------------------- intégration
@router.post(
    "/integrations/supplier-invoice",
    response_model=SupplierInvoiceOut,
    status_code=status.HTTP_201_CREATED,
    summary="Réceptionner une facture fournisseur du monolithe",
    description=(
        "Upsert idempotent par (source_module, external_ref). Une correction "
        "de montant ne réinitialise jamais les paiements déjà enregistrés."
    ),
)
async def integrate_supplier_invoice(
    payload: SupplierInvoiceIntegrationIn,
    response: Response,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_finance),
) -> SupplierInvoiceOut:
    try:
        data = await SupplierInvoiceService.upsert_from_integration(
            db, payload, actor=current_user
        )
    except FinanceError as exc:
        raise finance_error_to_http(exc) from exc
    if data.get("duplicate") or data.get("updated"):
        response.status_code = status.HTTP_200_OK
    return _invoice_out(data)
