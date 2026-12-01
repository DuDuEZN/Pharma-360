"""Endpoints de suivi des ventes dans la gestion financière."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.database import get_db
from ...models.user import User
from .deps import finance_error_to_http, require_finance
from .schemas import FinanceSaleListOut, FinanceSaleOut
from .services import FinanceError, SalesService

router = APIRouter(prefix="/finance", tags=["finance"])


@router.get(
    "/sales",
    response_model=FinanceSaleListOut,
    summary="Lister les ventes encaissées et suivies en trésorerie",
)
async def list_sales(
    date_from: Annotated[Optional[date], Query(alias="from")] = None,
    date_to: Annotated[Optional[date], Query(alias="to")] = None,
    payment_method: Annotated[Optional[str], Query()] = None,
    sale_status: Annotated[Optional[str], Query(alias="status")] = None,
    source: Annotated[Optional[str], Query()] = None,
    search: Annotated[Optional[str], Query()] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_finance),
) -> FinanceSaleListOut:
    try:
        data = await SalesService.list(
            db,
            date_from=date_from,
            date_to=date_to,
            payment_method=payment_method,
            status=sale_status,
            source=source,
            search=search,
            limit=limit,
            offset=offset,
        )
    except FinanceError as exc:
        raise finance_error_to_http(exc) from exc
    return FinanceSaleListOut(**data)


@router.get(
    "/sales/{sale_id}",
    response_model=FinanceSaleOut,
    summary="Détail d'une vente suivie en trésorerie",
)
async def get_sale(
    sale_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_finance),
) -> FinanceSaleOut:
    try:
        data = await SalesService.get(db, sale_id)
    except FinanceError as exc:
        raise finance_error_to_http(exc) from exc
    return FinanceSaleOut(**data)
