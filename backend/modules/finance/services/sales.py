"""Intégration des ventes validées dans la trésorerie.

Le module finance reçoit des **montants finaux** déjà calculés par la caisse :

- ``paid_amount`` : part réellement encaissée (espèces, banque, Mobile Money) ;
- ``client_credit_amount`` : part laissée à crédit au client ;
- ``insurance_amount`` : part due par l'assureur.

Il ne recalcule ni panier, ni remise, ni taux d'assurance : cette logique reste
dans le monolithe. Le service se contente de :

1. créditer le portefeuille correspondant au moyen de paiement ;
2. créer les créances client / assureur nécessaires ;
3. conserver une ligne de suivi par vente, idempotente sur l'identifiant de
   vente du monolithe.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Optional

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..constants import (
    ACCOUNT_INCOME,
    ACCOUNT_WALLET,
    DEFAULT_RECEIVABLE_ACCOUNTS,
    DEFAULT_SALES_ACCOUNT,
    DIRECTION_IN,
    DIRECTION_OUT,
    RECEIVABLE_STATUS_OPEN,
    SALE_STATUS_POSTED,
    TRANSACTION_SALES_RECEIPT,
)
from ..models import (
    FinanceReceivable,
    FinanceSale,
    FinanceTransaction,
    FinanceWallet,
)
from .errors import FinanceNotFound, FinanceValidation
from .ledger import LedgerLine, LedgerService, actor_fields, log_activity, money

# Correspondance moyen d'encaissement → type de portefeuille.
WALLET_TYPE_BY_METHOD = {
    "CASH": "CASH",
    "BANK": "BANK",
    "CARD": "BANK",
    "MOBILE_MONEY": "MOBILE_MONEY",
    "OTHER": "OTHER",
}
DEFAULT_WALLET_NAMES = {
    "CASH": "Caisse principale",
    "BANK": "Banque principale",
    "MOBILE_MONEY": "Mobile Money",
    "OTHER": "Autre portefeuille",
}


class SalesService:
    """Cas d'usage des ventes côté finance (lecture + intégration)."""

    # --------------------------------------------------------------- helpers
    @staticmethod
    async def _ensure_wallet(
        db: AsyncSession, payment_method: str, actor=None
    ) -> FinanceWallet:
        """Retourne le portefeuille qui reçoit le paiement, en le créant si besoin.

        La création automatique évite qu'un encaissement de vente soit perdu
        faute de portefeuille configuré. Le gérant peut ensuite renommer ou
        réorganiser ses portefeuilles sans impact sur les ventes passées.
        """
        wallet_type = WALLET_TYPE_BY_METHOD.get(payment_method, "CASH")
        wallet = await db.scalar(
            select(FinanceWallet)
            .where(
                FinanceWallet.wallet_type == wallet_type,
                FinanceWallet.is_active.is_(True),
            )
            .order_by(FinanceWallet.id)
        )
        if wallet is not None:
            return wallet

        # Un portefeuille du bon type existe mais a été désactivé : on le
        # réactive plutôt que d'en créer un doublon.
        wallet = await db.scalar(
            select(FinanceWallet)
            .where(FinanceWallet.wallet_type == wallet_type)
            .order_by(FinanceWallet.id)
        )
        if wallet is not None:
            wallet.is_active = True
            await db.flush()
            return wallet

        name = DEFAULT_WALLET_NAMES[wallet_type]
        name_taken = await db.scalar(
            select(FinanceWallet).where(FinanceWallet.name == name)
        )
        if name_taken is not None:
            # Nom déjà utilisé par un autre type : on suffixe pour rester lisible.
            name = f"{name} ({wallet_type})"

        wallet = FinanceWallet(
            name=name,
            wallet_type=wallet_type,
            currency="XOF",
            opening_balance=Decimal("0.00"),
            current_balance=Decimal("0.00"),
            allow_negative=False,
            is_active=True,
            description="Créé automatiquement pour recevoir les ventes.",
        )
        db.add(wallet)
        await db.flush()
        await log_activity(
            db,
            actor=actor,
            action="WALLET_CREATED",
            entity="wallet",
            entity_id=wallet.id,
            details={"name": wallet.name, "origin": "sales_integration"},
        )
        return wallet

    @staticmethod
    async def _receivable(
        db: AsyncSession,
        *,
        sale,
        receivable_type: str,
        external_ref: str,
        amount: Decimal,
        debtor_external_id: Optional[int],
        debtor_name: str,
        label: str,
        actor=None,
    ) -> FinanceReceivable:
        existing = await db.scalar(
            select(FinanceReceivable).where(
                FinanceReceivable.source_module == "sales",
                FinanceReceivable.external_ref == external_ref,
            )
        )
        if existing is not None:
            return existing

        receivable = FinanceReceivable(
            receivable_type=receivable_type,
            debtor_kind=receivable_type,
            debtor_external_id=debtor_external_id,
            debtor_name=(debtor_name or "").strip() or label,
            reference=sale.sale_number,
            description=f"{label} · vente {sale.sale_number}",
            source_module="sales",
            external_ref=external_ref,
            original_amount=amount,
            collected_amount=Decimal("0.00"),
            written_off_amount=Decimal("0.00"),
            outstanding_amount=amount,
            issue_date=sale.sale_date,
            due_date=None,
            status=RECEIVABLE_STATUS_OPEN,
            account_code=DEFAULT_RECEIVABLE_ACCOUNTS.get(receivable_type),
            notes=None,
        )
        db.add(receivable)
        await db.flush()
        await log_activity(
            db,
            actor=actor,
            action="RECEIVABLE_CREATED",
            entity="receivable",
            entity_id=receivable.id,
            details={
                "type": receivable_type,
                "amount": str(amount),
                "origin": "sales",
                "sale_id": sale.sale_external_id,
            },
        )
        return receivable

    @staticmethod
    def _to_dict(sale: FinanceSale, *, wallet_name: Optional[str] = None) -> dict:
        return {
            "id": sale.id,
            "sale_external_id": sale.sale_external_id,
            "sale_number": sale.sale_number,
            "customer_external_id": sale.customer_external_id,
            "customer_name": sale.customer_name,
            "insurer_external_id": sale.insurer_external_id,
            "insurer_name": sale.insurer_name,
            "payment_method": sale.payment_method,
            "payment_reference": sale.payment_reference,
            "sale_date": sale.sale_date,
            "total_amount": float(sale.total_amount),
            "paid_amount": float(sale.paid_amount),
            "client_credit_amount": float(sale.client_credit_amount),
            "insurance_amount": float(sale.insurance_amount),
            "wallet_id": sale.wallet_id,
            "wallet_name": wallet_name,
            "receipt_transaction_id": sale.receipt_transaction_id,
            "client_receivable_id": sale.client_receivable_id,
            "insurer_receivable_id": sale.insurer_receivable_id,
            "status": sale.status,
            "source": sale.source,
            "created_at": sale.created_at,
        }

    # ---------------------------------------------------------------- record
    @staticmethod
    async def get(db: AsyncSession, sale_id: int) -> dict:
        row = (
            await db.execute(
                select(FinanceSale, FinanceWallet.name)
                .outerjoin(FinanceWallet, FinanceSale.wallet_id == FinanceWallet.id)
                .where(FinanceSale.id == sale_id)
            )
        ).first()
        if row is None:
            raise FinanceNotFound("Vente financière introuvable.")
        sale, wallet_name = row
        return SalesService._to_dict(sale, wallet_name=wallet_name)

    @staticmethod
    async def record(db: AsyncSession, payload, actor=None) -> dict:
        """Enregistre une vente validée. Idempotent sur l'identifiant de vente."""
        existing = await db.scalar(
            select(FinanceSale).where(
                FinanceSale.sale_external_id == payload.sale_external_id
            )
        )
        if existing is not None:
            wallet = (
                await db.get(FinanceWallet, existing.wallet_id)
                if existing.wallet_id is not None
                else None
            )
            data = SalesService._to_dict(
                existing, wallet_name=wallet.name if wallet is not None else None
            )
            data["duplicate"] = True
            return data

        total = money(payload.total_amount)
        paid = money(payload.paid_amount)
        client_credit = money(payload.client_credit_amount)
        insurance = money(payload.insurance_amount)
        if total <= 0:
            raise FinanceValidation("Le montant de la vente doit être positif.")
        if paid + client_credit + insurance != total:
            raise FinanceValidation(
                "Les parts encaissée, à crédit et assureur ne totalisent pas la vente."
            )

        wallet = None
        receipt_transaction = None
        if paid > 0:
            wallet = await SalesService._ensure_wallet(
                db, payload.payment_method, actor=actor
            )
            receipt_key = f"sale:{payload.sale_external_id}:receipt"
            receipt_transaction = await db.scalar(
                select(FinanceTransaction).where(
                    FinanceTransaction.idempotency_key == receipt_key
                )
            )
            if receipt_transaction is None:
                receipt_transaction = await LedgerService.post(
                    db,
                    transaction_type=TRANSACTION_SALES_RECEIPT,
                    occurred_on=payload.sale_date,
                    description=f"Encaissement vente {payload.sale_number}",
                    idempotency_key=receipt_key,
                    details={
                        "sale_id": payload.sale_external_id,
                        "sale_number": payload.sale_number,
                        "payment_method": payload.payment_method,
                    },
                    actor=actor,
                    lines=[
                        LedgerLine(
                            account_kind=ACCOUNT_WALLET,
                            direction=DIRECTION_IN,
                            amount=paid,
                            wallet_id=wallet.id,
                            label=f"Vente {payload.sale_number}",
                            reference_type="sale",
                            reference_id=payload.sale_external_id,
                        ),
                        LedgerLine(
                            account_kind=ACCOUNT_INCOME,
                            direction=DIRECTION_OUT,
                            amount=paid,
                            account_code=DEFAULT_SALES_ACCOUNT,
                            label=f"Produits vente {payload.sale_number}",
                            reference_type="sale",
                            reference_id=payload.sale_external_id,
                        ),
                    ],
                )

        client_receivable = None
        if client_credit > 0:
            client_receivable = await SalesService._receivable(
                db,
                sale=payload,
                receivable_type="CLIENT",
                external_ref=f"sale-{payload.sale_external_id}-client",
                amount=client_credit,
                debtor_external_id=payload.customer_external_id,
                debtor_name=payload.customer_name or "Client",
                label="Vente à crédit",
                actor=actor,
            )

        insurer_receivable = None
        if insurance > 0:
            insurer_receivable = await SalesService._receivable(
                db,
                sale=payload,
                receivable_type="INSURER",
                external_ref=f"sale-{payload.sale_external_id}-insurer",
                amount=insurance,
                debtor_external_id=payload.insurer_external_id,
                debtor_name=payload.insurer_name or "Assurance",
                label="Part assurance",
                actor=actor,
            )

        created_by_id, created_by_name = actor_fields(actor)
        sale_row = FinanceSale(
            sale_external_id=payload.sale_external_id,
            sale_number=payload.sale_number,
            customer_external_id=payload.customer_external_id,
            customer_name=payload.customer_name,
            insurer_external_id=payload.insurer_external_id,
            insurer_name=payload.insurer_name,
            payment_method=payload.payment_method,
            payment_reference=payload.payment_reference,
            sale_date=payload.sale_date,
            total_amount=total,
            paid_amount=paid,
            client_credit_amount=client_credit,
            insurance_amount=insurance,
            wallet_id=wallet.id if wallet is not None else None,
            receipt_transaction_id=(
                receipt_transaction.id if receipt_transaction is not None else None
            ),
            client_receivable_id=(
                client_receivable.id if client_receivable is not None else None
            ),
            insurer_receivable_id=(
                insurer_receivable.id if insurer_receivable is not None else None
            ),
            status=SALE_STATUS_POSTED,
            source=payload.source,
            created_by_id=created_by_id,
            created_by_name=created_by_name,
        )
        db.add(sale_row)
        await db.flush()
        await log_activity(
            db,
            actor=actor,
            action="SALE_RECORDED",
            entity="sale",
            entity_id=sale_row.sale_external_id,
            transaction_id=sale_row.receipt_transaction_id,
            details={
                "sale_number": sale_row.sale_number,
                "paid": str(paid),
                "client_credit": str(client_credit),
                "insurance": str(insurance),
                "source": sale_row.source,
            },
        )
        await db.flush()
        data = SalesService._to_dict(
            sale_row, wallet_name=wallet.name if wallet is not None else None
        )
        data["duplicate"] = False
        return data

    # ------------------------------------------------------------------ list
    @staticmethod
    def _filters(
        *,
        date_from: Optional[date] = None,
        date_to: Optional[date] = None,
        payment_method: Optional[str] = None,
        status: Optional[str] = None,
        source: Optional[str] = None,
        search: Optional[str] = None,
    ) -> list:
        filters = []
        if date_from is not None:
            filters.append(FinanceSale.sale_date >= date_from)
        if date_to is not None:
            filters.append(FinanceSale.sale_date <= date_to)
        if payment_method:
            filters.append(FinanceSale.payment_method == payment_method)
        if status:
            filters.append(FinanceSale.status == status)
        if source:
            filters.append(FinanceSale.source == source)
        if search:
            pattern = f"%{search.strip()}%"
            filters.append(
                or_(
                    FinanceSale.sale_number.ilike(pattern),
                    FinanceSale.customer_name.ilike(pattern),
                    FinanceSale.payment_reference.ilike(pattern),
                )
            )
        return filters

    @staticmethod
    async def list(
        db: AsyncSession,
        *,
        date_from: Optional[date] = None,
        date_to: Optional[date] = None,
        payment_method: Optional[str] = None,
        status: Optional[str] = None,
        source: Optional[str] = None,
        search: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict:
        filters = SalesService._filters(
            date_from=date_from,
            date_to=date_to,
            payment_method=payment_method,
            status=status,
            source=source,
            search=search,
        )

        rows = (
            await db.execute(
                select(FinanceSale, FinanceWallet.name)
                .outerjoin(FinanceWallet, FinanceSale.wallet_id == FinanceWallet.id)
                .where(*filters)
                .order_by(FinanceSale.sale_date.desc(), FinanceSale.id.desc())
                .offset(offset)
                .limit(limit)
            )
        ).all()

        summary_row = (
            await db.execute(
                select(
                    func.coalesce(func.sum(FinanceSale.total_amount), 0),
                    func.coalesce(func.sum(FinanceSale.paid_amount), 0),
                    func.coalesce(func.sum(FinanceSale.client_credit_amount), 0),
                    func.coalesce(func.sum(FinanceSale.insurance_amount), 0),
                    func.count(FinanceSale.id),
                ).where(*filters)
            )
        ).one()

        return {
            "sales": [
                SalesService._to_dict(sale, wallet_name=wallet_name)
                for sale, wallet_name in rows
            ],
            "total": int(summary_row[4] or 0),
            "summary": {
                "total_sales": float(summary_row[0] or 0),
                "total_received": float(summary_row[1] or 0),
                "total_credit": float(summary_row[2] or 0),
                "total_insurance": float(summary_row[3] or 0),
                "count": int(summary_row[4] or 0),
            },
        }
