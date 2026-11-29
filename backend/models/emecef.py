"""Certifications e-MECeF rattachées aux ventes.

Une vente ne peut être certifiée qu'une fois : ``sale_id`` est unique et le
``uid`` renvoyé par la DGI est également unique. Les réponses sont conservées
telles quelles pour audit et réimpression du ticket normalisé.
"""

from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class EmecefInvoice(Base):
    __tablename__ = "emecef_invoices"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    sale_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("sales.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    uid: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, unique=True, index=True)
    reference: Mapped[Optional[str]] = mapped_column(String(120), nullable=True, index=True)
    status: Mapped[str] = mapped_column(
        String(20), default="pending", server_default="pending", nullable=False
    )
    code_mecef_dgi: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    nim: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    counters: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    qr_code: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    date_time: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    totals: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    request_payload: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    response_payload: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    error_code: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    error_desc: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    confirmed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    @staticmethod
    def dumps(value: Any) -> Optional[str]:
        if value is None:
            return None
        import json

        return json.dumps(value, ensure_ascii=False, default=str)

    @staticmethod
    def loads(value: Optional[str], fallback=None):
        if not value:
            return fallback
        import json

        try:
            return json.loads(value)
        except (TypeError, ValueError):
            return fallback

    def totals_dict(self) -> Dict[str, Any]:
        return self.loads(self.totals, {}) or {}

    def response_dict(self) -> Dict[str, Any]:
        return self.loads(self.response_payload, {}) or {}
