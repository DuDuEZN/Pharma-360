"""Cas d'usage des portefeuilles de trésorerie."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ..constants import (
    ACCOUNT_EQUITY,
    ACCOUNT_WALLET,
    DEFAULT_ADJUSTMENT_ACCOUNT,
    DEFAULT_CURRENCY,
    DIRECTION_IN,
    DIRECTION_OUT,
    TRANSACTION_ADJUSTMENT,
)
from ..models import FinanceTransaction, FinanceTransactionLine, FinanceWallet
from .errors import FinanceConflict, FinanceNotFound, FinanceValidation
from .idempotency import IdempotencyService
from .ledger import LedgerLine, LedgerService, log_activity, money


class WalletService:
    @staticmethod
    async def create(db: AsyncSession, data, actor=None) -> FinanceWallet:
        name = (data.name or "").strip()
        if not name:
            raise FinanceValidation("Le nom du portefeuille est obligatoire.")
        existing = await db.scalar(select(FinanceWallet).where(FinanceWallet.name == name))
        if existing is not None:
            raise FinanceConflict(
                f"Un portefeuille nommé « {name} » existe déjà.", code="wallet_name_taken"
            )

        opening = money(data.opening_balance or 0)
        if opening < 0:
            raise FinanceValidation("Le solde d'ouverture ne peut pas être négatif.")

        wallet = FinanceWallet(
            name=name,
            wallet_type=data.wallet_type,
            currency=(data.currency or DEFAULT_CURRENCY).upper(),
            opening_balance=opening,
            current_balance=opening,
            allow_negative=bool(data.allow_negative),
            is_active=True,
            account_code=data.account_code,
            description=data.description,
        )
        db.add(wallet)
        try:
            await db.flush()
        except IntegrityError as exc:  # pragma: no cover - filet de sécurité concurrence
            await db.rollback()
            raise FinanceConflict(
                "Un portefeuille portant ce nom existe déjà.", code="wallet_name_taken"
            ) from exc
        await log_activity(
            db,
            actor=actor,
            action="WALLET_CREATED",
            entity="wallet",
            entity_id=wallet.id,
            details={"name": wallet.name, "opening_balance": str(opening)},
        )
        await db.flush()
        return wallet

    @staticmethod
    async def list(db: AsyncSession, *, include_inactive: bool = False) -> list[FinanceWallet]:
        stmt = select(FinanceWallet).order_by(FinanceWallet.wallet_type, FinanceWallet.name)
        if not include_inactive:
            stmt = stmt.where(FinanceWallet.is_active.is_(True))
        return list((await db.execute(stmt)).scalars().all())

    @staticmethod
    async def get(db: AsyncSession, wallet_id: int) -> FinanceWallet:
        wallet = await db.get(FinanceWallet, wallet_id)
        if wallet is None:
            raise FinanceNotFound("Portefeuille introuvable.")
        return wallet

    @staticmethod
    async def update(db: AsyncSession, wallet_id: int, data, actor=None) -> FinanceWallet:
        wallet = await WalletService.get(db, wallet_id)
        if data.name is not None:
            name = data.name.strip()
            if not name:
                raise FinanceValidation("Le nom du portefeuille ne peut pas être vide.")
            if name != wallet.name:
                taken = await db.scalar(
                    select(FinanceWallet).where(
                        FinanceWallet.name == name, FinanceWallet.id != wallet.id
                    )
                )
                if taken is not None:
                    raise FinanceConflict(
                        f"Un portefeuille nommé « {name} » existe déjà.",
                        code="wallet_name_taken",
                    )
                wallet.name = name
        if data.wallet_type is not None:
            wallet.wallet_type = data.wallet_type
        if data.allow_negative is not None:
            if not data.allow_negative and wallet.current_balance < 0:
                raise FinanceConflict(
                    "Impossible d'interdire le solde négatif tant que le solde est négatif.",
                    code="wallet_negative_balance",
                )
            wallet.allow_negative = data.allow_negative
        if data.is_active is not None:
            wallet.is_active = data.is_active
        if data.account_code is not None:
            wallet.account_code = data.account_code or None
        if data.description is not None:
            wallet.description = data.description

        await db.flush()
        await log_activity(
            db,
            actor=actor,
            action="WALLET_UPDATED",
            entity="wallet",
            entity_id=wallet.id,
            details={"name": wallet.name},
        )
        await db.flush()
        return wallet

    @staticmethod
    async def adjust(
        db: AsyncSession,
        wallet_id: int,
        *,
        amount,
        reason: str,
        occurred_on: date,
        actor=None,
        idempotency_key: Optional[str] = None,
    ) -> tuple[FinanceTransaction, bool]:
        reason = (reason or "").strip()
        if not reason:
            raise FinanceValidation("Le motif de l'ajustement est obligatoire.")
        signed = money(amount)
        if signed == 0:
            raise FinanceValidation("Le montant de l'ajustement ne peut pas être nul.")

        payload = {
            "wallet_id": wallet_id,
            "amount": str(signed),
            "reason": reason,
            "occurred_on": str(occurred_on),
        }
        event, duplicate = await IdempotencyService.begin(
            db, key=idempotency_key, event_type="WALLET_ADJUSTMENT", payload=payload
        )
        if duplicate:
            transaction = None
            if event is not None and event.resource_id is not None:
                transaction = await db.get(FinanceTransaction, event.resource_id)
            if transaction is None:
                raise FinanceConflict(
                    "L'ajustement d'origine est introuvable pour cette clé d'idempotence.",
                    code="idempotency_resource_missing",
                )
            return transaction, True

        wallet = await WalletService.get(db, wallet_id)
        if signed > 0:
            wallet_line = LedgerLine(
                account_kind=ACCOUNT_WALLET,
                direction=DIRECTION_IN,
                amount=signed,
                wallet_id=wallet.id,
                label="Ajustement manuel",
            )
            counter_line = LedgerLine(
                account_kind=ACCOUNT_EQUITY,
                direction=DIRECTION_OUT,
                amount=signed,
                account_code=DEFAULT_ADJUSTMENT_ACCOUNT,
                label="Contrepartie ajustement",
            )
        else:
            wallet_line = LedgerLine(
                account_kind=ACCOUNT_WALLET,
                direction=DIRECTION_OUT,
                amount=-signed,
                wallet_id=wallet.id,
                label="Ajustement manuel",
            )
            counter_line = LedgerLine(
                account_kind=ACCOUNT_EQUITY,
                direction=DIRECTION_IN,
                amount=-signed,
                account_code=DEFAULT_ADJUSTMENT_ACCOUNT,
                label="Contrepartie ajustement",
            )

        transaction = await LedgerService.post(
            db,
            transaction_type=TRANSACTION_ADJUSTMENT,
            occurred_on=occurred_on,
            lines=[wallet_line, counter_line],
            description=reason,
            details={"wallet_id": wallet.id, "amount": str(signed)},
            actor=actor,
        )
        wallet.updated_at = transaction.created_at
        await IdempotencyService.complete(
            db, event, resource_type="transaction", resource_id=transaction.id
        )
        await log_activity(
            db,
            actor=actor,
            action="WALLET_ADJUSTED",
            entity="wallet",
            entity_id=wallet.id,
            details={"amount": str(signed), "reason": reason},
            transaction_id=transaction.id,
        )
        await db.flush()
        return transaction, False

    @staticmethod
    async def movements(
        db: AsyncSession,
        wallet_id: int,
        *,
        date_from: Optional[date] = None,
        date_to: Optional[date] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[dict], int]:
        await WalletService.get(db, wallet_id)
        filters = [FinanceTransactionLine.wallet_id == wallet_id]
        if date_from is not None:
            filters.append(FinanceTransaction.occurred_on >= date_from)
        if date_to is not None:
            filters.append(FinanceTransaction.occurred_on <= date_to)

        count_stmt = (
            select(func.count(FinanceTransactionLine.id))
            .select_from(FinanceTransactionLine)
            .join(
                FinanceTransaction,
                FinanceTransaction.id == FinanceTransactionLine.transaction_id,
            )
            .where(*filters)
        )
        total = int((await db.scalar(count_stmt)) or 0)

        stmt = (
            select(FinanceTransactionLine, FinanceTransaction)
            .join(
                FinanceTransaction,
                FinanceTransaction.id == FinanceTransactionLine.transaction_id,
            )
            .where(*filters)
            .order_by(
                FinanceTransaction.occurred_on.desc(),
                FinanceTransaction.id.desc(),
                FinanceTransactionLine.id.desc(),
            )
            .limit(limit)
            .offset(offset)
        )
        rows = (await db.execute(stmt)).all()
        movements = []
        for line, transaction in rows:
            signed = line.amount if line.direction == DIRECTION_IN else -line.amount
            movements.append(
                {
                    "line_id": line.id,
                    "transaction_id": transaction.id,
                    "date": transaction.occurred_on,
                    "transaction_type": transaction.transaction_type,
                    "direction": line.direction,
                    "amount": float(line.amount),
                    "signed_amount": float(signed),
                    "description": transaction.description or line.label,
                    "reference": transaction.details,
                    "created_at": transaction.created_at,
                }
            )
        return movements, total
