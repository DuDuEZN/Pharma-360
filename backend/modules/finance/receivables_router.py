"""Endpoints des créances, encaissements et intégration monolithe."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.database import get_db
from ...models.user import User
from .deps import finance_error_to_http, require_finance
from .schemas import (
    CollectionCreate,
    CollectionListOut,
    CollectionOut,
    ReceivableCancelIn,
    ReceivableCreate,
    ReceivableIntegrationIn,
    ReceivableListOut,
    ReceivableOut,
    ReceivableUpdate,
    ReceivableWriteOffIn,
)
from .services import FinanceError, ReceivableService

router = APIRouter(prefix="/finance", tags=["finance"])


def _out(data: dict) -> ReceivableOut:
    return ReceivableOut(**data)


def _collection_out(data: dict) -> CollectionOut:
    return CollectionOut(**data)


# ------------------------------------------------------------------- lecture
@router.get(
    "/receivables",
    response_model=ReceivableListOut,
    summary="Lister les créances à encaisser",
)
async def list_receivables(
    receivable_type: Annotated[Optional[str], Query()] = None,
    receivable_status: Annotated[Optional[str], Query(alias="status")] = None,
    debtor_external_id: Annotated[Optional[int], Query()] = None,
    source_module: Annotated[Optional[str], Query()] = None,
    overdue: Annotated[Optional[bool], Query()] = None,
    date_from: Annotated[Optional[date], Query(alias="from")] = None,
    date_to: Annotated[Optional[date], Query(alias="to")] = None,
    search: Annotated[Optional[str], Query()] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_finance),
) -> ReceivableListOut:
    try:
        data = await ReceivableService.list(
            db,
            receivable_type=receivable_type,
            status=receivable_status,
            debtor_external_id=debtor_external_id,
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
    return ReceivableListOut(**data)


@router.get(
    "/receivables/{receivable_id}",
    response_model=ReceivableOut,
    summary="Détail d'une créance",
)
async def get_receivable(
    receivable_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_finance),
) -> ReceivableOut:
    try:
        receivable = await ReceivableService.get(db, receivable_id)
    except FinanceError as exc:
        raise finance_error_to_http(exc) from exc
    return _out(ReceivableService._to_dict(receivable))


@router.get(
    "/receivables/{receivable_id}/collections",
    response_model=CollectionListOut,
    summary="Historique des encaissements d'une créance",
)
async def list_collections(
    receivable_id: int,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_finance),
) -> CollectionListOut:
    try:
        data = await ReceivableService.collections(
            db, receivable_id, limit=limit, offset=offset
        )
    except FinanceError as exc:
        raise finance_error_to_http(exc) from exc
    return CollectionListOut(**data)


# ---------------------------------------------------------------- création
@router.post(
    "/receivables",
    response_model=ReceivableOut,
    status_code=status.HTTP_201_CREATED,
    summary="Saisir une créance manuellement",
)
async def create_receivable(
    payload: ReceivableCreate,
    response: Response,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_finance),
) -> ReceivableOut:
    try:
        data = await ReceivableService.create(db, payload, actor=current_user)
    except FinanceError as exc:
        raise finance_error_to_http(exc) from exc
    if data.get("duplicate"):
        response.status_code = status.HTTP_200_OK
    return _out(data)


@router.patch(
    "/receivables/{receivable_id}",
    response_model=ReceivableOut,
    summary="Modifier les informations d'une créance",
)
async def update_receivable(
    receivable_id: int,
    payload: ReceivableUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_finance),
) -> ReceivableOut:
    try:
        data = await ReceivableService.update(
            db, receivable_id, payload, actor=current_user
        )
    except FinanceError as exc:
        raise finance_error_to_http(exc) from exc
    return _out(data)


# ------------------------------------------------------------- encaissements
@router.post(
    "/receivables/{receivable_id}/collections",
    response_model=CollectionOut,
    status_code=status.HTTP_201_CREATED,
    summary="Enregistrer un encaissement (total ou partiel)",
    description=(
        "Crédite le portefeuille choisi, met à jour le reste à encaisser et "
        "comptabilise une éventuelle retenue. Rejeu idempotent accepté."
    ),
)
async def collect_receivable(
    receivable_id: int,
    payload: CollectionCreate,
    response: Response,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_finance),
) -> CollectionOut:
    try:
        data = await ReceivableService.collect(
            db, receivable_id, payload, actor=current_user
        )
    except FinanceError as exc:
        raise finance_error_to_http(exc) from exc
    if data.get("duplicate"):
        response.status_code = status.HTTP_200_OK
    return _collection_out(data)


@router.post(
    "/receivables/{receivable_id}/write-off",
    response_model=CollectionOut,
    status_code=status.HTTP_201_CREATED,
    summary="Abandonner tout ou partie d'une créance",
)
async def write_off_receivable(
    receivable_id: int,
    payload: ReceivableWriteOffIn,
    response: Response,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_finance),
) -> CollectionOut:
    try:
        data = await ReceivableService.write_off(
            db, receivable_id, payload, actor=current_user
        )
    except FinanceError as exc:
        raise finance_error_to_http(exc) from exc
    if data.get("duplicate"):
        response.status_code = status.HTTP_200_OK
    return _collection_out(data)


@router.post(
    "/receivables/{receivable_id}/cancel",
    response_model=ReceivableOut,
    summary="Annuler une créance sans encaissement",
)
async def cancel_receivable(
    receivable_id: int,
    payload: ReceivableCancelIn,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_finance),
) -> ReceivableOut:
    try:
        data = await ReceivableService.cancel(
            db, receivable_id, reason=payload.reason, actor=current_user
        )
    except FinanceError as exc:
        raise finance_error_to_http(exc) from exc
    return _out(data)


# ---------------------------------------------------------------- intégration
@router.post(
    "/integrations/receivable",
    response_model=ReceivableOut,
    status_code=status.HTTP_201_CREATED,
    summary="Réceptionner une créance générée par le monolithe",
    description=(
        "Upsert idempotent par (source_module, external_ref). Une mise à jour "
        "ne réinitialise jamais les encaissements déjà enregistrés."
    ),
)
async def integrate_receivable(
    payload: ReceivableIntegrationIn,
    response: Response,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_finance),
) -> ReceivableOut:
    try:
        data = await ReceivableService.upsert_from_integration(
            db, payload, actor=current_user
        )
    except FinanceError as exc:
        raise finance_error_to_http(exc) from exc
    if data.get("duplicate") or data.get("updated"):
        response.status_code = status.HTTP_200_OK
    return _out(data)
