"""Routes du module Ordonnancier.

Préfixe : ``/api/v1/prescriptions``.

Les ordonnances ne sont créées que par la page Vente (vente validée).
Ce module expose la consultation, l'export, la correction tracée et la
gestion des patients référentiels.
"""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.database import get_db
from ...core.security import RBACUtils, get_current_user
from ...models.patient import Patient as PatientModel
from ...models.user import User
from .schemas import (
    AutocompleteResponse,
    PatientCreate,
    PatientResponse,
    PatientUpdate,
    PrescriptionListResponse,
    PrescriptionResponse,
    PrescriptionUpdate,
)
from .service import PatientService, PrescriptionService

router = APIRouter(prefix="/prescriptions", tags=["prescriptions"])


def _require_seller(user: User) -> None:
    if not RBACUtils.has_permission(user.role, "seller"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Accès réservé aux vendeurs et supérieurs",
        )


# ---------------------------------------------------------------------------
# Routes statiques AVANT la route dynamique /{prescription_id}
# ---------------------------------------------------------------------------


@router.get("/", response_model=PrescriptionListResponse)
async def list_prescriptions(
    search: Optional[str] = None,
    prescription_type: Optional[str] = Query(None, pattern="^(SIMPLE|ASSURANCE)$"),
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_seller(current_user)
    return await PrescriptionService.list(
        db,
        search=search,
        prescription_type=prescription_type,
        date_from=date_from,
        date_to=date_to,
        page=page,
        page_size=page_size,
    )


@router.get("/export")
async def export_prescriptions(
    search: Optional[str] = None,
    prescription_type: Optional[str] = Query(None, pattern="^(SIMPLE|ASSURANCE)$"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_seller(current_user)
    content = await PrescriptionService.export_csv(
        db, search=search, prescription_type=prescription_type
    )
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=ordonnancier.csv"},
    )


@router.get("/autocomplete", response_model=AutocompleteResponse)
async def autocomplete(
    field: str = Query(..., pattern="^(prescriber|registration|structure)$"),
    q: str = "",
    limit: int = Query(10, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_seller(current_user)
    try:
        items = await PrescriptionService.autocomplete(db, field, q, limit)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return AutocompleteResponse(items=items)


@router.get("/patients", response_model=list[PatientResponse])
async def list_patients(
    search: Optional[str] = None,
    limit: int = Query(100, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_seller(current_user)
    rows = await PatientService.list(db, search=search, limit=limit)
    result = []
    for row in rows:
        r = PatientResponse.model_validate(row)
        r.client_name = row.client.name if row.client is not None else None
        r.insured_client_name = (
            row.insured_client.name if row.insured_client is not None else None
        )
        result.append(r)
    return result


@router.post("/patients", response_model=PatientResponse, status_code=status.HTTP_201_CREATED)
async def create_patient(
    data: PatientCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_seller(current_user)
    row = await PatientService.create(db, data)
    r = PatientResponse.model_validate(row)
    r.client_name = row.client.name if row.client is not None else None
    r.insured_client_name = (
        row.insured_client.name if row.insured_client is not None else None
    )
    return r


@router.put("/patients/{patient_id}", response_model=PatientResponse)
async def update_patient(
    patient_id: int,
    data: PatientUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_seller(current_user)
    row = await PatientService.update(db, patient_id, data)
    if row is None:
        raise HTTPException(status_code=404, detail="Patient introuvable")
    r = PatientResponse.model_validate(row)
    r.client_name = row.client.name if row.client is not None else None
    r.insured_client_name = (
        row.insured_client.name if row.insured_client is not None else None
    )
    return r


@router.delete("/patients/{patient_id}", status_code=204)
async def delete_patient(
    patient_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_seller(current_user)
    if not await PatientService.delete(db, patient_id):
        raise HTTPException(status_code=404, detail="Patient introuvable")
    return None


# ---------------------------------------------------------------------------
# Route dynamique en dernier
# ---------------------------------------------------------------------------


@router.get("/{prescription_id}", response_model=PrescriptionResponse)
async def get_prescription(
    prescription_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_seller(current_user)
    prescription = await PrescriptionService.get(db, prescription_id)
    if prescription is None:
        raise HTTPException(status_code=404, detail="Ordonnance introuvable")
    return prescription


@router.put("/{prescription_id}", response_model=PrescriptionResponse)
async def update_prescription(
    prescription_id: int,
    data: PrescriptionUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_seller(current_user)
    try:
        prescription = await PrescriptionService.update(
            db, prescription_id, data, user_id=current_user.id
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if prescription is None:
        raise HTTPException(status_code=404, detail="Ordonnance introuvable")
    return prescription
