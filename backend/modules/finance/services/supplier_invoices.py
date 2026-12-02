"""Factures fournisseurs : reconnaissance, paiements partiels et annulation."""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Optional

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..constants import (
    ACCOUNT_EXPENSE,
    ACCOUNT_PAYABLE,
    ACCOUNT_WALLET,
    DEFAULT_CURRENCY,
    DEFAULT_EXPENSE_ACCOUNT,
    DEFAULT_PAYABLE_ACCOUNT,
    DIRECTION_IN,
    DIRECTION_OUT,
    SUPPLIER_INVOICE_STATUS_CANCELLED,
    SUPPLIER_INVOICE_STATUS_OPEN,
    SUPPLIER_INVOICE_STATUS_PAID,
    SUPPLIER_INVOICE_STATUS_PARTIAL,
    TRANSACTION_SUPPLIER_INVOICE,
    TRANSACTION_SUPPLIER_PAYMENT,
)
from ..models import (
    FinanceSupplierInvoice,
    FinanceSupplierPayment,
    FinanceTransaction,
    FinanceWallet,
)
from .errors import FinanceConflict, FinanceNotFound, FinanceValidation
from .idempotency import IdempotencyService
from .ledger import LedgerLine, LedgerService, log_activity, money

OUTSTANDING_STATUSES = (
    SUPPLIER_INVOICE_STATUS_OPEN,
    SUPPLIER_INVOICE_STATUS_PARTIAL,
)


class SupplierInvoiceService:
    # --------------------------------------------------------------- helpers
    @staticmethod
    def _recompute(invoice: FinanceSupplierInvoice) -> None:
        invoice.outstanding_amount = money(
            invoice.original_amount - invoice.paid_amount
        )
        if invoice.status == SUPPLIER_INVOICE_STATUS_CANCELLED:
            return
        if invoice.outstanding_amount == 0:
            invoice.status = SUPPLIER_INVOICE_STATUS_PAID
        elif invoice.paid_amount > 0:
            invoice.status = SUPPLIER_INVOICE_STATUS_PARTIAL
        else:
            invoice.status = SUPPLIER_INVOICE_STATUS_OPEN

    @staticmethod
    def _to_dict(
        invoice: FinanceSupplierInvoice, *, today: Optional[date] = None
    ) -> dict:
        today = today or date.today()
        is_overdue = (
            invoice.due_date is not None
            and invoice.status in OUTSTANDING_STATUSES
            and invoice.due_date < today
        )
        days_overdue = (today - invoice.due_date).days if is_overdue else 0
        return {
            "id": invoice.id,
            "supplier_external_id": invoice.supplier_external_id,
            "supplier_name": invoice.supplier_name,
            "supplier_phone": invoice.supplier_phone,
            "reference": invoice.reference,
            "description": invoice.description,
            "source_module": invoice.source_module,
            "external_ref": invoice.external_ref,
            "original_amount": float(invoice.original_amount),
            "paid_amount": float(invoice.paid_amount),
            "outstanding_amount": float(invoice.outstanding_amount),
            "issue_date": invoice.issue_date,
            "due_date": invoice.due_date,
            "status": invoice.status,
            "account_code": invoice.account_code,
            "notes": invoice.notes,
            "attachment_url": invoice.attachment_url,
            "is_overdue": is_overdue,
            "days_overdue": days_overdue,
            "transaction_id": invoice.recognition_transaction_id,
            "cancelled_transaction_id": invoice.cancelled_transaction_id,
            "created_at": invoice.created_at,
            "updated_at": invoice.updated_at,
        }

    @staticmethod
    def _payment_to_dict(
        payment: FinanceSupplierPayment,
        *,
        wallet_name: Optional[str] = None,
        duplicate: bool = False,
    ) -> dict:
        return {
            "id": payment.id,
            "invoice_id": payment.invoice_id,
            "wallet_id": payment.wallet_id,
            "wallet_name": wallet_name,
            "amount": float(payment.amount),
            "payment_date": payment.payment_date,
            "method": payment.method,
            "reference": payment.reference,
            "notes": payment.notes,
            "transaction_id": payment.transaction_id,
            "created_at": payment.created_at,
            "duplicate": duplicate,
        }

    @staticmethod
    async def _lock_invoice(
        db: AsyncSession, invoice_id: int
    ) -> FinanceSupplierInvoice:
        invoice = await db.scalar(
            select(FinanceSupplierInvoice)
            .where(FinanceSupplierInvoice.id == invoice_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if invoice is None:
            raise FinanceNotFound("Facture fournisseur introuvable.")
        return invoice

    @staticmethod
    async def get(db: AsyncSession, invoice_id: int) -> FinanceSupplierInvoice:
        invoice = await db.get(FinanceSupplierInvoice, invoice_id)
        if invoice is None:
            raise FinanceNotFound("Facture fournisseur introuvable.")
        return invoice

    @staticmethod
    async def _wallet_name(db: AsyncSession, wallet_id: int) -> Optional[str]:
        wallet = await db.get(FinanceWallet, wallet_id)
        return wallet.name if wallet is not None else None

    @staticmethod
    def _apply_fields(
        invoice: FinanceSupplierInvoice,
        payload,
        *,
        source_module=None,
        external_ref=None,
        preserve_account_code: bool = False,
    ) -> None:
        invoice.supplier_external_id = payload.supplier_external_id
        invoice.supplier_name = payload.supplier_name.strip()
        invoice.supplier_phone = payload.supplier_phone
        invoice.reference = payload.reference
        invoice.description = payload.description
        invoice.source_module = source_module
        invoice.external_ref = external_ref
        invoice.issue_date = payload.issue_date
        invoice.due_date = payload.due_date
        if payload.account_code:
            invoice.account_code = payload.account_code
        elif not preserve_account_code or not invoice.account_code:
            invoice.account_code = DEFAULT_EXPENSE_ACCOUNT
        invoice.notes = payload.notes

    @staticmethod
    async def _post_recognition(
        db: AsyncSession,
        *,
        amount: Decimal,
        account_code: Optional[str],
        occurred_on: date,
        description: Optional[str],
        details: dict,
        actor=None,
        idempotency_key: Optional[str] = None,
    ) -> FinanceTransaction:
        return await LedgerService.post(
            db,
            transaction_type=TRANSACTION_SUPPLIER_INVOICE,
            occurred_on=occurred_on,
            lines=[
                LedgerLine(
                    account_kind=ACCOUNT_EXPENSE,
                    direction=DIRECTION_IN,
                    amount=amount,
                    account_code=account_code or DEFAULT_EXPENSE_ACCOUNT,
                    label="Facture fournisseur",
                    reference_type="supplier_invoice",
                ),
                LedgerLine(
                    account_kind=ACCOUNT_PAYABLE,
                    direction=DIRECTION_OUT,
                    amount=amount,
                    account_code=DEFAULT_PAYABLE_ACCOUNT,
                    label="Dette fournisseur",
                    reference_type="supplier_invoice",
                ),
            ],
            description=description or "Facture fournisseur",
            idempotency_key=idempotency_key,
            details=details,
            actor=actor,
            currency=DEFAULT_CURRENCY,
        )

    # ---------------------------------------------------------------- create
    @staticmethod
    async def _create_new(
        db: AsyncSession,
        payload,
        *,
        actor=None,
        event=None,
        source_module=None,
        external_ref=None,
    ) -> dict:
        amount = money(payload.original_amount)
        if amount <= 0:
            raise FinanceValidation("Le montant de la facture doit être positif.")

        transaction = await SupplierInvoiceService._post_recognition(
            db,
            amount=amount,
            account_code=payload.account_code,
            occurred_on=payload.issue_date,
            description=payload.description or f"Facture {payload.supplier_name}",
            details={
                "supplier_name": payload.supplier_name,
                "original_amount": str(amount),
            },
            actor=actor,
            idempotency_key=payload.idempotency_key,
        )

        invoice = FinanceSupplierInvoice(
            supplier_external_id=payload.supplier_external_id,
            supplier_name=payload.supplier_name.strip(),
            supplier_phone=payload.supplier_phone,
            reference=payload.reference,
            description=payload.description,
            source_module=source_module,
            external_ref=external_ref,
            original_amount=amount,
            paid_amount=Decimal("0.00"),
            outstanding_amount=amount,
            issue_date=payload.issue_date,
            due_date=payload.due_date,
            status=SUPPLIER_INVOICE_STATUS_OPEN,
            account_code=payload.account_code or DEFAULT_EXPENSE_ACCOUNT,
            notes=payload.notes,
            attachment_url=getattr(payload, "attachment_url", None),
            recognition_transaction_id=transaction.id,
        )
        db.add(invoice)
        await db.flush()

        transaction.details = {
            **(transaction.details or {}),
            "supplier_invoice_id": invoice.id,
        }
        await IdempotencyService.complete(
            db, event, resource_type="supplier_invoice", resource_id=invoice.id
        )
        await log_activity(
            db,
            actor=actor,
            action="SUPPLIER_INVOICE_CREATED",
            entity="supplier_invoice",
            entity_id=invoice.id,
            details={"supplier": invoice.supplier_name, "amount": str(amount)},
            transaction_id=transaction.id,
        )
        await db.flush()
        return SupplierInvoiceService._to_dict(invoice)

    @staticmethod
    async def create(db: AsyncSession, payload, actor=None) -> dict:
        event, duplicate = await IdempotencyService.begin(
            db,
            key=payload.idempotency_key,
            event_type="SUPPLIER_INVOICE",
            payload=payload.model_dump(mode="json"),
        )
        if duplicate:
            invoice = None
            if event is not None and event.resource_id is not None:
                invoice = await db.get(
                    FinanceSupplierInvoice, event.resource_id
                )
            if invoice is None:
                raise FinanceConflict(
                    "La facture d'origine est introuvable pour cette clé d'idempotence.",
                    code="idempotency_resource_missing",
                )
            data = SupplierInvoiceService._to_dict(invoice)
            data["duplicate"] = True
            return data

        return await SupplierInvoiceService._create_new(
            db, payload, actor=actor, event=event
        )

    # ------------------------------------------------------------- integration
    @staticmethod
    async def upsert_from_integration(
        db: AsyncSession, payload, actor=None
    ) -> dict:
        event, duplicate = await IdempotencyService.begin(
            db,
            key=payload.idempotency_key,
            event_type="SUPPLIER_INVOICE",
            payload=payload.model_dump(mode="json"),
            direction="INBOUND",
        )
        if duplicate:
            invoice = None
            if event is not None and event.resource_id is not None:
                invoice = await db.get(
                    FinanceSupplierInvoice, event.resource_id
                )
            if invoice is None:
                raise FinanceConflict(
                    "La facture d'origine est introuvable pour cette clé d'idempotence.",
                    code="idempotency_resource_missing",
                )
            data = SupplierInvoiceService._to_dict(invoice)
            data["duplicate"] = True
            return data

        existing = await db.scalar(
            select(FinanceSupplierInvoice)
            .where(
                FinanceSupplierInvoice.source_module == payload.source_module,
                FinanceSupplierInvoice.external_ref == payload.external_ref,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if existing is None:
            return await SupplierInvoiceService._create_new(
                db,
                payload,
                actor=actor,
                event=event,
                source_module=payload.source_module,
                external_ref=payload.external_ref,
            )

        new_amount = money(payload.original_amount)
        if new_amount < existing.paid_amount:
            raise FinanceConflict(
                "Le nouveau montant est inférieur aux paiements déjà enregistrés.",
                code="supplier_invoice_amount_below_paid",
            )

        # Le montant de la dette a changé : on annule l'ancienne reconnaissance
        # puis on en poste une nouvelle. Les paiements restent intacts.
        if new_amount != existing.original_amount:
            old_transaction = await db.get(
                FinanceTransaction, existing.recognition_transaction_id
            )
            if old_transaction is None:
                raise FinanceNotFound("Écriture de la facture introuvable.")
            await LedgerService.reverse(
                db,
                old_transaction,
                reason="Correction de facture fournisseur",
                actor=actor,
            )
            transaction = await SupplierInvoiceService._post_recognition(
                db,
                amount=new_amount,
                account_code=payload.account_code or existing.account_code,
                occurred_on=payload.issue_date,
                description=payload.description
                or f"Facture {payload.supplier_name}",
                details={
                    "supplier_name": payload.supplier_name,
                    "original_amount": str(new_amount),
                    "correction_of": existing.id,
                },
                actor=actor,
            )
            existing.recognition_transaction_id = transaction.id
            existing.original_amount = new_amount

        SupplierInvoiceService._apply_fields(
            existing,
            payload,
            source_module=payload.source_module,
            external_ref=payload.external_ref,
            preserve_account_code=True,
        )
        SupplierInvoiceService._recompute(existing)
        existing.updated_at = datetime.now(timezone.utc)
        await IdempotencyService.complete(
            db, event, resource_type="supplier_invoice", resource_id=existing.id
        )
        await log_activity(
            db,
            actor=actor,
            action="SUPPLIER_INVOICE_UPDATED",
            entity="supplier_invoice",
            entity_id=existing.id,
            details={
                "source_module": payload.source_module,
                "external_ref": payload.external_ref,
                "original_amount": str(new_amount),
            },
        )
        await db.flush()
        data = SupplierInvoiceService._to_dict(existing)
        data["updated"] = True
        return data

    # ------------------------------------------------------------------ list
    @staticmethod
    def _filters(
        *,
        status=None,
        supplier_external_id=None,
        source_module=None,
        overdue=None,
        date_from=None,
        date_to=None,
        search=None,
    ) -> list:
        filters = []
        if status is not None:
            filters.append(FinanceSupplierInvoice.status == status)
        if supplier_external_id is not None:
            filters.append(
                FinanceSupplierInvoice.supplier_external_id == supplier_external_id
            )
        if source_module is not None:
            filters.append(FinanceSupplierInvoice.source_module == source_module)
        if overdue is True:
            filters.extend(
                [
                    FinanceSupplierInvoice.due_date.is_not(None),
                    FinanceSupplierInvoice.due_date < date.today(),
                    FinanceSupplierInvoice.status.in_(OUTSTANDING_STATUSES),
                ]
            )
        elif overdue is False:
            filters.append(
                or_(
                    FinanceSupplierInvoice.due_date.is_(None),
                    FinanceSupplierInvoice.due_date >= date.today(),
                    FinanceSupplierInvoice.status.notin_(OUTSTANDING_STATUSES),
                )
            )
        if date_from is not None:
            filters.append(FinanceSupplierInvoice.issue_date >= date_from)
        if date_to is not None:
            filters.append(FinanceSupplierInvoice.issue_date <= date_to)
        if search:
            pattern = f"%{search.strip()}%"
            filters.append(
                or_(
                    FinanceSupplierInvoice.supplier_name.ilike(pattern),
                    FinanceSupplierInvoice.reference.ilike(pattern),
                    FinanceSupplierInvoice.external_ref.ilike(pattern),
                    FinanceSupplierInvoice.description.ilike(pattern),
                )
            )
        return filters

    @staticmethod
    async def list(
        db: AsyncSession,
        *,
        status=None,
        supplier_external_id=None,
        source_module=None,
        overdue=None,
        date_from=None,
        date_to=None,
        search=None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict:
        filters = SupplierInvoiceService._filters(
            status=status,
            supplier_external_id=supplier_external_id,
            source_module=source_module,
            overdue=overdue,
            date_from=date_from,
            date_to=date_to,
            search=search,
        )
        total = int(
            (
                await db.scalar(
                    select(func.count(FinanceSupplierInvoice.id)).where(*filters)
                )
            )
            or 0
        )
        rows = list(
            (
                await db.execute(
                    select(FinanceSupplierInvoice)
                    .where(*filters)
                    .order_by(
                        FinanceSupplierInvoice.due_date.asc().nulls_last(),
                        FinanceSupplierInvoice.id.desc(),
                    )
                    .limit(limit)
                    .offset(offset)
                )
            )
            .scalars()
            .all()
        )

        summary_filters = [
            *filters,
            FinanceSupplierInvoice.status.in_(OUTSTANDING_STATUSES),
        ]
        outstanding = await db.scalar(
            select(
                func.coalesce(func.sum(FinanceSupplierInvoice.outstanding_amount), 0)
            ).where(*summary_filters)
        )
        overdue_amount = await db.scalar(
            select(
                func.coalesce(func.sum(FinanceSupplierInvoice.outstanding_amount), 0)
            ).where(
                *summary_filters,
                FinanceSupplierInvoice.due_date.is_not(None),
                FinanceSupplierInvoice.due_date < date.today(),
            )
        )
        count = await db.scalar(
            select(func.count(FinanceSupplierInvoice.id)).where(*summary_filters)
        )
        by_supplier_rows = (
            await db.execute(
                select(
                    FinanceSupplierInvoice.supplier_name,
                    func.coalesce(
                        func.sum(FinanceSupplierInvoice.outstanding_amount), 0
                    ),
                )
                .where(*summary_filters)
                .group_by(FinanceSupplierInvoice.supplier_name)
                .order_by(
                    func.sum(FinanceSupplierInvoice.outstanding_amount).desc()
                )
            )
        ).all()

        return {
            "invoices": [
                SupplierInvoiceService._to_dict(row) for row in rows
            ],
            "total": total,
            "summary": {
                "outstanding": float(outstanding or 0),
                "overdue": float(overdue_amount or 0),
                "count": int(count or 0),
                "by_supplier": {
                    name: float(value) for name, value in by_supplier_rows
                },
            },
        }

    # ---------------------------------------------------------------- update
    @staticmethod
    async def update(
        db: AsyncSession, invoice_id: int, payload, actor=None
    ) -> dict:
        invoice = await SupplierInvoiceService._lock_invoice(db, invoice_id)
        if invoice.status == SUPPLIER_INVOICE_STATUS_CANCELLED:
            raise FinanceConflict(
                "Une facture annulée ne peut plus être modifiée.",
                code="supplier_invoice_cancelled",
            )
        if payload.supplier_name is not None:
            invoice.supplier_name = payload.supplier_name.strip()
        if payload.supplier_phone is not None:
            invoice.supplier_phone = payload.supplier_phone
        if payload.reference is not None:
            invoice.reference = payload.reference
        if payload.description is not None:
            invoice.description = payload.description
        if payload.due_date is not None:
            if payload.due_date < invoice.issue_date:
                raise FinanceValidation(
                    "La date d'échéance ne peut pas précéder la date d'émission."
                )
            invoice.due_date = payload.due_date
        if payload.account_code is not None:
            invoice.account_code = payload.account_code or None
        if payload.notes is not None:
            invoice.notes = payload.notes
        if getattr(payload, "attachment_url", None) is not None:
            invoice.attachment_url = payload.attachment_url or None
        invoice.updated_at = datetime.now(timezone.utc)
        await log_activity(
            db,
            actor=actor,
            action="SUPPLIER_INVOICE_UPDATED",
            entity="supplier_invoice",
            entity_id=invoice.id,
            details={"fields": list(payload.model_dump(exclude_none=True).keys())},
        )
        await db.flush()
        return SupplierInvoiceService._to_dict(invoice)

    # --------------------------------------------------------------- payment
    @staticmethod
    async def pay(
        db: AsyncSession, invoice_id: int, payload, actor=None
    ) -> dict:
        event, duplicate = await IdempotencyService.begin(
            db,
            key=payload.idempotency_key,
            event_type="SUPPLIER_PAYMENT",
            payload={"invoice_id": invoice_id, **payload.model_dump(mode="json")},
        )
        if duplicate:
            payment = None
            if event is not None and event.resource_id is not None:
                payment = await db.get(FinanceSupplierPayment, event.resource_id)
            if payment is None:
                raise FinanceConflict(
                    "Le paiement d'origine est introuvable pour cette clé d'idempotence.",
                    code="idempotency_resource_missing",
                )
            wallet_name = await SupplierInvoiceService._wallet_name(
                db, payment.wallet_id
            )
            return SupplierInvoiceService._payment_to_dict(
                payment, wallet_name=wallet_name, duplicate=True
            )

        invoice = await SupplierInvoiceService._lock_invoice(db, invoice_id)
        if invoice.status == SUPPLIER_INVOICE_STATUS_CANCELLED:
            raise FinanceConflict(
                "Cette facture est annulée.", code="supplier_invoice_cancelled"
            )
        if invoice.status == SUPPLIER_INVOICE_STATUS_PAID:
            raise FinanceConflict(
                "Cette facture est déjà entièrement payée.",
                code="supplier_invoice_paid",
            )

        amount = money(payload.amount)
        if amount <= 0:
            raise FinanceValidation("Le montant du paiement doit être positif.")
        if amount > invoice.outstanding_amount:
            raise FinanceConflict(
                "Le montant dépasse le reste à payer.", code="overpayment"
            )
        wallet = await db.get(FinanceWallet, payload.wallet_id)
        if wallet is None:
            raise FinanceNotFound("Portefeuille introuvable.")
        if not wallet.is_active:
            raise FinanceConflict(
                f"Le portefeuille « {wallet.name} » est inactif.",
                code="wallet_inactive",
            )

        transaction = await LedgerService.post(
            db,
            transaction_type=TRANSACTION_SUPPLIER_PAYMENT,
            occurred_on=payload.payment_date,
            lines=[
                LedgerLine(
                    account_kind=ACCOUNT_WALLET,
                    direction=DIRECTION_OUT,
                    amount=amount,
                    wallet_id=wallet.id,
                    label=f"Paiement fournisseur {invoice.supplier_name}",
                    reference_type="supplier_invoice",
                    reference_id=invoice.id,
                ),
                LedgerLine(
                    account_kind=ACCOUNT_PAYABLE,
                    direction=DIRECTION_IN,
                    amount=amount,
                    account_code=DEFAULT_PAYABLE_ACCOUNT,
                    label=f"Règlement facture #{invoice.id}",
                    reference_type="supplier_invoice",
                    reference_id=invoice.id,
                ),
            ],
            description=payload.notes
            or f"Paiement facture fournisseur #{invoice.id}",
            idempotency_key=payload.idempotency_key,
            details={
                "supplier_invoice_id": invoice.id,
                "wallet_id": wallet.id,
                "amount": str(amount),
            },
            actor=actor,
            currency=wallet.currency,
        )

        invoice.paid_amount = money(invoice.paid_amount + amount)
        SupplierInvoiceService._recompute(invoice)
        invoice.updated_at = datetime.now(timezone.utc)

        payment = FinanceSupplierPayment(
            invoice_id=invoice.id,
            wallet_id=wallet.id,
            amount=amount,
            payment_date=payload.payment_date,
            method=payload.method,
            reference=payload.reference,
            notes=payload.notes,
            transaction_id=transaction.id,
            idempotency_key=payload.idempotency_key,
            created_by_id=getattr(actor, "id", None),
            created_by_name=getattr(actor, "username", None),
        )
        db.add(payment)
        await db.flush()

        await IdempotencyService.complete(
            db, event, resource_type="supplier_payment", resource_id=payment.id
        )
        await log_activity(
            db,
            actor=actor,
            action="SUPPLIER_INVOICE_PAID",
            entity="supplier_invoice",
            entity_id=invoice.id,
            details={"amount": str(amount), "wallet_id": wallet.id},
            transaction_id=transaction.id,
        )
        await db.flush()
        return SupplierInvoiceService._payment_to_dict(
            payment, wallet_name=wallet.name
        )

    # --------------------------------------------------------------- cancel
    @staticmethod
    async def cancel(
        db: AsyncSession, invoice_id: int, *, reason: str, actor=None
    ) -> dict:
        invoice = await SupplierInvoiceService._lock_invoice(db, invoice_id)
        if invoice.status == SUPPLIER_INVOICE_STATUS_CANCELLED:
            raise FinanceConflict(
                "Cette facture est déjà annulée.", code="already_cancelled"
            )
        if invoice.paid_amount > 0:
            raise FinanceConflict(
                "Impossible d'annuler une facture déjà partiellement payée.",
                code="supplier_invoice_has_payments",
            )
        transaction = await db.get(
            FinanceTransaction, invoice.recognition_transaction_id
        )
        if transaction is None:
            raise FinanceNotFound("Écriture de la facture introuvable.")
        reversal = await LedgerService.reverse(
            db,
            transaction,
            reason=(reason or "").strip() or "Annulation de facture fournisseur",
            actor=actor,
        )
        invoice.status = SUPPLIER_INVOICE_STATUS_CANCELLED
        invoice.cancelled_transaction_id = reversal.id
        invoice.updated_at = datetime.now(timezone.utc)
        await log_activity(
            db,
            actor=actor,
            action="SUPPLIER_INVOICE_CANCELLED",
            entity="supplier_invoice",
            entity_id=invoice.id,
            details={"reason": reason},
            transaction_id=reversal.id,
        )
        await db.flush()
        return SupplierInvoiceService._to_dict(invoice)

    # -------------------------------------------------------------- payments
    @staticmethod
    async def payments(
        db: AsyncSession,
        invoice_id: int,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> dict:
        await SupplierInvoiceService.get(db, invoice_id)
        total = int(
            (
                await db.scalar(
                    select(func.count(FinanceSupplierPayment.id)).where(
                        FinanceSupplierPayment.invoice_id == invoice_id
                    )
                )
            )
            or 0
        )
        rows = list(
            (
                await db.execute(
                    select(FinanceSupplierPayment)
                    .where(FinanceSupplierPayment.invoice_id == invoice_id)
                    .order_by(
                        FinanceSupplierPayment.payment_date.desc(),
                        FinanceSupplierPayment.id.desc(),
                    )
                    .limit(limit)
                    .offset(offset)
                )
            )
            .scalars()
            .all()
        )
        wallet_ids = {row.wallet_id for row in rows}
        names: dict[int, str] = {}
        if wallet_ids:
            wallet_rows = await db.execute(
                select(FinanceWallet.id, FinanceWallet.name).where(
                    FinanceWallet.id.in_(wallet_ids)
                )
            )
            names = {row_id: name for row_id, name in wallet_rows.all()}
        return {
            "payments": [
                SupplierInvoiceService._payment_to_dict(
                    row, wallet_name=names.get(row.wallet_id)
                )
                for row in rows
            ],
            "total": total,
        }
