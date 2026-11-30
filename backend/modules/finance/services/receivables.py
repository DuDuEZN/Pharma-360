"""Cas d'usage des créances et des encaissements partiels."""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Optional

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..constants import (
    ACCOUNT_EXPENSE,
    ACCOUNT_RECEIVABLE,
    ACCOUNT_WALLET,
    DEFAULT_RECEIVABLE_ACCOUNTS,
    DEFAULT_WRITE_OFF_ACCOUNT,
    DIRECTION_IN,
    DIRECTION_OUT,
    RECEIVABLE_STATUS_CANCELLED,
    RECEIVABLE_STATUS_OPEN,
    RECEIVABLE_STATUS_PAID,
    RECEIVABLE_STATUS_PARTIAL,
    RECEIVABLE_TYPES,
    TRANSACTION_RECEIVABLE_COLLECTION,
    TRANSACTION_RECEIVABLE_WRITE_OFF,
)
from ..models import (
    FinanceReceivable,
    FinanceReceivableCollection,
    FinanceTransaction,
    FinanceWallet,
)
from .errors import FinanceConflict, FinanceNotFound, FinanceValidation
from .idempotency import IdempotencyService
from .ledger import LedgerLine, LedgerService, log_activity, money

OUTSTANDING_STATUSES = (RECEIVABLE_STATUS_OPEN, RECEIVABLE_STATUS_PARTIAL)


class ReceivableService:
    # --------------------------------------------------------------- helpers
    @staticmethod
    def _recompute(receivable: FinanceReceivable) -> None:
        receivable.outstanding_amount = money(
            receivable.original_amount
            - receivable.collected_amount
            - receivable.written_off_amount
        )
        if receivable.status == RECEIVABLE_STATUS_CANCELLED:
            return
        if receivable.outstanding_amount == 0:
            receivable.status = RECEIVABLE_STATUS_PAID
        elif (
            receivable.collected_amount > 0 or receivable.written_off_amount > 0
        ):
            receivable.status = RECEIVABLE_STATUS_PARTIAL
        else:
            receivable.status = RECEIVABLE_STATUS_OPEN

    @staticmethod
    def _to_dict(receivable: FinanceReceivable, *, today: Optional[date] = None) -> dict:
        today = today or date.today()
        is_overdue = (
            receivable.due_date is not None
            and receivable.status in OUTSTANDING_STATUSES
            and receivable.due_date < today
        )
        days_overdue = (today - receivable.due_date).days if is_overdue else 0
        return {
            "id": receivable.id,
            "receivable_type": receivable.receivable_type,
            "debtor_kind": receivable.debtor_kind,
            "debtor_external_id": receivable.debtor_external_id,
            "debtor_name": receivable.debtor_name,
            "debtor_phone": receivable.debtor_phone,
            "reference": receivable.reference,
            "description": receivable.description,
            "source_module": receivable.source_module,
            "external_ref": receivable.external_ref,
            "original_amount": float(receivable.original_amount),
            "collected_amount": float(receivable.collected_amount),
            "written_off_amount": float(receivable.written_off_amount),
            "outstanding_amount": float(receivable.outstanding_amount),
            "issue_date": receivable.issue_date,
            "due_date": receivable.due_date,
            "status": receivable.status,
            "account_code": receivable.account_code,
            "notes": receivable.notes,
            "is_overdue": is_overdue,
            "days_overdue": days_overdue,
            "created_at": receivable.created_at,
            "updated_at": receivable.updated_at,
        }

    @staticmethod
    def _collection_to_dict(
        collection: FinanceReceivableCollection, *, duplicate: bool = False
    ) -> dict:
        return {
            "id": collection.id,
            "receivable_id": collection.receivable_id,
            "wallet_id": collection.wallet_id,
            "amount": float(collection.amount),
            "write_off_amount": float(collection.write_off_amount),
            "collection_date": collection.collection_date,
            "method": collection.method,
            "reference": collection.reference,
            "notes": collection.notes,
            "transaction_id": collection.transaction_id,
            "created_at": collection.created_at,
            "duplicate": duplicate,
        }

    @staticmethod
    async def _get_locked(db: AsyncSession, receivable_id: int) -> FinanceReceivable:
        receivable = await db.scalar(
            select(FinanceReceivable)
            .where(FinanceReceivable.id == receivable_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if receivable is None:
            raise FinanceNotFound("Créance introuvable.")
        return receivable

    @staticmethod
    async def get(db: AsyncSession, receivable_id: int) -> FinanceReceivable:
        receivable = await db.get(FinanceReceivable, receivable_id)
        if receivable is None:
            raise FinanceNotFound("Créance introuvable.")
        return receivable

    @staticmethod
    def _apply_create_fields(
        receivable: FinanceReceivable,
        payload,
        *,
        source_module=None,
        external_ref=None,
        preserve_account_code: bool = False,
    ) -> None:
        amount = money(payload.original_amount)
        if amount <= 0:
            raise FinanceValidation("Le montant de la créance doit être positif.")
        receivable.receivable_type = payload.receivable_type
        receivable.debtor_kind = payload.debtor.kind or payload.receivable_type
        receivable.debtor_external_id = payload.debtor.external_id
        receivable.debtor_name = payload.debtor.name.strip()
        receivable.debtor_phone = payload.debtor.phone
        receivable.reference = payload.reference
        receivable.description = payload.description
        receivable.source_module = source_module
        receivable.external_ref = external_ref
        receivable.original_amount = amount
        receivable.issue_date = payload.issue_date
        receivable.due_date = payload.due_date
        if payload.account_code:
            receivable.account_code = payload.account_code
        elif not preserve_account_code or not receivable.account_code:
            receivable.account_code = DEFAULT_RECEIVABLE_ACCOUNTS.get(
                payload.receivable_type
            )
        receivable.notes = payload.notes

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
        receivable = FinanceReceivable(
            original_amount=Decimal("0.00"),
            collected_amount=Decimal("0.00"),
            written_off_amount=Decimal("0.00"),
            outstanding_amount=Decimal("0.00"),
            status=RECEIVABLE_STATUS_OPEN,
            issue_date=payload.issue_date,
            debtor_kind=payload.debtor.kind or payload.receivable_type,
            debtor_name=payload.debtor.name,
            source_module=source_module,
            external_ref=external_ref,
        )
        ReceivableService._apply_create_fields(
            receivable,
            payload,
            source_module=source_module,
            external_ref=external_ref,
        )
        receivable.outstanding_amount = receivable.original_amount
        db.add(receivable)
        await db.flush()

        await IdempotencyService.complete(
            db, event, resource_type="receivable", resource_id=receivable.id
        )
        await log_activity(
            db,
            actor=actor,
            action="RECEIVABLE_CREATED",
            entity="receivable",
            entity_id=receivable.id,
            details={
                "type": receivable.receivable_type,
                "amount": str(receivable.original_amount),
            },
        )
        await db.flush()
        return ReceivableService._to_dict(receivable)

    @staticmethod
    async def create(db: AsyncSession, payload, actor=None) -> dict:
        event, duplicate = await IdempotencyService.begin(
            db,
            key=payload.idempotency_key,
            event_type="RECEIVABLE",
            payload=payload.model_dump(mode="json"),
        )
        if duplicate:
            receivable = None
            if event is not None and event.resource_id is not None:
                receivable = await db.get(FinanceReceivable, event.resource_id)
            if receivable is None:
                raise FinanceConflict(
                    "La créance d'origine est introuvable pour cette clé d'idempotence.",
                    code="idempotency_resource_missing",
                )
            data = ReceivableService._to_dict(receivable)
            data["duplicate"] = True
            return data

        return await ReceivableService._create_new(db, payload, actor=actor, event=event)

    # ------------------------------------------------------------- integration
    @staticmethod
    async def upsert_from_integration(db: AsyncSession, payload, actor=None) -> dict:
        event, duplicate = await IdempotencyService.begin(
            db,
            key=payload.idempotency_key,
            event_type="RECEIVABLE",
            payload=payload.model_dump(mode="json"),
            direction="INBOUND",
        )
        if duplicate:
            receivable = None
            if event is not None and event.resource_id is not None:
                receivable = await db.get(FinanceReceivable, event.resource_id)
            if receivable is None:
                raise FinanceConflict(
                    "La créance d'origine est introuvable pour cette clé d'idempotence.",
                    code="idempotency_resource_missing",
                )
            data = ReceivableService._to_dict(receivable)
            data["duplicate"] = True
            return data

        existing = await db.scalar(
            select(FinanceReceivable)
            .where(
                FinanceReceivable.source_module == payload.source_module,
                FinanceReceivable.external_ref == payload.external_ref,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if existing is not None:
            new_amount = money(payload.original_amount)
            if new_amount < existing.collected_amount + existing.written_off_amount:
                raise FinanceConflict(
                    "Le nouveau montant est inférieur aux encaissements déjà enregistrés.",
                    code="receivable_amount_below_collected",
                )
            ReceivableService._apply_create_fields(
                existing,
                payload,
                source_module=payload.source_module,
                external_ref=payload.external_ref,
                preserve_account_code=True,
            )
            existing.original_amount = new_amount
            ReceivableService._recompute(existing)
            existing.updated_at = datetime.now(timezone.utc)
            await IdempotencyService.complete(
                db, event, resource_type="receivable", resource_id=existing.id
            )
            await log_activity(
                db,
                actor=actor,
                action="RECEIVABLE_UPDATED",
                entity="receivable",
                entity_id=existing.id,
                details={
                    "source_module": payload.source_module,
                    "external_ref": payload.external_ref,
                    "original_amount": str(new_amount),
                },
            )
            await db.flush()
            data = ReceivableService._to_dict(existing)
            data["updated"] = True
            return data

        return await ReceivableService._create_new(
            db,
            payload,
            actor=actor,
            event=event,
            source_module=payload.source_module,
            external_ref=payload.external_ref,
        )

    # ------------------------------------------------------------------ list
    @staticmethod
    def _filters(
        *,
        receivable_type=None,
        status=None,
        debtor_external_id=None,
        source_module=None,
        overdue=None,
        date_from=None,
        date_to=None,
        search=None,
    ) -> list:
        filters = []
        if receivable_type is not None:
            if receivable_type not in RECEIVABLE_TYPES:
                raise FinanceValidation("Type de créance invalide.")
            filters.append(FinanceReceivable.receivable_type == receivable_type)
        if status is not None:
            filters.append(FinanceReceivable.status == status)
        if debtor_external_id is not None:
            filters.append(FinanceReceivable.debtor_external_id == debtor_external_id)
        if source_module is not None:
            filters.append(FinanceReceivable.source_module == source_module)
        if overdue is True:
            filters.extend(
                [
                    FinanceReceivable.due_date.is_not(None),
                    FinanceReceivable.due_date < date.today(),
                    FinanceReceivable.status.in_(OUTSTANDING_STATUSES),
                ]
            )
        elif overdue is False:
            filters.append(
                or_(
                    FinanceReceivable.due_date.is_(None),
                    FinanceReceivable.due_date >= date.today(),
                    FinanceReceivable.status.notin_(OUTSTANDING_STATUSES),
                )
            )
        if date_from is not None:
            filters.append(FinanceReceivable.issue_date >= date_from)
        if date_to is not None:
            filters.append(FinanceReceivable.issue_date <= date_to)
        if search:
            pattern = f"%{search.strip()}%"
            filters.append(
                or_(
                    FinanceReceivable.debtor_name.ilike(pattern),
                    FinanceReceivable.reference.ilike(pattern),
                    FinanceReceivable.external_ref.ilike(pattern),
                )
            )
        return filters

    @staticmethod
    async def list(
        db: AsyncSession,
        *,
        receivable_type=None,
        status=None,
        debtor_external_id=None,
        source_module=None,
        overdue=None,
        date_from=None,
        date_to=None,
        search=None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict:
        filters = ReceivableService._filters(
            receivable_type=receivable_type,
            status=status,
            debtor_external_id=debtor_external_id,
            source_module=source_module,
            overdue=overdue,
            date_from=date_from,
            date_to=date_to,
            search=search,
        )
        total = int(
            (await db.scalar(select(func.count(FinanceReceivable.id)).where(*filters)))
            or 0
        )
        rows = list(
            (
                await db.execute(
                    select(FinanceReceivable)
                    .where(*filters)
                    .order_by(
                        FinanceReceivable.due_date.asc().nulls_last(),
                        FinanceReceivable.id.desc(),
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
            FinanceReceivable.status.in_(OUTSTANDING_STATUSES),
        ]
        outstanding = await db.scalar(
            select(func.coalesce(func.sum(FinanceReceivable.outstanding_amount), 0)).where(
                *summary_filters
            )
        )
        overdue_amount = await db.scalar(
            select(func.coalesce(func.sum(FinanceReceivable.outstanding_amount), 0)).where(
                *summary_filters,
                FinanceReceivable.due_date.is_not(None),
                FinanceReceivable.due_date < date.today(),
            )
        )
        count = await db.scalar(
            select(func.count(FinanceReceivable.id)).where(*summary_filters)
        )
        by_type_rows = (
            await db.execute(
                select(
                    FinanceReceivable.receivable_type,
                    func.coalesce(func.sum(FinanceReceivable.outstanding_amount), 0),
                )
                .where(*summary_filters)
                .group_by(FinanceReceivable.receivable_type)
            )
        ).all()
        by_type = {receivable_type: 0.0 for receivable_type in RECEIVABLE_TYPES}
        for key, value in by_type_rows:
            by_type[key] = float(value)

        return {
            "receivables": [ReceivableService._to_dict(row) for row in rows],
            "total": total,
            "summary": {
                "outstanding": float(outstanding or 0),
                "overdue": float(overdue_amount or 0),
                "count": int(count or 0),
                "by_type": by_type,
            },
        }

    # ---------------------------------------------------------------- update
    @staticmethod
    async def update(db: AsyncSession, receivable_id: int, payload, actor=None) -> dict:
        receivable = await ReceivableService._get_locked(db, receivable_id)
        if receivable.status == RECEIVABLE_STATUS_CANCELLED:
            raise FinanceConflict(
                "Une créance annulée ne peut plus être modifiée.",
                code="receivable_cancelled",
            )
        if payload.debtor_name is not None:
            receivable.debtor_name = payload.debtor_name.strip()
        if payload.debtor_phone is not None:
            receivable.debtor_phone = payload.debtor_phone
        if payload.reference is not None:
            receivable.reference = payload.reference
        if payload.description is not None:
            receivable.description = payload.description
        if payload.due_date is not None:
            if payload.due_date < receivable.issue_date:
                raise FinanceValidation(
                    "La date d'échéance ne peut pas précéder la date d'émission."
                )
            receivable.due_date = payload.due_date
        if payload.account_code is not None:
            receivable.account_code = payload.account_code or None
        if payload.notes is not None:
            receivable.notes = payload.notes
        receivable.updated_at = datetime.now(timezone.utc)
        await log_activity(
            db,
            actor=actor,
            action="RECEIVABLE_UPDATED",
            entity="receivable",
            entity_id=receivable.id,
            details={"fields": list(payload.model_dump(exclude_none=True).keys())},
        )
        await db.flush()
        return ReceivableService._to_dict(receivable)

    # ------------------------------------------------------------- collection
    @staticmethod
    async def collect(
        db: AsyncSession, receivable_id: int, payload, actor=None
    ) -> dict:
        event, duplicate = await IdempotencyService.begin(
            db,
            key=payload.idempotency_key,
            event_type="RECEIVABLE_COLLECTION",
            payload={"receivable_id": receivable_id, **payload.model_dump(mode="json")},
        )
        if duplicate:
            collection = None
            if event is not None and event.resource_id is not None:
                collection = await db.get(FinanceReceivableCollection, event.resource_id)
            if collection is None:
                raise FinanceConflict(
                    "L'encaissement d'origine est introuvable pour cette clé d'idempotence.",
                    code="idempotency_resource_missing",
                )
            return ReceivableService._collection_to_dict(collection, duplicate=True)

        receivable = await ReceivableService._get_locked(db, receivable_id)
        if receivable.status == RECEIVABLE_STATUS_CANCELLED:
            raise FinanceConflict(
                "Cette créance est annulée.", code="receivable_cancelled"
            )
        if receivable.status == RECEIVABLE_STATUS_PAID:
            raise FinanceConflict(
                "Cette créance est déjà entièrement encaissée.", code="receivable_paid"
            )

        amount = money(payload.amount)
        write_off = money(payload.write_off_amount or 0)
        if amount <= 0:
            raise FinanceValidation("Le montant encaissé doit être strictement positif.")
        if write_off < 0:
            raise FinanceValidation("La retenue ne peut pas être négative.")
        if amount + write_off > receivable.outstanding_amount:
            raise FinanceConflict(
                "Le montant dépasse le reste à encaisser.", code="overpayment"
            )
        if payload.wallet_id is None:
            raise FinanceValidation("Choisissez le portefeuille qui reçoit l'argent.")
        wallet = await db.get(FinanceWallet, payload.wallet_id)
        if wallet is None:
            raise FinanceNotFound("Portefeuille introuvable.")

        lines = [
            LedgerLine(
                account_kind=ACCOUNT_WALLET,
                direction=DIRECTION_IN,
                amount=amount,
                wallet_id=wallet.id,
                label=f"Encaissement créance #{receivable.id}",
                reference_type="receivable",
                reference_id=receivable.id,
            ),
            LedgerLine(
                account_kind=ACCOUNT_RECEIVABLE,
                direction=DIRECTION_OUT,
                amount=amount + write_off,
                account_code=receivable.account_code,
                label=f"Créance #{receivable.id} réglée",
                reference_type="receivable",
                reference_id=receivable.id,
            ),
        ]
        if write_off > 0:
            lines.append(
                LedgerLine(
                    account_kind=ACCOUNT_EXPENSE,
                    direction=DIRECTION_IN,
                    amount=write_off,
                    account_code=DEFAULT_WRITE_OFF_ACCOUNT,
                    label="Retenue / réfaction",
                    reference_type="receivable",
                    reference_id=receivable.id,
                )
            )

        transaction = await LedgerService.post(
            db,
            transaction_type=TRANSACTION_RECEIVABLE_COLLECTION,
            occurred_on=payload.collection_date,
            lines=lines,
            description=payload.notes or f"Encaissement créance #{receivable.id}",
            idempotency_key=payload.idempotency_key,
            details={
                "receivable_id": receivable.id,
                "wallet_id": wallet.id,
                "amount": str(amount),
                "write_off_amount": str(write_off),
            },
            actor=actor,
            currency=wallet.currency,
        )

        receivable.collected_amount = money(receivable.collected_amount + amount)
        receivable.written_off_amount = money(receivable.written_off_amount + write_off)
        ReceivableService._recompute(receivable)
        receivable.updated_at = datetime.now(timezone.utc)

        collection = FinanceReceivableCollection(
            receivable_id=receivable.id,
            wallet_id=wallet.id,
            amount=amount,
            write_off_amount=write_off,
            collection_date=payload.collection_date,
            method=payload.method,
            reference=payload.reference,
            notes=payload.notes,
            transaction_id=transaction.id,
            idempotency_key=payload.idempotency_key,
            created_by_id=getattr(actor, "id", None),
            created_by_name=getattr(actor, "username", None),
        )
        db.add(collection)
        await db.flush()

        await IdempotencyService.complete(
            db, event, resource_type="collection", resource_id=collection.id
        )
        await log_activity(
            db,
            actor=actor,
            action="RECEIVABLE_COLLECTED",
            entity="receivable",
            entity_id=receivable.id,
            details={
                "amount": str(amount),
                "write_off_amount": str(write_off),
                "wallet_id": wallet.id,
            },
            transaction_id=transaction.id,
        )
        await db.flush()
        return ReceivableService._collection_to_dict(collection)

    # -------------------------------------------------------------- write-off
    @staticmethod
    async def write_off(
        db: AsyncSession, receivable_id: int, payload, actor=None
    ) -> dict:
        event, duplicate = await IdempotencyService.begin(
            db,
            key=payload.idempotency_key,
            event_type="RECEIVABLE_WRITE_OFF",
            payload={"receivable_id": receivable_id, **payload.model_dump(mode="json")},
        )
        if duplicate:
            collection = None
            if event is not None and event.resource_id is not None:
                collection = await db.get(FinanceReceivableCollection, event.resource_id)
            if collection is None:
                raise FinanceConflict(
                    "L'abandon d'origine est introuvable pour cette clé d'idempotence.",
                    code="idempotency_resource_missing",
                )
            return ReceivableService._collection_to_dict(collection, duplicate=True)

        receivable = await ReceivableService._get_locked(db, receivable_id)
        if receivable.status == RECEIVABLE_STATUS_CANCELLED:
            raise FinanceConflict(
                "Cette créance est annulée.", code="receivable_cancelled"
            )
        amount = money(payload.amount)
        if amount <= 0:
            raise FinanceValidation("Le montant abandonné doit être strictement positif.")
        if amount > receivable.outstanding_amount:
            raise FinanceConflict(
                "Le montant dépasse le reste à encaisser.", code="overpayment"
            )

        lines = [
            LedgerLine(
                account_kind=ACCOUNT_RECEIVABLE,
                direction=DIRECTION_OUT,
                amount=amount,
                account_code=receivable.account_code,
                label=f"Abandon créance #{receivable.id}",
                reference_type="receivable",
                reference_id=receivable.id,
            ),
            LedgerLine(
                account_kind=ACCOUNT_EXPENSE,
                direction=DIRECTION_IN,
                amount=amount,
                account_code=DEFAULT_WRITE_OFF_ACCOUNT,
                label="Perte sur créance",
                reference_type="receivable",
                reference_id=receivable.id,
            ),
        ]
        transaction = await LedgerService.post(
            db,
            transaction_type=TRANSACTION_RECEIVABLE_WRITE_OFF,
            occurred_on=payload.write_off_date,
            lines=lines,
            description=payload.reason,
            idempotency_key=payload.idempotency_key,
            details={
                "receivable_id": receivable.id,
                "write_off_amount": str(amount),
                "reason": payload.reason,
            },
            actor=actor,
        )

        receivable.written_off_amount = money(receivable.written_off_amount + amount)
        ReceivableService._recompute(receivable)
        receivable.updated_at = datetime.now(timezone.utc)

        collection = FinanceReceivableCollection(
            receivable_id=receivable.id,
            wallet_id=None,
            amount=Decimal("0.00"),
            write_off_amount=amount,
            collection_date=payload.write_off_date,
            method="WRITE_OFF",
            reference="Abandon de créance",
            notes=payload.reason,
            transaction_id=transaction.id,
            idempotency_key=payload.idempotency_key,
            created_by_id=getattr(actor, "id", None),
            created_by_name=getattr(actor, "username", None),
        )
        db.add(collection)
        await db.flush()

        await IdempotencyService.complete(
            db, event, resource_type="collection", resource_id=collection.id
        )
        await log_activity(
            db,
            actor=actor,
            action="RECEIVABLE_WRITTEN_OFF",
            entity="receivable",
            entity_id=receivable.id,
            details={"amount": str(amount), "reason": payload.reason},
            transaction_id=transaction.id,
        )
        await db.flush()
        return ReceivableService._collection_to_dict(collection)

    # ----------------------------------------------------------------- cancel
    @staticmethod
    async def cancel(
        db: AsyncSession, receivable_id: int, *, reason: str, actor=None
    ) -> dict:
        receivable = await ReceivableService._get_locked(db, receivable_id)
        if receivable.status == RECEIVABLE_STATUS_CANCELLED:
            raise FinanceConflict(
                "Cette créance est déjà annulée.", code="already_cancelled"
            )
        if receivable.collected_amount > 0 or receivable.written_off_amount > 0:
            raise FinanceConflict(
                "Impossible d'annuler une créance déjà partiellement encaissée.",
                code="receivable_has_collections",
            )
        receivable.status = RECEIVABLE_STATUS_CANCELLED
        receivable.notes = (
            f"{receivable.notes}\nAnnulation : {reason}".strip()
            if receivable.notes
            else f"Annulation : {reason}"
        )
        receivable.updated_at = datetime.now(timezone.utc)
        await log_activity(
            db,
            actor=actor,
            action="RECEIVABLE_CANCELLED",
            entity="receivable",
            entity_id=receivable.id,
            details={"reason": reason},
        )
        await db.flush()
        return ReceivableService._to_dict(receivable)

    # ------------------------------------------------------------ collections
    @staticmethod
    async def collections(
        db: AsyncSession,
        receivable_id: int,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> dict:
        await ReceivableService.get(db, receivable_id)
        total = int(
            (
                await db.scalar(
                    select(func.count(FinanceReceivableCollection.id)).where(
                        FinanceReceivableCollection.receivable_id == receivable_id
                    )
                )
            )
            or 0
        )
        rows = list(
            (
                await db.execute(
                    select(FinanceReceivableCollection)
                    .where(FinanceReceivableCollection.receivable_id == receivable_id)
                    .order_by(
                        FinanceReceivableCollection.collection_date.desc(),
                        FinanceReceivableCollection.id.desc(),
                    )
                    .limit(limit)
                    .offset(offset)
                )
            )
            .scalars()
            .all()
        )
        return {
            "collections": [
                ReceivableService._collection_to_dict(row) for row in rows
            ],
            "total": total,
        }
