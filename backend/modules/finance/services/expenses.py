"""Dépenses courantes : saisie, liste et contre-passation."""

from __future__ import annotations

from datetime import date
from typing import Optional

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..constants import (
    ACCOUNT_EXPENSE,
    ACCOUNT_WALLET,
    DEFAULT_EXPENSE_ACCOUNT,
    DIRECTION_IN,
    DIRECTION_OUT,
    EXPENSE_PAYMENT_METHODS,
    EXPENSE_STATUS_POSTED,
    EXPENSE_STATUS_REVERSED,
    TRANSACTION_EXPENSE,
)
from ..models import (
    FinanceCategory,
    FinanceExpense,
    FinanceTransaction,
    FinanceWallet,
)
from .errors import FinanceConflict, FinanceNotFound, FinanceValidation
from .idempotency import IdempotencyService
from .ledger import LedgerLine, LedgerService, log_activity, money


class ExpenseService:
    # --------------------------------------------------------------- helpers
    @staticmethod
    def _to_dict(
        expense: FinanceExpense,
        *,
        category_name: Optional[str] = None,
        wallet_name: Optional[str] = None,
        duplicate: bool = False,
    ) -> dict:
        return {
            "id": expense.id,
            "category_id": expense.category_id,
            "category_name": category_name,
            "wallet_id": expense.wallet_id,
            "wallet_name": wallet_name,
            "amount": float(expense.amount),
            "expense_date": expense.expense_date,
            "beneficiary": expense.beneficiary,
            "payment_method": expense.payment_method,
            "reference": expense.reference,
            "description": expense.description,
            "justification": expense.justification,
            "attachment_url": expense.attachment_url,
            "account_code": expense.account_code,
            "status": expense.status,
            "transaction_id": expense.transaction_id,
            "reversal_transaction_id": expense.reversal_transaction_id,
            "created_at": expense.created_at,
            "duplicate": duplicate,
        }

    @staticmethod
    async def _names(
        db: AsyncSession, expenses: list[FinanceExpense]
    ) -> tuple[dict[int, str], dict[int, str]]:
        category_ids = {expense.category_id for expense in expenses}
        wallet_ids = {expense.wallet_id for expense in expenses}
        categories: dict[int, str] = {}
        wallets: dict[int, str] = {}
        if category_ids:
            rows = await db.execute(
                select(FinanceCategory.id, FinanceCategory.name).where(
                    FinanceCategory.id.in_(category_ids)
                )
            )
            categories = {row_id: name for row_id, name in rows.all()}
        if wallet_ids:
            rows = await db.execute(
                select(FinanceWallet.id, FinanceWallet.name).where(
                    FinanceWallet.id.in_(wallet_ids)
                )
            )
            wallets = {row_id: name for row_id, name in rows.all()}
        return categories, wallets

    @staticmethod
    async def get(db: AsyncSession, expense_id: int) -> FinanceExpense:
        expense = await db.get(FinanceExpense, expense_id)
        if expense is None:
            raise FinanceNotFound("Dépense introuvable.")
        return expense

    @staticmethod
    async def get_detail(db: AsyncSession, expense_id: int) -> dict:
        expense = await ExpenseService.get(db, expense_id)
        categories, wallets = await ExpenseService._names(db, [expense])
        return ExpenseService._to_dict(
            expense,
            category_name=categories.get(expense.category_id),
            wallet_name=wallets.get(expense.wallet_id),
        )

    # ---------------------------------------------------------------- create
    @staticmethod
    async def create(db: AsyncSession, payload, actor=None) -> dict:
        amount = money(payload.amount)
        if amount <= 0:
            raise FinanceValidation("Le montant de la dépense doit être positif.")
        if payload.payment_method not in EXPENSE_PAYMENT_METHODS:
            raise FinanceValidation("Moyen de paiement invalide.")

        event, duplicate = await IdempotencyService.begin(
            db,
            key=payload.idempotency_key,
            event_type="EXPENSE",
            payload={
                "category_id": payload.category_id,
                "wallet_id": payload.wallet_id,
                "amount": str(amount),
                "expense_date": str(payload.expense_date),
                "beneficiary": payload.beneficiary,
                "payment_method": payload.payment_method,
                "reference": payload.reference,
                "description": payload.description,
                "justification": payload.justification,
                "attachment_url": payload.attachment_url,
                "account_code": payload.account_code,
            },
        )
        if duplicate:
            expense = None
            if event is not None and event.resource_id is not None:
                expense = await db.get(FinanceExpense, event.resource_id)
            if expense is None:
                raise FinanceConflict(
                    "La dépense d'origine est introuvable pour cette clé d'idempotence.",
                    code="idempotency_resource_missing",
                )
            categories, wallets = await ExpenseService._names(db, [expense])
            return ExpenseService._to_dict(
                expense,
                category_name=categories.get(expense.category_id),
                wallet_name=wallets.get(expense.wallet_id),
                duplicate=True,
            )

        category = await db.get(FinanceCategory, payload.category_id)
        if category is None:
            raise FinanceNotFound("Catégorie introuvable.")
        if category.category_type != "EXPENSE":
            raise FinanceValidation("Cette catégorie n'est pas une catégorie de dépense.")
        if not category.is_active:
            raise FinanceConflict(
                "Cette catégorie est désactivée.", code="category_inactive"
            )

        wallet = await db.get(FinanceWallet, payload.wallet_id)
        if wallet is None:
            raise FinanceNotFound("Portefeuille introuvable.")
        if not wallet.is_active:
            raise FinanceConflict(
                f"Le portefeuille « {wallet.name} » est inactif.",
                code="wallet_inactive",
            )

        account_code = (
            payload.account_code
            or category.account_code
            or DEFAULT_EXPENSE_ACCOUNT
        )
        lines = [
            LedgerLine(
                account_kind=ACCOUNT_WALLET,
                direction=DIRECTION_OUT,
                amount=amount,
                wallet_id=wallet.id,
                label=f"Dépense : {category.name}",
                reference_type="expense",
            ),
            LedgerLine(
                account_kind=ACCOUNT_EXPENSE,
                direction=DIRECTION_IN,
                amount=amount,
                account_code=account_code,
                label=f"Dépense : {category.name}",
                reference_type="expense",
            ),
        ]

        transaction = await LedgerService.post(
            db,
            transaction_type=TRANSACTION_EXPENSE,
            occurred_on=payload.expense_date,
            lines=lines,
            description=payload.description
            or payload.reference
            or f"Dépense {category.name}",
            idempotency_key=payload.idempotency_key,
            details={
                "category_id": category.id,
                "wallet_id": wallet.id,
                "amount": str(amount),
            },
            actor=actor,
            currency=wallet.currency,
        )

        expense = FinanceExpense(
            category_id=category.id,
            wallet_id=wallet.id,
            amount=amount,
            expense_date=payload.expense_date,
            beneficiary=payload.beneficiary,
            payment_method=payload.payment_method,
            reference=payload.reference,
            description=payload.description,
            justification=payload.justification,
            attachment_url=payload.attachment_url,
            account_code=account_code,
            status=EXPENSE_STATUS_POSTED,
            transaction_id=transaction.id,
            idempotency_key=payload.idempotency_key,
            created_by_id=getattr(actor, "id", None),
            created_by_name=getattr(actor, "username", None),
        )
        db.add(expense)
        await db.flush()

        transaction.details = {
            **(transaction.details or {}),
            "expense_id": expense.id,
        }
        await IdempotencyService.complete(
            db, event, resource_type="expense", resource_id=expense.id
        )
        await log_activity(
            db,
            actor=actor,
            action="EXPENSE_CREATED",
            entity="expense",
            entity_id=expense.id,
            details={
                "category_id": category.id,
                "wallet_id": wallet.id,
                "amount": str(amount),
            },
            transaction_id=transaction.id,
        )
        await db.flush()
        return ExpenseService._to_dict(
            expense, category_name=category.name, wallet_name=wallet.name
        )

    # ------------------------------------------------------------------ list
    @staticmethod
    async def list(
        db: AsyncSession,
        *,
        date_from: Optional[date] = None,
        date_to: Optional[date] = None,
        wallet_id: Optional[int] = None,
        category_id: Optional[int] = None,
        status: Optional[str] = None,
        search: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict:
        filters = []
        if date_from is not None:
            filters.append(FinanceExpense.expense_date >= date_from)
        if date_to is not None:
            filters.append(FinanceExpense.expense_date <= date_to)
        if wallet_id is not None:
            filters.append(FinanceExpense.wallet_id == wallet_id)
        if category_id is not None:
            filters.append(FinanceExpense.category_id == category_id)
        if status is not None:
            filters.append(FinanceExpense.status == status)
        if search:
            pattern = f"%{search.strip()}%"
            filters.append(
                or_(
                    FinanceExpense.beneficiary.ilike(pattern),
                    FinanceExpense.reference.ilike(pattern),
                    FinanceExpense.description.ilike(pattern),
                )
            )

        total = int(
            (await db.scalar(select(func.count(FinanceExpense.id)).where(*filters)))
            or 0
        )
        rows = list(
            (
                await db.execute(
                    select(FinanceExpense)
                    .where(*filters)
                    .order_by(
                        FinanceExpense.expense_date.desc(), FinanceExpense.id.desc()
                    )
                    .limit(limit)
                    .offset(offset)
                )
            )
            .scalars()
            .all()
        )
        categories, wallets = await ExpenseService._names(db, rows)

        # La synthèse ne compte que les dépenses encore valides, sauf demande
        # explicite d'un autre statut.
        summary_status = status or EXPENSE_STATUS_POSTED
        summary_filters = [*filters, FinanceExpense.status == summary_status]
        summary_total = await db.scalar(
            select(func.coalesce(func.sum(FinanceExpense.amount), 0)).where(
                *summary_filters
            )
        )
        summary_count = await db.scalar(
            select(func.count(FinanceExpense.id)).where(*summary_filters)
        )
        by_category_rows = (
            await db.execute(
                select(
                    FinanceCategory.name,
                    func.coalesce(func.sum(FinanceExpense.amount), 0),
                )
                .join(FinanceCategory, FinanceCategory.id == FinanceExpense.category_id)
                .where(*summary_filters)
                .group_by(FinanceCategory.name)
                .order_by(func.sum(FinanceExpense.amount).desc())
            )
        ).all()

        return {
            "expenses": [
                ExpenseService._to_dict(
                    expense,
                    category_name=categories.get(expense.category_id),
                    wallet_name=wallets.get(expense.wallet_id),
                )
                for expense in rows
            ],
            "total": total,
            "summary": {
                "total": float(summary_total or 0),
                "count": int(summary_count or 0),
                "by_category": {
                    name: float(value) for name, value in by_category_rows
                },
            },
        }

    # ---------------------------------------------------------------- reverse
    @staticmethod
    async def reverse(
        db: AsyncSession, expense_id: int, *, reason: str, actor=None
    ) -> dict:
        expense = await ExpenseService.get(db, expense_id)
        if expense.status == EXPENSE_STATUS_REVERSED:
            raise FinanceConflict(
                "Cette dépense est déjà annulée.", code="already_reversed"
            )
        transaction = await db.get(FinanceTransaction, expense.transaction_id)
        if transaction is None:
            raise FinanceNotFound("Écriture de la dépense introuvable.")

        reversal = await LedgerService.reverse(
            db,
            transaction,
            reason=(reason or "").strip() or "Annulation de dépense",
            actor=actor,
        )
        expense.status = EXPENSE_STATUS_REVERSED
        expense.reversal_transaction_id = reversal.id
        await log_activity(
            db,
            actor=actor,
            action="EXPENSE_REVERSED",
            entity="expense",
            entity_id=expense.id,
            details={"reason": reason, "amount": str(expense.amount)},
            transaction_id=reversal.id,
        )
        await db.flush()
        categories, wallets = await ExpenseService._names(db, [expense])
        return ExpenseService._to_dict(
            expense,
            category_name=categories.get(expense.category_id),
            wallet_name=wallets.get(expense.wallet_id),
        )
