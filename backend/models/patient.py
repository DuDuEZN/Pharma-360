"""Patient : personne pour qui une ordonnance est établie.

Entité distincte du Client. Lien optionnel vers un client (un patient peut
être un client, mais un client n'est pas automatiquement un patient). Pour
les ayants droit, le patient est lié à un client assuré via
``insured_client_id`` et ``relation_type``.
"""
from datetime import date, datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import Date, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base

if TYPE_CHECKING:
    from .customer import Customer
    from .insurance import InsuranceStructure


class Patient(Base):
    __tablename__ = "patients"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    # Lien optionnel vers un client (identité réutilisée, pas dupliquée).
    client_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("customers.id", ondelete="SET NULL"),
        nullable=True, index=True,
    )
    # Pour les ayants droit : client assuré auquel le patient est rattaché.
    insured_client_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("customers.id", ondelete="SET NULL"),
        nullable=True, index=True,
    )
    relation_type: Mapped[Optional[str]] = mapped_column(
        String(30), nullable=True,
        comment="conjoint, enfant, parent, autre (pour les ayants droit)",
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    phone: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    address: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    birth_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(),
        onupdate=func.now(), nullable=False,
    )

    client: Mapped[Optional["Customer"]] = relationship(
        "Customer", foreign_keys=[client_id]
    )
    insured_client: Mapped[Optional["Customer"]] = relationship(
        "Customer", foreign_keys=[insured_client_id]
    )

    def __repr__(self) -> str:
        return f"<Patient(id={self.id}, name='{self.name}')>"


class Employer(Base):
    """Employeur d'un assuré (regroupement de plusieurs assurés)."""
    __tablename__ = "employers"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(150), unique=True, nullable=False, index=True)
    address: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    phone: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    email: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(),
        onupdate=func.now(), nullable=False,
    )

    def __repr__(self) -> str:
        return f"<Employer(id={self.id}, name='{self.name}')>"
