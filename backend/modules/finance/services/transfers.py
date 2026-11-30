"""Transferts internes entre portefeuilles, frais optionnels inclus."""

from __future__ import annotations

from datetime import date
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..constants import (
    ACCOUNT_EXPENSE,
    ACCOUNT_WALLET,
    DEFAULT_TRANSFER_FEE_ACCOUNT,
    DIRECTION_IN,
    DIRECTION_OUT,
    TRANSACTION_TRANSFER,
    TRANSFER_CANCELLED,
    TRANSFER_POSTED,
)
from ..models import FinanceTransaction, FinanceTransfer, FinanceWallet
from .errors import FinanceConflict, FinanceNotFound, FinanceValidation
from .idempotency import IdempotencyService
from .ledger import LedgerLine, LedgerService, log_activity, money


class TransferService:
    @staticmethod
    async def create(db: AsyncSession, data, actor=None) -> tuple[FinanceTransfer, bool]:
        amount = money(data.amount)
        if amount <= 0:
            raise FinanceValidation("Le montant du transfert doit être strictement positif.")
        fee = money(data.fee_amount or 0)
        if fee < 0:
            raise FinanceValidation("Les frais de transfert ne peuvent pas être négatifs.")
        if data.from_wallet_id == data.to_wallet_id:
            raise FinanceValidation("Les portefeuilles source et destination doivent différer.")

        payload = {
            "from_wallet_id": data.from_wallet_id,
            "to_wallet_id": data.to_wallet_id,
            "amount": str(amount),
            "fee_amount": str(fee),
            "transfer_date": str(data.transfer_date),
            "reference": data.reference,
            "notes": data.notes,
        }
        event, duplicate = await IdempotencyService.begin(
            db,
            key=data.idempotency_key,
            event_type="TRANSFER",
            payload=payload,
        )
        if duplicate:
            transfer = None
            if event is not None and event.resource_id is not None:
                transfer = await db.get(FinanceTransfer, event.resource_id)
            if transfer is None:
                raise FinanceConflict(
                    "Le transfert d'origine est introuvable pour cette clé d'idempotence.",
                    code="idempotency_resource_missing",
                )
            return transfer, True

        from_wallet = await db.get(FinanceWallet, data.from_wallet_id)
        to_wallet = await db.get(FinanceWallet, data.to_wallet_id)
        if from_wallet is None:
            raise FinanceNotFound("Portefeuille source introuvable.")
        if to_wallet is None:
            raise FinanceNotFound("Portefeuille destination introuvable.")
        if from_wallet.currency != to_wallet.currency:
            raise FinanceValidation(
                "Les portefeuilles source et destination n'utilisent pas la même devise."
            )

        lines = [
            LedgerLine(
                account_kind=ACCOUNT_WALLET,
                direction=DIRECTION_OUT,
                amount=amount + fee,
                wallet_id=from_wallet.id,
                label="Transfert sortant",
                reference_type="transfer",
            ),
            LedgerLine(
                account_kind=ACCOUNT_WALLET,
                direction=DIRECTION_IN,
                amount=amount,
                wallet_id=to_wallet.id,
                label="Transfert entrant",
                reference_type="transfer",
            ),
        ]
        if fee > 0:
            lines.append(
                LedgerLine(
                    account_kind=ACCOUNT_EXPENSE,
                    direction=DIRECTION_IN,
                    amount=fee,
                    account_code=data.fee_account_code or DEFAULT_TRANSFER_FEE_ACCOUNT,
                    label="Frais de transfert",
                    reference_type="transfer",
                )
            )

        transaction = await LedgerService.post(
            db,
            transaction_type=TRANSACTION_TRANSFER,
            occurred_on=data.transfer_date,
            lines=lines,
            description=data.notes or "Transfert interne",
            idempotency_key=data.idempotency_key,
            details={
                "from_wallet_id": from_wallet.id,
                "to_wallet_id": to_wallet.id,
                "amount": str(amount),
                "fee_amount": str(fee),
            },
            actor=actor,
            currency=from_wallet.currency,
        )

        transfer = FinanceTransfer(
            from_wallet_id=from_wallet.id,
            to_wallet_id=to_wallet.id,
            amount=amount,
            fee_amount=fee,
            fee_account_code=data.fee_account_code or (
                DEFAULT_TRANSFER_FEE_ACCOUNT if fee > 0 else None
            ),
            transfer_date=data.transfer_date,
            reference=data.reference,
            notes=data.notes,
            status=TRANSFER_POSTED,
            transaction_id=transaction.id,
            created_by_id=getattr(actor, "id", None),
            created_by_name=getattr(actor, "username", None),
        )
        db.add(transfer)
        await db.flush()

        # Rattache l'écriture au transfert pour l'audit.
        transaction.details = {
            **(transaction.details or {}),
            "transfer_id": transfer.id,
        }

        await IdempotencyService.complete(
            db, event, resource_type="transfer", resource_id=transfer.id
        )
        await log_activity(
            db,
            actor=actor,
            action="TRANSFER_CREATED",
            entity="transfer",
            entity_id=transfer.id,
            details=payload,
            transaction_id=transaction.id,
        )
        await db.flush()
        return transfer, False

    @staticmethod
    async def get(db: AsyncSession, transfer_id: int) -> FinanceTransfer:
        transfer = await db.get(FinanceTransfer, transfer_id)
        if transfer is None:
            raise FinanceNotFound("Transfert introuvable.")
        return transfer

    @staticmethod
    async def list(
        db: AsyncSession,
        *,
        date_from: Optional[date] = None,
        date_to: Optional[date] = None,
        wallet_id: Optional[int] = None,
        status: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[dict], int]:
        filters = []
        if date_from is not None:
            filters.append(FinanceTransfer.transfer_date >= date_from)
        if date_to is not None:
            filters.append(FinanceTransfer.transfer_date <= date_to)
        if wallet_id is not None:
            filters.append(
                (FinanceTransfer.from_wallet_id == wallet_id)
                | (FinanceTransfer.to_wallet_id == wallet_id)
            )
        if status is not None:
            filters.append(FinanceTransfer.status == status)

        total = int(
            (await db.scalar(select(func.count(FinanceTransfer.id)).where(*filters))) or 0
        )
        transfers = list(
            (
                await db.execute(
                    select(FinanceTransfer)
                    .where(*filters)
                    .order_by(
                        FinanceTransfer.transfer_date.desc(), FinanceTransfer.id.desc()
                    )
                    .limit(limit)
                    .offset(offset)
                )
            )
            .scalars()
            .all()
        )
        wallet_ids = {
            wallet_id
            for transfer in transfers
            for wallet_id in (transfer.from_wallet_id, transfer.to_wallet_id)
        }
        names: dict[int, str] = {}
        if wallet_ids:
            rows = await db.execute(
                select(FinanceWallet.id, FinanceWallet.name).where(
                    FinanceWallet.id.in_(wallet_ids)
                )
            )
            names = {wallet_id: name for wallet_id, name in rows.all()}

        return [
            TransferService._to_dict(transfer, names) for transfer in transfers
        ], total

    @staticmethod
    def _to_dict(
        transfer: FinanceTransfer, names: Optional[dict[int, str]] = None
    ) -> dict:
        names = names or {}
        return {
            "id": transfer.id,
            "from_wallet_id": transfer.from_wallet_id,
            "from_wallet_name": names.get(transfer.from_wallet_id),
            "to_wallet_id": transfer.to_wallet_id,
            "to_wallet_name": names.get(transfer.to_wallet_id),
            "amount": float(transfer.amount),
            "fee_amount": float(transfer.fee_amount),
            "transfer_date": transfer.transfer_date,
            "reference": transfer.reference,
            "notes": transfer.notes,
            "status": transfer.status,
            "transaction_id": transfer.transaction_id,
            "created_at": transfer.created_at,
        }

    @staticmethod
    async def cancel(
        db: AsyncSession,
        transfer_id: int,
        *,
        reason: str,
        actor=None,
    ) -> FinanceTransfer:
        transfer = await TransferService.get(db, transfer_id)
        if transfer.status == TRANSFER_CANCELLED:
            raise FinanceConflict("Ce transfert est déjà annulé.", code="already_cancelled")
        transaction = await db.get(FinanceTransaction, transfer.transaction_id)
        if transaction is None:
            raise FinanceNotFound("Écriture du transfert introuvable.")

        reversal = await LedgerService.reverse(
            db,
            transaction,
            reason=(reason or "").strip() or "Annulation de transfert",
            actor=actor,
        )
        transfer.status = TRANSFER_CANCELLED
        transfer.cancelled_transaction_id = reversal.id
        await log_activity(
            db,
            actor=actor,
            action="TRANSFER_CANCELLED",
            entity="transfer",
            entity_id=transfer.id,
            details={"reason": reason},
            transaction_id=reversal.id,
        )
        await db.flush()
        return transfer
