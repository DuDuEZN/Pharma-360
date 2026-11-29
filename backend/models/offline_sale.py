"""Encaissements de vente validés localement hors ligne.

Une référence locale idempotente garantit qu'une vente déjà encaissée n'est
jamais payée deux fois lors de la resynchronisation.
"""

import json
from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class OfflineSalePayment(Base):
    __tablename__ = "offline_sale_payments"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    local_reference: Mapped[str] = mapped_column(String(120), nullable=False, unique=True, index=True)
    sale_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("sales.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    payment_method: Mapped[str] = mapped_column(String(50), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), default="reconciled", server_default="reconciled", nullable=False
    )
    local_payload: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    response_payload: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    reconciled_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    @staticmethod
    def dumps(value: Any) -> Optional[str]:
        if value is None:
            return None
        return json.dumps(value, ensure_ascii=False, default=str)

    @staticmethod
    def loads(value: Optional[str], fallback=None):
        if not value:
            return fallback
        try:
            return json.loads(value)
        except (TypeError, ValueError):
            return fallback

    def response_dict(self) -> Dict[str, Any]:
        return self.loads(self.response_payload, {}) or {}
