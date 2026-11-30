"""Gestion de l'idempotence des opérations financières.

Le principe est volontairement simple et transactionnel :

1. avant toute écriture métier, on insère un événement ``PROCESSING`` portant
   une empreinte SHA-256 du payload ;
2. si la clé existe déjà avec la même empreinte, l'opération est un rejeu :
   le service renvoie la ressource d'origine avec ``duplicate=True`` ;
3. si la clé existe avec une empreinte différente, on refuse en ``409``.

La contrainte ``UNIQUE`` sur ``fin_integration_events.idempotency_key`` protège
aussi contre deux requêtes concurrentes.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import FinanceIntegrationEvent
from .errors import FinanceConflict, FinanceValidation


def payload_fingerprint(payload: Any) -> str:
    """Empreinte stable du payload (ordre des clés neutralisé)."""
    try:
        serialized = json.dumps(payload, sort_keys=True, default=str, separators=(",", ":"))
    except (TypeError, ValueError) as exc:  # pragma: no cover - payload non sérialisable
        raise FinanceValidation(f"Payload non sérialisable : {exc}") from exc
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


class IdempotencyService:
    @staticmethod
    async def begin(
        db: AsyncSession,
        *,
        key: Optional[str],
        event_type: str,
        payload: Any,
        direction: str = "INTERNAL",
    ) -> tuple[Optional[FinanceIntegrationEvent], bool]:
        """Réserve la clé. Retourne ``(événement, duplicate)``."""
        if not key:
            return None, False

        key = key.strip()
        if not key:
            return None, False
        if len(key) > 160:
            raise FinanceValidation("La clé d'idempotence dépasse 160 caractères.")

        fingerprint = payload_fingerprint(payload)
        existing = await db.scalar(
            select(FinanceIntegrationEvent).where(
                FinanceIntegrationEvent.idempotency_key == key
            )
        )
        if existing is not None:
            if existing.payload_hash != fingerprint:
                raise FinanceConflict(
                    "Clé d'idempotence déjà utilisée avec un contenu différent.",
                    code="idempotency_payload_mismatch",
                )
            return existing, True

        event = FinanceIntegrationEvent(
            direction=direction,
            event_type=event_type,
            idempotency_key=key,
            payload_hash=fingerprint,
            payload=payload,
            status="PROCESSING",
        )
        db.add(event)
        try:
            await db.flush()
        except IntegrityError:
            # Course entre deux requêtes : la contrainte UNIQUE a tranché.
            await db.rollback()
            existing = await db.scalar(
                select(FinanceIntegrationEvent).where(
                    FinanceIntegrationEvent.idempotency_key == key
                )
            )
            if existing is None:  # pragma: no cover - cas ultra rare
                raise FinanceConflict(
                    "Conflit d'idempotence, veuillez réessayer.",
                    code="idempotency_race",
                )
            if existing.payload_hash != fingerprint:
                raise FinanceConflict(
                    "Clé d'idempotence déjà utilisée avec un contenu différent.",
                    code="idempotency_payload_mismatch",
                )
            return existing, True

        return event, False

    @staticmethod
    async def complete(
        db: AsyncSession,
        event: Optional[FinanceIntegrationEvent],
        *,
        resource_type: str,
        resource_id: int,
    ) -> None:
        if event is None:
            return
        event.status = "PROCESSED"
        event.resource_type = resource_type
        event.resource_id = resource_id
        event.processed_at = datetime.now(timezone.utc)
        await db.flush()

    @staticmethod
    async def fail(
        db: AsyncSession,
        event: Optional[FinanceIntegrationEvent],
        error: str,
    ) -> None:
        if event is None:
            return
        event.status = "FAILED"
        event.error = error[:2000]
        await db.flush()
