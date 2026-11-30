"""Endpoints des catégories et des dépenses courantes."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.database import get_db
from ...models.user import User
from .deps import finance_error_to_http, require_finance
from .schemas import (
    CategoryCreate,
    CategoryListOut,
    CategoryOut,
    CategoryUpdate,
    ExpenseCreate,
    ExpenseListOut,
    ExpenseOut,
    ExpenseReverseIn,
)
from .services import CategoryService, ExpenseService, FinanceError

router = APIRouter(prefix="/finance", tags=["finance"])


# --------------------------------------------------------------- catégories
@router.get(
    "/categories",
    response_model=CategoryListOut,
    summary="Lister les catégories de dépenses",
)
async def list_categories(
    category_type: Annotated[Optional[str], Query()] = None,
    include_inactive: Annotated[bool, Query()] = False,
    search: Annotated[Optional[str], Query()] = None,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_finance),
) -> CategoryListOut:
    try:
        categories = await CategoryService.list(
            db,
            category_type=category_type,
            include_inactive=include_inactive,
            search=search,
        )
    except FinanceError as exc:
        raise finance_error_to_http(exc) from exc
    return CategoryListOut(
        categories=[CategoryOut(**CategoryService._to_dict(c)) for c in categories],
        total=len(categories),
    )


@router.post(
    "/categories",
    response_model=CategoryOut,
    status_code=status.HTTP_201_CREATED,
    summary="Créer une catégorie personnalisée",
)
async def create_category(
    payload: CategoryCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_finance),
) -> CategoryOut:
    try:
        data = await CategoryService.create(db, payload, actor=current_user)
    except FinanceError as exc:
        raise finance_error_to_http(exc) from exc
    return CategoryOut(**data)


@router.patch(
    "/categories/{category_id}",
    response_model=CategoryOut,
    summary="Modifier ou désactiver une catégorie",
)
async def update_category(
    category_id: int,
    payload: CategoryUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_finance),
) -> CategoryOut:
    try:
        data = await CategoryService.update(
            db, category_id, payload, actor=current_user
        )
    except FinanceError as exc:
        raise finance_error_to_http(exc) from exc
    return CategoryOut(**data)


@router.delete(
    "/categories/{category_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Supprimer une catégorie personnalisée inutilisée",
)
async def delete_category(
    category_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_finance),
) -> Response:
    try:
        await CategoryService.delete(db, category_id, actor=current_user)
    except FinanceError as exc:
        raise finance_error_to_http(exc) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ------------------------------------------------------------------ dépenses
@router.get(
    "/expenses",
    response_model=ExpenseListOut,
    summary="Lister les dépenses courantes",
)
async def list_expenses(
    date_from: Annotated[Optional[date], Query(alias="from")] = None,
    date_to: Annotated[Optional[date], Query(alias="to")] = None,
    wallet_id: Annotated[Optional[int], Query()] = None,
    category_id: Annotated[Optional[int], Query()] = None,
    expense_status: Annotated[Optional[str], Query(alias="status")] = None,
    search: Annotated[Optional[str], Query()] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_finance),
) -> ExpenseListOut:
    try:
        data = await ExpenseService.list(
            db,
            date_from=date_from,
            date_to=date_to,
            wallet_id=wallet_id,
            category_id=category_id,
            status=expense_status,
            search=search,
            limit=limit,
            offset=offset,
        )
    except FinanceError as exc:
        raise finance_error_to_http(exc) from exc
    return ExpenseListOut(**data)


@router.post(
    "/expenses",
    response_model=ExpenseOut,
    status_code=status.HTTP_201_CREATED,
    summary="Enregistrer une dépense courante",
    description=(
        "Débite le portefeuille choisi et enregistre la dépense dans la "
        "catégorie sélectionnée. Rejeu idempotent accepté."
    ),
)
async def create_expense(
    payload: ExpenseCreate,
    response: Response,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_finance),
) -> ExpenseOut:
    try:
        data = await ExpenseService.create(db, payload, actor=current_user)
    except FinanceError as exc:
        raise finance_error_to_http(exc) from exc
    if data.get("duplicate"):
        response.status_code = status.HTTP_200_OK
    return ExpenseOut(**data)


@router.get(
    "/expenses/{expense_id}",
    response_model=ExpenseOut,
    summary="Détail d'une dépense",
)
async def get_expense(
    expense_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_finance),
) -> ExpenseOut:
    try:
        data = await ExpenseService.get_detail(db, expense_id)
    except FinanceError as exc:
        raise finance_error_to_http(exc) from exc
    return ExpenseOut(**data)


@router.post(
    "/expenses/{expense_id}/reverse",
    response_model=ExpenseOut,
    summary="Annuler une dépense (contre-passation)",
)
async def reverse_expense(
    expense_id: int,
    payload: ExpenseReverseIn,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_finance),
) -> ExpenseOut:
    try:
        data = await ExpenseService.reverse(
            db, expense_id, reason=payload.reason, actor=current_user
        )
    except FinanceError as exc:
        raise finance_error_to_http(exc) from exc
    return ExpenseOut(**data)
