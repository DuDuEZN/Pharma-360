"""Moteur de journal interne en partie double.

Chaque opération métier crée une ``FinanceTransaction`` et des lignes
équilibrées (somme des entrées = somme des sorties). Les soldes des
portefeuilles sont mis à jour dans la même transaction PostgreSQL que les
lignes, après verrouillage ordonné (``SELECT ... FOR UPDATE``) pour éviter les
courses et les deadlocks.

Le gérant ne voit jamais ce journal : il sert de source d'audit et de base à
l'export comptable.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Iterable, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..constants import (
    ACCOUNT_WALLET,
    DEFAULT_CURRENCY,
    DIRECTION_IN,
    DIRECTION_OUT,
    MONEY_QUANT,
    TRANSACTION_POSTED,
    TRANSACTION_REVERSED,
)
from ..models import (
    FinanceActivityLog,
    FinanceTransaction,
    FinanceTransactionLine,
    FinanceWallet,
)
from .errors import FinanceConflict, FinanceNotFound, FinanceValidation


def money(value) -> Decimal:
    """Convertit une valeur en montant positif quantifié à 2 décimales."""
    try:
        amount = Decimal(str(value))
    except Exception as exc:  # noqa: BLE001 - message métier explicite
        raise FinanceValidation(f"Montant invalide : {value!r}") from exc
    return amount.quantize(MONEY_QUANT)


@dataclass
class LedgerLine:
    account_kind: str
    direction: str
    amount: Decimal
    wallet_id: Optional[int] = None
    account_code: Optional[str] = None
    label: Optional[str] = None
    reference_type: Optional[str] = None
    reference_id: Optional[int] = None

    def __post_init__(self) -> None:
        self.amount = money(self.amount)
        if self.amount <= 0:
            raise FinanceValidation("Le montant d'une ligne doit être strictement positif.")
        if self.direction not in (DIRECTION_IN, DIRECTION_OUT):
            raise FinanceValidation("Sens de ligne invalide (IN ou OUT attendu).")
        if self.account_kind == ACCOUNT_WALLET and self.wallet_id is None:
            raise FinanceValidation("Une ligne portefeuille doit référencer un portefeuille.")
        if self.wallet_id is not None and self.account_kind != ACCOUNT_WALLET:
            raise FinanceValidation(
                "Une ligne rattachée à un portefeuille doit être de nature WALLET."
            )


def actor_fields(actor) -> tuple[Optional[int], Optional[str]]:
    if actor is None:
        return None, None
    return getattr(actor, "id", None), getattr(actor, "username", None)


async def log_activity(
    db: AsyncSession,
    *,
    actor,
    action: str,
    entity: str,
    entity_id: Optional[int],
    details: Optional[dict] = None,
    transaction_id: Optional[int] = None,
) -> None:
    actor_id, actor_name = actor_fields(actor)
    db.add(
        FinanceActivityLog(
            actor_id=actor_id,
            actor_name=actor_name,
            action=action,
            entity=entity,
            entity_id=entity_id,
            details=details,
            transaction_id=transaction_id,
        )
    )


class LedgerService:
    # ------------------------------------------------------------------ locks
    @staticmethod
    async def lock_wallets(
        db: AsyncSession, wallet_ids: Iterable[int]
    ) -> dict[int, FinanceWallet]:
        ids = sorted({int(wallet_id) for wallet_id in wallet_ids if wallet_id is not None})
        if not ids:
            return {}
        result = await db.execute(
            select(FinanceWallet)
            .where(FinanceWallet.id.in_(ids))
            .order_by(FinanceWallet.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        wallets = {wallet.id: wallet for wallet in result.scalars().all()}
        missing = [wallet_id for wallet_id in ids if wallet_id not in wallets]
        if missing:
            raise FinanceNotFound(f"Portefeuille introuvable : {missing[0]}.")
        return wallets

    # ------------------------------------------------------------------- post
    @staticmethod
    async def post(
        db: AsyncSession,
        *,
        transaction_type: str,
        occurred_on: date,
        lines: Iterable[LedgerLine],
        description: Optional[str] = None,
        idempotency_key: Optional[str] = None,
        details: Optional[dict] = None,
        actor=None,
        reversal_of_id: Optional[int] = None,
        currency: str = DEFAULT_CURRENCY,
    ) -> FinanceTransaction:
        lines = list(lines)
        if not lines:
            raise FinanceValidation("Une opération doit contenir au moins une ligne.")

        total_in = sum(
            (line.amount for line in lines if line.direction == DIRECTION_IN), Decimal("0.00")
        ).quantize(MONEY_QUANT)
        total_out = sum(
            (line.amount for line in lines if line.direction == DIRECTION_OUT), Decimal("0.00")
        ).quantize(MONEY_QUANT)
        if total_in != total_out:
            raise FinanceValidation(
                "Écriture déséquilibrée : la somme des entrées doit égaler la somme des sorties."
            )
        if total_in <= 0:
            raise FinanceValidation("Le montant total de l'opération doit être positif.")

        wallets = await LedgerService.lock_wallets(
            db, (line.wallet_id for line in lines if line.wallet_id is not None)
        )

        # Contrôles par portefeuille avant toute écriture.
        deltas: dict[int, Decimal] = {}
        for line in lines:
            if line.wallet_id is None:
                continue
            wallet = wallets[line.wallet_id]
            if not wallet.is_active:
                raise FinanceConflict(
                    f"Le portefeuille « {wallet.name} » est inactif.",
                    code="wallet_inactive",
                )
            if wallet.currency != currency:
                raise FinanceValidation(
                    f"Devise incompatible pour le portefeuille « {wallet.name} »."
                )
            signed = line.amount if line.direction == DIRECTION_IN else -line.amount
            deltas[wallet.id] = deltas.get(wallet.id, Decimal("0.00")) + signed

        for wallet_id, delta in deltas.items():
            wallet = wallets[wallet_id]
            projected = money(wallet.current_balance + delta)
            if projected < 0 and not wallet.allow_negative:
                raise FinanceConflict(
                    f"Solde insuffisant dans le portefeuille « {wallet.name} ».",
                    code="insufficient_funds",
                )

        transaction = FinanceTransaction(
            transaction_type=transaction_type,
            status=TRANSACTION_POSTED,
            occurred_on=occurred_on,
            description=description,
            total_amount=total_in,
            idempotency_key=idempotency_key,
            reversal_of_id=reversal_of_id,
            details=details,
            created_by_id=actor_fields(actor)[0],
            created_by_name=actor_fields(actor)[1],
        )
        db.add(transaction)
        await db.flush()

        for line in lines:
            db.add(
                FinanceTransactionLine(
                    transaction_id=transaction.id,
                    account_kind=line.account_kind,
                    direction=line.direction,
                    amount=line.amount,
                    wallet_id=line.wallet_id,
                    account_code=line.account_code,
                    label=line.label,
                    reference_type=line.reference_type,
                    reference_id=line.reference_id,
                )
            )

        for wallet_id, delta in deltas.items():
            wallet = wallets[wallet_id]
            wallet.current_balance = money(wallet.current_balance + delta)
            wallet.updated_at = datetime.now(timezone.utc)

        await db.flush()
        return transaction

    # ---------------------------------------------------------------- reverse
    @staticmethod
    async def reverse(
        db: AsyncSession,
        transaction: FinanceTransaction,
        *,
        reason: str,
        actor=None,
        occurred_on: Optional[date] = None,
    ) -> FinanceTransaction:
        locked = await db.scalar(
            select(FinanceTransaction)
            .where(FinanceTransaction.id == transaction.id)
            .with_for_update()
        )
        if locked is None:
            raise FinanceNotFound("Opération financière introuvable.")
        if locked.status == TRANSACTION_REVERSED:
            raise FinanceConflict(
                "Cette opération a déjà été annulée.", code="already_reversed"
            )

        result = await db.execute(
            select(FinanceTransactionLine)
            .where(FinanceTransactionLine.transaction_id == locked.id)
            .order_by(FinanceTransactionLine.id)
        )
        original_lines = result.scalars().all()

        reversed_lines = [
            LedgerLine(
                account_kind=line.account_kind,
                direction=(
                    DIRECTION_OUT if line.direction == DIRECTION_IN else DIRECTION_IN
                ),
                amount=line.amount,
                wallet_id=line.wallet_id,
                account_code=line.account_code,
                label=f"Annulation : {line.label or ''}".strip(),
                reference_type=line.reference_type,
                reference_id=line.reference_id,
            )
            for line in original_lines
        ]

        reversal = await LedgerService.post(
            db,
            transaction_type="REVERSAL",
            occurred_on=occurred_on or date.today(),
            lines=reversed_lines,
            description=reason,
            details={"reversal_of_id": locked.id, "reason": reason},
            actor=actor,
            reversal_of_id=locked.id,
        )
        locked.status = TRANSACTION_REVERSED
        await db.flush()
        return reversal

    # -------------------------------------------------------------- coherence
    @staticmethod
    async def wallet_ledger_net(db: AsyncSession, wallet_id: int) -> Decimal:
        result = await db.execute(
            select(FinanceTransactionLine).where(
                FinanceTransactionLine.wallet_id == wallet_id
            )
        )
        net = Decimal("0.00")
        for line in result.scalars().all():
            net += line.amount if line.direction == DIRECTION_IN else -line.amount
        return net.quantize(MONEY_QUANT)
