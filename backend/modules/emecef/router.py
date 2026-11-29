"""Routes e-MECeF / SyGMEF (DGI Bénin).

Préfixe final : ``/api/v1/emecef``.
"""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.database import get_db
from ...core.security import RBACUtils, get_current_user
from ...models.user import User
from .schemas import (
    EmecefConfigResponse,
    EmecefConfigUpdate,
    EmecefConnectionTest,
    EmecefIssueRequest,
    EmecefIssueResponse,
)
from .service import (
    EmecefError,
    get_sale_invoice,
    issue_sale_invoice,
    public_config,
    test_connection,
    update_config,
)

router = APIRouter(prefix="/emecef", tags=["emecef"])


def _as_http_error(exc: EmecefError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=exc.message)


@router.get("/config", response_model=EmecefConfigResponse)
async def read_config(current_user: User = Depends(get_current_user)):
    if not RBACUtils.has_permission(current_user.role, "admin"):
        raise HTTPException(status_code=403, detail="Admin requis")
    return public_config()


@router.put("/config", response_model=EmecefConfigResponse)
async def write_config(
    payload: EmecefConfigUpdate,
    current_user: User = Depends(get_current_user),
):
    if not RBACUtils.has_permission(current_user.role, "admin"):
        raise HTTPException(status_code=403, detail="Admin requis")
    return update_config(payload)


@router.post("/test", response_model=EmecefConnectionTest)
async def check_connection(current_user: User = Depends(get_current_user)):
    if not RBACUtils.has_permission(current_user.role, "admin"):
        raise HTTPException(status_code=403, detail="Admin requis")
    try:
        return await test_connection()
    except EmecefError as exc:
        raise _as_http_error(exc) from exc


@router.post("/sales/{sale_id}/issue", response_model=EmecefIssueResponse)
async def issue_invoice(
    sale_id: int,
    payload: Optional[EmecefIssueRequest] = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Émet/confirme la facture normalisée d'une vente déjà encaissée."""
    if not RBACUtils.has_permission(current_user.role, "cashier"):
        raise HTTPException(status_code=403, detail="Caissier requis")
    try:
        return await issue_sale_invoice(
            db,
            sale_id,
            idempotency_key=payload.idempotency_key if payload else None,
        )
    except EmecefError as exc:
        raise _as_http_error(exc) from exc


@router.get("/sales/{sale_id}/invoice", response_model=EmecefIssueResponse)
async def read_invoice(
    sale_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Relit la certification d'une vente pour réimpression du ticket."""
    if not RBACUtils.has_permission(current_user.role, "cashier"):
        raise HTTPException(status_code=403, detail="Caissier requis")
    try:
        return await get_sale_invoice(db, sale_id)
    except EmecefError as exc:
        raise _as_http_error(exc) from exc
