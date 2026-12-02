"""Facturation assureur : factures, lignes, paiements et allocations."""
from datetime import datetime, date
from decimal import Decimal
from typing import TYPE_CHECKING, Optional

from sqlalchemy import (
    Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text, func,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base

if TYPE_CHECKING:
    from .insurance import InsuranceStructure
    from .sale import Sale
    from .user import User


class InsuranceInvoice(Base):
    __tablename__ = "insurance_invoices"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    invoice_number: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    insurance_structure_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("insurance_structures.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(
        String(30), default="Brouillon", nullable=False, index=True,
        comment="Brouillon, Emise, Envoyee, Partiellement payee, Payee, Annulee, En litige",
    )
    issue_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    due_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    total_amount: Mapped[float] = mapped_column(Numeric(12, 2), default=0, server_default="0", nullable=False)
    paid_amount: Mapped[float] = mapped_column(Numeric(12, 2), default=0, server_default="0", nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_by: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    structure: Mapped["InsuranceStructure"] = relationship("InsuranceStructure")
    author: Mapped[Optional["User"]] = relationship("User", foreign_keys=[created_by])
    lines: Mapped[list["InsuranceInvoiceLine"]] = relationship(
        "InsuranceInvoiceLine", back_populates="invoice", cascade="all, delete-orphan"
    )
    allocations: Mapped[list["InsurancePaymentAllocation"]] = relationship(
        "InsurancePaymentAllocation", back_populates="invoice", cascade="all, delete-orphan"
    )

    @property
    def remaining(self) -> float:
        return max(float(self.total_amount or 0) - float(self.paid_amount or 0), 0.0)

    @property
    def payments(self) -> list["InsurancePaymentAllocation"]:
        """Paiements alloués à cette facture (alias lisible côté API)."""
        return list(self.allocations or [])


class InsuranceInvoiceLine(Base):
    __tablename__ = "insurance_invoice_lines"
    __table_args__ = (
        UniqueConstraint("invoice_id", "sale_id", name="uq_invoice_sale"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    invoice_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("insurance_invoices.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    sale_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("sales.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    sale_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    assured_name: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    patient_name: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    employer_name: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    policy_number: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    member_number: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    prescriber_name: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    total_amount: Mapped[float] = mapped_column(Numeric(12, 2), default=0, server_default="0", nullable=False)
    insurance_amount: Mapped[float] = mapped_column(Numeric(12, 2), default=0, server_default="0", nullable=False)
    patient_amount: Mapped[float] = mapped_column(Numeric(12, 2), default=0, server_default="0", nullable=False)

    invoice: Mapped["InsuranceInvoice"] = relationship("InsuranceInvoice", back_populates="lines")
    sale: Mapped["Sale"] = relationship("Sale")

    @property
    def sale_number(self) -> Optional[str]:
        """Numéro du ticket de caisse rattaché à la ligne de facture."""
        return getattr(self.sale, "sale_number", None) if self.sale else None


class InsurancePayment(Base):
    __tablename__ = "insurance_payments"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    insurance_structure_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("insurance_structures.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    payment_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    amount: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    method: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    reference: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    attachment_path: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    created_by: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    structure: Mapped["InsuranceStructure"] = relationship("InsuranceStructure")
    author: Mapped[Optional["User"]] = relationship("User", foreign_keys=[created_by])
    allocations: Mapped[list["InsurancePaymentAllocation"]] = relationship(
        "InsurancePaymentAllocation", back_populates="payment", cascade="all, delete-orphan"
    )


class InsurancePaymentAllocation(Base):
    __tablename__ = "insurance_payment_allocations"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    payment_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("insurance_payments.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    invoice_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("insurance_invoices.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    amount: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    payment: Mapped["InsurancePayment"] = relationship("InsurancePayment", back_populates="allocations")
    invoice: Mapped["InsuranceInvoice"] = relationship("InsuranceInvoice", back_populates="allocations")

    @property
    def payment_date(self) -> Optional[datetime]:
        return self.payment.payment_date if self.payment else None

    @property
    def method(self) -> Optional[str]:
        return self.payment.method if self.payment else None

    @property
    def reference(self) -> Optional[str]:
        return self.payment.reference if self.payment else None
