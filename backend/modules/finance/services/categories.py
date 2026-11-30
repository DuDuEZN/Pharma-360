"""Catégories personnalisables de dépenses (et recettes)."""

from __future__ import annotations

from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..constants import CATEGORY_TYPES
from ..models import FinanceCategory, FinanceExpense
from .errors import FinanceConflict, FinanceNotFound, FinanceValidation
from .ledger import log_activity


class CategoryService:
    # --------------------------------------------------------------- helpers
    @staticmethod
    def _to_dict(category: FinanceCategory) -> dict:
        return {
            "id": category.id,
            "name": category.name,
            "category_type": category.category_type,
            "account_code": category.account_code,
            "description": category.description,
            "is_active": category.is_active,
            "is_system": category.is_system,
            "created_at": category.created_at,
            "updated_at": category.updated_at,
        }

    @staticmethod
    async def get(db: AsyncSession, category_id: int) -> FinanceCategory:
        category = await db.get(FinanceCategory, category_id)
        if category is None:
            raise FinanceNotFound("Catégorie introuvable.")
        return category

    @staticmethod
    async def _ensure_unique(
        db: AsyncSession,
        *,
        category_type: str,
        name: str,
        exclude_id: Optional[int] = None,
    ) -> None:
        query = select(FinanceCategory.id).where(
            FinanceCategory.category_type == category_type,
            func.lower(FinanceCategory.name) == name.lower(),
        )
        if exclude_id is not None:
            query = query.where(FinanceCategory.id != exclude_id)
        if await db.scalar(query) is not None:
            raise FinanceConflict(
                "Une catégorie porte déjà ce nom pour ce type.",
                code="category_exists",
            )

    @staticmethod
    def _validate_type(category_type: str) -> None:
        if category_type not in CATEGORY_TYPES:
            raise FinanceValidation("Type de catégorie invalide.")

    # ------------------------------------------------------------------ list
    @staticmethod
    async def list(
        db: AsyncSession,
        *,
        category_type: Optional[str] = None,
        include_inactive: bool = False,
        search: Optional[str] = None,
    ) -> list[FinanceCategory]:
        filters = []
        if category_type is not None:
            CategoryService._validate_type(category_type)
            filters.append(FinanceCategory.category_type == category_type)
        if not include_inactive:
            filters.append(FinanceCategory.is_active.is_(True))
        if search:
            filters.append(FinanceCategory.name.ilike(f"%{search.strip()}%"))
        rows = await db.execute(
            select(FinanceCategory)
            .where(*filters)
            .order_by(
                FinanceCategory.category_type.asc(), FinanceCategory.name.asc()
            )
        )
        return list(rows.scalars().all())

    # ---------------------------------------------------------------- create
    @staticmethod
    async def create(db: AsyncSession, payload, actor=None) -> dict:
        name = payload.name.strip()
        if not name:
            raise FinanceValidation("Le nom de la catégorie est obligatoire.")
        CategoryService._validate_type(payload.category_type)
        await CategoryService._ensure_unique(
            db, category_type=payload.category_type, name=name
        )
        category = FinanceCategory(
            name=name,
            category_type=payload.category_type,
            account_code=(payload.account_code or None),
            description=payload.description,
            is_active=payload.is_active,
            is_system=False,
        )
        db.add(category)
        await db.flush()
        await log_activity(
            db,
            actor=actor,
            action="CATEGORY_CREATED",
            entity="category",
            entity_id=category.id,
            details={"name": name, "type": payload.category_type},
        )
        await db.flush()
        return CategoryService._to_dict(category)

    # ---------------------------------------------------------------- update
    @staticmethod
    async def update(
        db: AsyncSession, category_id: int, payload, actor=None
    ) -> dict:
        category = await CategoryService.get(db, category_id)
        category_type = payload.category_type or category.category_type
        CategoryService._validate_type(category_type)
        name = (
            payload.name.strip() if payload.name is not None else category.name
        )
        if not name:
            raise FinanceValidation("Le nom de la catégorie est obligatoire.")
        if name.lower() != category.name.lower() or category_type != category.category_type:
            await CategoryService._ensure_unique(
                db,
                category_type=category_type,
                name=name,
                exclude_id=category.id,
            )
        category.name = name
        category.category_type = category_type
        if payload.account_code is not None:
            category.account_code = payload.account_code or None
        if payload.description is not None:
            category.description = payload.description
        if payload.is_active is not None:
            category.is_active = payload.is_active
        await log_activity(
            db,
            actor=actor,
            action="CATEGORY_UPDATED",
            entity="category",
            entity_id=category.id,
            details={"fields": list(payload.model_dump(exclude_none=True).keys())},
        )
        await db.flush()
        return CategoryService._to_dict(category)

    # ---------------------------------------------------------------- delete
    @staticmethod
    async def delete(db: AsyncSession, category_id: int, actor=None) -> None:
        category = await CategoryService.get(db, category_id)
        if category.is_system:
            raise FinanceConflict(
                "Une catégorie proposée par défaut ne peut pas être supprimée. "
                "Désactivez-la si nécessaire.",
                code="category_system",
            )
        used = int(
            (
                await db.scalar(
                    select(func.count(FinanceExpense.id)).where(
                        FinanceExpense.category_id == category.id
                    )
                )
            )
            or 0
        )
        if used:
            raise FinanceConflict(
                "Cette catégorie est utilisée par des dépenses existantes.",
                code="category_in_use",
            )
        await log_activity(
            db,
            actor=actor,
            action="CATEGORY_DELETED",
            entity="category",
            entity_id=category.id,
            details={"name": category.name},
        )
        await db.delete(category)
        await db.flush()
