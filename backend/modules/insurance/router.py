"""Routes du module Assurance.

Préfixe : ``/api/v1/insurance``.
"""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.database import get_db
from ...core.security import RBACUtils, get_current_user
from ...models.user import User
from .schemas import (
    EmployerCreate,
    EmployerResponse,
    EmployerUpdate,
    InsuredCustomerResponse,
    InsuranceClientResponse,
    InsuranceSaleResponse,
    InsuranceStructureCreate,
    InsuranceStructureResponse,
    InsuranceStructureUpdate,
)
from .service import EmployerService, InsuranceService
from .billing_service import BillingService
from .billing_schemas import (
    InvoiceGenerateRequest,
    InvoiceListResponse,
    InvoiceResponse,
    InvoiceUpdate,
    PaymentCreate,
    PaymentListResponse,
    PaymentResponse,
)

router = APIRouter(prefix="/insurance", tags=["insurance"])


def _require_manager(user: User) -> None:
    if not RBACUtils.has_permission(user.role, "manager"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Gestion des assurances réservée au gestionnaire ou à l'administrateur",
        )


# ----------------------------------------------------------------------
# Structures
# ----------------------------------------------------------------------
@router.get("/structures", response_model=list[InsuranceStructureResponse])
async def list_structures(
    search: Optional[str] = None,
    active_only: bool = False,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return await InsuranceService.list_structures(
        db, search=search, active_only=active_only
    )


@router.post(
    "/structures",
    response_model=InsuranceStructureResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_structure(
    data: InsuranceStructureCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_manager(current_user)
    try:
        return await InsuranceService.create_structure(db, data)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.put("/structures/{structure_id}", response_model=InsuranceStructureResponse)
async def update_structure(
    structure_id: int,
    data: InsuranceStructureUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_manager(current_user)
    structure = await InsuranceService.update_structure(db, structure_id, data)
    if structure is None:
        raise HTTPException(status_code=404, detail="Structure introuvable")
    return structure


@router.delete("/structures/{structure_id}", status_code=204)
async def delete_structure(
    structure_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_manager(current_user)
    if not await InsuranceService.delete_structure(db, structure_id):
        raise HTTPException(status_code=404, detail="Structure introuvable")
    return None


# ----------------------------------------------------------------------
# Clients assurés (clients ayant la case "Assuré" cochée)
# ----------------------------------------------------------------------


@router.get("/clients", response_model=list[InsuredCustomerResponse])
async def list_insured_clients(
    search: Optional[str] = None,
    structure_id: Optional[int] = None,
    employer_id: Optional[int] = None,
    limit: int = Query(100, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return await InsuranceService.list_insured_customers(
        db,
        search=search,
        structure_id=structure_id,
        employer_id=employer_id,
        limit=limit,
    )


@router.get("/sales", response_model=list[InsuranceSaleResponse])
async def list_insurance_sales(
    structure_id: Optional[int] = None,
    status: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_manager(current_user)
    return await InsuranceService.list_insurance_sales(
        db,
        structure_id=structure_id,
        status=status,
        date_from=date_from,
        date_to=date_to,
        page=page,
        page_size=page_size,
    )


@router.get("/employers", response_model=list[EmployerResponse])
async def list_employers(
    search: Optional[str] = None,
    limit: int = Query(100, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rows = await EmployerService.list(db, search=search, limit=limit)
    return [EmployerResponse.model_validate(r) for r in rows]

@router.post("/employers", response_model=EmployerResponse, status_code=status.HTTP_201_CREATED)
async def create_employer(
    data: EmployerCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_manager(current_user)
    row = await EmployerService.create(db, data)
    return EmployerResponse.model_validate(row)

@router.put("/employers/{employer_id}", response_model=EmployerResponse)
async def update_employer(
    employer_id: int,
    data: EmployerUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_manager(current_user)
    row = await EmployerService.update(db, employer_id, data)
    if row is None:
        raise HTTPException(status_code=404, detail="Employeur introuvable")
    return EmployerResponse.model_validate(row)

@router.delete("/employers/{employer_id}", status_code=204)
async def delete_employer(
    employer_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_manager(current_user)
    if not await EmployerService.delete(db, employer_id):
        raise HTTPException(status_code=404, detail="Employeur introuvable")
    return None


@router.get("/invoices", response_model=InvoiceListResponse)
async def list_invoices(
    structure_id: Optional[int] = None,
    status: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rows = await BillingService.list_invoices(db, structure_id=structure_id, status=status)
    items = []
    for r in rows:
        resp = InvoiceResponse.model_validate(r)
        resp.structure_name = r.structure.name if r.structure is not None else None
        resp.remaining = r.remaining
        items.append(resp)
    return InvoiceListResponse(items=items, total=len(items))

@router.post("/invoices/generate", response_model=InvoiceResponse, status_code=status.HTTP_201_CREATED)
async def generate_invoice(
    data: InvoiceGenerateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_manager(current_user)
    from datetime import datetime as _dt
    try:
        ps = _dt.strptime(data.period_start, "%Y-%m-%d").date()
        pe = _dt.strptime(data.period_end, "%Y-%m-%d").date()
        due = _dt.strptime(data.due_date, "%Y-%m-%d").date() if data.due_date else None
    except ValueError:
        raise HTTPException(status_code=400, detail="Date invalide (YYYY-MM-DD)")
    try:
        inv = await BillingService.generate_invoice(
            db, structure_id=data.insurance_structure_id,
            period_start=ps, period_end=pe, due_date=due,
            notes=data.notes, user_id=current_user.id,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    resp = InvoiceResponse.model_validate(inv)
    resp.structure_name = inv.structure.name if inv.structure is not None else None
    resp.remaining = inv.remaining
    return resp

@router.get("/invoices/{invoice_id}", response_model=InvoiceResponse)
async def get_invoice(
    invoice_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    inv = await BillingService.get_invoice(db, invoice_id)
    if inv is None:
        raise HTTPException(status_code=404, detail="Facture introuvable")
    resp = InvoiceResponse.model_validate(inv)
    resp.structure_name = inv.structure.name if inv.structure is not None else None
    resp.remaining = inv.remaining
    return resp

@router.put("/invoices/{invoice_id}", response_model=InvoiceResponse)
async def update_invoice(
    invoice_id: int,
    data: InvoiceUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Modifie l'échéance ou les notes d'une facture non payée."""
    _require_manager(current_user)
    try:
        inv = await BillingService.update_invoice(
            db, invoice_id,
            due_date=data.due_date,
            notes=data.notes,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if inv is None:
        raise HTTPException(status_code=404, detail="Facture introuvable")
    resp = InvoiceResponse.model_validate(inv)
    resp.structure_name = inv.structure.name if inv.structure is not None else None
    resp.remaining = inv.remaining
    return resp


@router.put("/invoices/{invoice_id}/status", response_model=InvoiceResponse)
async def update_invoice_status(
    invoice_id: int,
    body: dict,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_manager(current_user)
    try:
        inv = await BillingService.update_status(db, invoice_id, body.get("status"))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if inv is None:
        raise HTTPException(status_code=404, detail="Facture introuvable")
    resp = InvoiceResponse.model_validate(inv)
    resp.structure_name = inv.structure.name if inv.structure is not None else None
    resp.remaining = inv.remaining
    return resp

@router.get("/payments", response_model=PaymentListResponse)
async def list_payments(
    structure_id: Optional[int] = None,
    limit: int = 200,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rows = await BillingService.list_payments(
        db, structure_id=structure_id, limit=limit
    )
    items = []
    for row in rows:
        resp = PaymentResponse.model_validate(row)
        resp.structure_name = row.structure.name if row.structure is not None else None
        items.append(resp)
    return PaymentListResponse(items=items, total=len(items))


@router.post("/payments", status_code=status.HTTP_201_CREATED)
async def record_payment(
    data: PaymentCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_manager(current_user)
    try:
        pay = await BillingService.record_payment(
            db, structure_id=data.insurance_structure_id, amount=data.amount,
            method=data.method, reference=data.reference, notes=data.notes,
            allocations=data.allocations, user_id=current_user.id,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"id": pay.id, "amount": pay.amount}
