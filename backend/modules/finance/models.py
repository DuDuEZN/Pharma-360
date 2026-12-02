"""Modèles SQLAlchemy du module finance.

Isolation volontaire : toutes les tables sont préfixées ``fin_`` et aucune clé
étrangère ne pointe vers les tables du monolithe. Les identifiants externes
(session de caisse, facture, assureur...) sont stockés comme de simples
valeurs, sans contrainte croisée : le module reste détachable.
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Optional

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ...models.base import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class FinanceWallet(Base):
    """Portefeuille de trésorerie (caisse, coffre, banque, Mobile Money)."""

    __tablename__ = "fin_wallets"
    __table_args__ = (
        CheckConstraint(
            "wallet_type IN ('CASH', 'SAFE', 'BANK', 'MOBILE_MONEY', 'OTHER')",
            name="ck_fin_wallets_type",
        ),
        CheckConstraint("opening_balance >= 0", name="ck_fin_wallets_opening_positive"),
        CheckConstraint(
            "allow_negative = TRUE OR current_balance >= 0",
            name="ck_fin_wallets_no_negative",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    wallet_type: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="XOF")
    opening_balance: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0.00")
    )
    current_balance: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0.00")
    )
    allow_negative: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    account_code: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        onupdate=_utcnow,
        server_default=func.now(),
    )


class FinanceTransaction(Base):
    """En-tête d'une opération financière (journal interne en partie double)."""

    __tablename__ = "fin_transactions"
    __table_args__ = (
        CheckConstraint(
            "status IN ('POSTED', 'REVERSED')", name="ck_fin_transactions_status"
        ),
        CheckConstraint("total_amount >= 0", name="ck_fin_transactions_total_positive"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    transaction_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="POSTED", index=True)
    occurred_on: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    total_amount: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0.00")
    )
    idempotency_key: Mapped[Optional[str]] = mapped_column(
        String(160), unique=True, nullable=True
    )
    reversal_of_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("fin_transactions.id", ondelete="SET NULL"), nullable=True
    )
    # ``metadata`` est réservé par SQLAlchemy Declarative : colonne SQL
    # ``metadata`` exposée sous l'attribut Python ``details``.
    details: Mapped[Optional[dict]] = mapped_column("metadata", JSON, nullable=True)
    created_by_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_by_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, server_default=func.now()
    )

    lines: Mapped[list["FinanceTransactionLine"]] = relationship(
        back_populates="transaction",
        cascade="all, delete-orphan",
        order_by="FinanceTransactionLine.id",
    )


class FinanceTransactionLine(Base):
    """Ligne équilibrée du journal interne.

    Une ligne portefeuille porte ``wallet_id`` et met à jour le solde. Une ligne
    technique (frais, ajustement, écart de caisse) ne porte aucun portefeuille :
    elle sert uniquement à équilibrer l'écriture et à préparer l'export
    comptable via ``account_code``.
    """

    __tablename__ = "fin_transaction_lines"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_fin_lines_amount_positive"),
        CheckConstraint(
            "direction IN ('IN', 'OUT')", name="ck_fin_lines_direction"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    transaction_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("fin_transactions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    account_kind: Mapped[str] = mapped_column(String(30), nullable=False)
    direction: Mapped[str] = mapped_column(String(3), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    wallet_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("fin_wallets.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    account_code: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    label: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    reference_type: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    reference_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, server_default=func.now()
    )

    transaction: Mapped[FinanceTransaction] = relationship(back_populates="lines")


class FinanceTransfer(Base):
    """Transfert interne entre deux portefeuilles, avec frais optionnels."""

    __tablename__ = "fin_transfers"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_fin_transfers_amount_positive"),
        CheckConstraint("fee_amount >= 0", name="ck_fin_transfers_fee_positive"),
        CheckConstraint(
            "from_wallet_id <> to_wallet_id", name="ck_fin_transfers_distinct_wallets"
        ),
        CheckConstraint(
            "status IN ('POSTED', 'CANCELLED')", name="ck_fin_transfers_status"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    from_wallet_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("fin_wallets.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    to_wallet_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("fin_wallets.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    fee_amount: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0.00")
    )
    fee_account_code: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    transfer_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    reference: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="POSTED", index=True)
    transaction_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("fin_transactions.id", ondelete="RESTRICT"),
        nullable=False,
        unique=True,
    )
    cancelled_transaction_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("fin_transactions.id", ondelete="SET NULL"), nullable=True
    )
    created_by_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_by_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, server_default=func.now()
    )


class FinanceCategory(Base):
    """Catégorie personnalisable de dépense (ou de recette)."""

    __tablename__ = "fin_categories"
    __table_args__ = (
        CheckConstraint(
            "category_type IN ('EXPENSE', 'INCOME')", name="ck_fin_categories_type"
        ),
        UniqueConstraint(
            "category_type", "name", name="uq_fin_categories_name_type"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    category_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default="EXPENSE", index=True
    )
    account_code: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, index=True
    )
    is_system: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        onupdate=_utcnow,
        server_default=func.now(),
    )


class FinanceExpense(Base):
    """Dépense courante payée depuis un portefeuille."""

    __tablename__ = "fin_expenses"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_fin_expenses_amount_positive"),
        CheckConstraint(
            "status IN ('POSTED', 'REVERSED')", name="ck_fin_expenses_status"
        ),
        CheckConstraint(
            "payment_method IN ('CASH', 'BANK', 'MOBILE_MONEY', 'CARD', 'OTHER')",
            name="ck_fin_expenses_method",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    category_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("fin_categories.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    wallet_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("fin_wallets.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    expense_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    beneficiary: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    payment_method: Mapped[str] = mapped_column(
        String(20), nullable=False, default="CASH"
    )
    reference: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    justification: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    attachment_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    account_code: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="POSTED", index=True
    )
    transaction_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("fin_transactions.id", ondelete="RESTRICT"),
        nullable=False,
        unique=True,
    )
    reversal_transaction_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("fin_transactions.id", ondelete="SET NULL"), nullable=True
    )
    idempotency_key: Mapped[Optional[str]] = mapped_column(
        String(160), unique=True, nullable=True
    )
    created_by_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_by_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        onupdate=_utcnow,
        server_default=func.now(),
    )


class FinanceSupplierInvoice(Base):
    """Facture fournisseur à payer (saisie manuelle ou intégration)."""

    __tablename__ = "fin_supplier_invoices"
    __table_args__ = (
        CheckConstraint(
            "status IN ('OPEN', 'PARTIAL', 'PAID', 'CANCELLED')",
            name="ck_fin_supplier_invoices_status",
        ),
        CheckConstraint(
            "original_amount > 0", name="ck_fin_supplier_invoices_original_positive"
        ),
        CheckConstraint(
            "paid_amount >= 0", name="ck_fin_supplier_invoices_paid_positive"
        ),
        CheckConstraint(
            "paid_amount <= original_amount",
            name="ck_fin_supplier_invoices_within_original",
        ),
        CheckConstraint(
            "outstanding_amount = original_amount - paid_amount",
            name="ck_fin_supplier_invoices_outstanding_formula",
        ),
        UniqueConstraint(
            "source_module", "external_ref", name="uq_fin_supplier_invoices_external_ref"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    supplier_external_id: Mapped[Optional[int]] = mapped_column(
        Integer, nullable=True, index=True
    )
    supplier_name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    supplier_phone: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    reference: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    source_module: Mapped[Optional[str]] = mapped_column(
        String(40), nullable=True, index=True
    )
    external_ref: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    original_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    paid_amount: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0.00")
    )
    outstanding_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    issue_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    due_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True, index=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="OPEN", index=True
    )
    account_code: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    attachment_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    recognition_transaction_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("fin_transactions.id", ondelete="RESTRICT"),
        nullable=False,
        unique=True,
    )
    cancelled_transaction_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("fin_transactions.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        onupdate=_utcnow,
        server_default=func.now(),
    )


class FinanceSupplierPayment(Base):
    """Paiement (partiel ou total) d'une facture fournisseur."""

    __tablename__ = "fin_supplier_payments"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_fin_supplier_payments_amount_positive"),
        CheckConstraint(
            "method IN ('CASH', 'BANK', 'MOBILE_MONEY', 'CARD', 'OTHER')",
            name="ck_fin_supplier_payments_method",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    invoice_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("fin_supplier_invoices.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    wallet_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("fin_wallets.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    payment_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    method: Mapped[str] = mapped_column(String(20), nullable=False, default="CASH")
    reference: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    transaction_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("fin_transactions.id", ondelete="RESTRICT"),
        nullable=False,
        unique=True,
    )
    idempotency_key: Mapped[Optional[str]] = mapped_column(
        String(160), unique=True, nullable=True
    )
    created_by_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_by_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, server_default=func.now()
    )


class FinanceIntegrationEvent(Base):
    """Journal d'idempotence des opérations API.

    La clé ``idempotency_key`` est unique. Un rejeu avec le même contenu est
    accepté (``duplicate``), un rejeu avec un contenu différent est refusé.
    """

    __tablename__ = "fin_integration_events"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    direction: Mapped[str] = mapped_column(String(20), nullable=False, default="INTERNAL")
    event_type: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    idempotency_key: Mapped[str] = mapped_column(String(160), unique=True, nullable=False)
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    payload: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="PROCESSING", index=True)
    resource_type: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    resource_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, server_default=func.now()
    )
    processed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class FinanceSetting(Base):
    """Configuration clé/valeur du module (mapping canal → portefeuille...)."""

    __tablename__ = "fin_settings"

    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        onupdate=_utcnow,
        server_default=func.now(),
    )


class FinanceReceivable(Base):
    """Créance à encaisser (client, assureur ou autre débiteur)."""

    __tablename__ = "fin_receivables"
    __table_args__ = (
        CheckConstraint(
            "receivable_type IN ('CLIENT', 'INSURER', 'OTHER')",
            name="ck_fin_receivables_type",
        ),
        CheckConstraint(
            "status IN ('OPEN', 'PARTIAL', 'PAID', 'CANCELLED')",
            name="ck_fin_receivables_status",
        ),
        CheckConstraint("original_amount > 0", name="ck_fin_receivables_original_positive"),
        CheckConstraint("collected_amount >= 0", name="ck_fin_receivables_collected_positive"),
        CheckConstraint(
            "written_off_amount >= 0", name="ck_fin_receivables_written_off_positive"
        ),
        CheckConstraint(
            "collected_amount + written_off_amount <= original_amount",
            name="ck_fin_receivables_within_original",
        ),
        CheckConstraint(
            "outstanding_amount = original_amount - collected_amount - written_off_amount",
            name="ck_fin_receivables_outstanding_formula",
        ),
        UniqueConstraint(
            "source_module", "external_ref", name="uq_fin_receivables_external_ref"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    receivable_type: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    debtor_kind: Mapped[str] = mapped_column(String(20), nullable=False)
    debtor_external_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    debtor_name: Mapped[str] = mapped_column(String(200), nullable=False)
    debtor_phone: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    reference: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    source_module: Mapped[Optional[str]] = mapped_column(String(40), nullable=True, index=True)
    external_ref: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    original_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    collected_amount: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0.00")
    )
    written_off_amount: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0.00")
    )
    outstanding_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    issue_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    due_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="OPEN", index=True)
    account_code: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        onupdate=_utcnow,
        server_default=func.now(),
    )


class FinanceReceivableCollection(Base):
    """Encaissement (partiel ou total) ou abandon d'une créance."""

    __tablename__ = "fin_receivable_collections"
    __table_args__ = (
        CheckConstraint("amount >= 0", name="ck_fin_collections_amount_positive"),
        CheckConstraint(
            "write_off_amount >= 0", name="ck_fin_collections_write_off_positive"
        ),
        CheckConstraint(
            "amount + write_off_amount > 0", name="ck_fin_collections_not_empty"
        ),
        CheckConstraint(
            "method IN ('CASH', 'BANK', 'MOBILE_MONEY', 'CARD', 'OTHER', 'WRITE_OFF')",
            name="ck_fin_collections_method",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    receivable_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("fin_receivables.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    wallet_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("fin_wallets.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    amount: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0.00")
    )
    write_off_amount: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0.00")
    )
    collection_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    method: Mapped[str] = mapped_column(String(20), nullable=False, default="CASH")
    reference: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    transaction_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("fin_transactions.id", ondelete="RESTRICT"),
        nullable=False,
        unique=True,
    )
    idempotency_key: Mapped[Optional[str]] = mapped_column(
        String(160), unique=True, nullable=True
    )
    created_by_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_by_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, server_default=func.now()
    )


class FinanceSale(Base):
    """Vente encaissée, reprise du monolithe pour le suivi de trésorerie.

    Le module stocke les montants finaux validés par la caisse : part
    effectivement encaissée, part laissée à crédit au client et part due par
    l'assureur. Aucune clé étrangère ne pointe vers ``sales`` : l'identifiant
    externe suffit et le module reste détachable.
    """

    __tablename__ = "fin_sales"
    __table_args__ = (
        CheckConstraint(
            "status IN ('POSTED', 'REVERSED')", name="ck_fin_sales_status"
        ),
        CheckConstraint(
            "source IN ('LIVE', 'BACKFILL')", name="ck_fin_sales_source"
        ),
        CheckConstraint(
            "payment_method IN ('CASH', 'BANK', 'MOBILE_MONEY', 'CARD', 'OTHER', 'CREDIT')",
            name="ck_fin_sales_payment_method",
        ),
        CheckConstraint("total_amount > 0", name="ck_fin_sales_total_positive"),
        CheckConstraint("paid_amount >= 0", name="ck_fin_sales_paid_positive"),
        CheckConstraint(
            "client_credit_amount >= 0", name="ck_fin_sales_credit_positive"
        ),
        CheckConstraint(
            "insurance_amount >= 0", name="ck_fin_sales_insurance_positive"
        ),
        CheckConstraint(
            "paid_amount + client_credit_amount + insurance_amount = total_amount",
            name="ck_fin_sales_amounts_formula",
        ),
        UniqueConstraint("sale_external_id", name="uq_fin_sales_external_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    sale_external_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    sale_number: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    customer_external_id: Mapped[Optional[int]] = mapped_column(
        Integer, nullable=True, index=True
    )
    customer_name: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    insurer_external_id: Mapped[Optional[int]] = mapped_column(
        Integer, nullable=True, index=True
    )
    insurer_name: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    payment_method: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    payment_reference: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    sale_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    paid_amount: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0.00")
    )
    client_credit_amount: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0.00")
    )
    insurance_amount: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), nullable=False, default=Decimal("0.00")
    )
    wallet_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("fin_wallets.id", ondelete="SET NULL"), nullable=True
    )
    receipt_transaction_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("fin_transactions.id", ondelete="SET NULL"),
        nullable=True,
    )
    client_receivable_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("fin_receivables.id", ondelete="SET NULL"),
        nullable=True,
    )
    insurer_receivable_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("fin_receivables.id", ondelete="SET NULL"),
        nullable=True,
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="POSTED", index=True
    )
    source: Mapped[str] = mapped_column(
        String(20), nullable=False, default="LIVE", index=True
    )
    created_by_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_by_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        onupdate=_utcnow,
        server_default=func.now(),
    )


class FinanceActivityLog(Base):
    """Piste d'audit fonctionnelle du module (qui a fait quoi)."""

    __tablename__ = "fin_activity_log"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    actor_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    actor_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    action: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    entity: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    entity_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    details: Mapped[Optional[dict]] = mapped_column("metadata", JSON, nullable=True)
    transaction_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, server_default=func.now()
    )


__all__ = [
    "FinanceActivityLog",
    "FinanceCategory",
    "FinanceExpense",
    "FinanceIntegrationEvent",
    "FinanceReceivable",
    "FinanceReceivableCollection",
    "FinanceSale",
    "FinanceSetting",
    "FinanceSupplierInvoice",
    "FinanceSupplierPayment",
    "FinanceTransaction",
    "FinanceTransactionLine",
    "FinanceTransfer",
    "FinanceWallet",
]
