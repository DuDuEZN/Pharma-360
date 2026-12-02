"""Contrats Pydantic du module finance (API publique)."""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

WalletType = Literal["CASH", "SAFE", "BANK", "MOBILE_MONEY", "OTHER"]
Direction = Literal["IN", "OUT"]
TransferStatus = Literal["POSTED", "CANCELLED"]

PositiveMoney = Field(gt=0, max_digits=14, decimal_places=2)
NonNegativeMoney = Field(ge=0, max_digits=14, decimal_places=2)


def _today() -> date:
    return datetime.now(timezone.utc).date()


# --------------------------------------------------------------------- health
class FinanceHealthOut(BaseModel):
    status: str = "ok"
    module: str = "finance"
    version: str
    enabled: bool = True
    currency: str = "XOF"


# -------------------------------------------------------------------- wallets
class WalletCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    wallet_type: WalletType
    opening_balance: Decimal = Field(default=Decimal("0.00"), ge=0, max_digits=14, decimal_places=2)
    currency: str = Field(default="XOF", min_length=3, max_length=3)
    allow_negative: bool = False
    account_code: Optional[str] = Field(default=None, max_length=20)
    description: Optional[str] = None


class WalletUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    wallet_type: Optional[WalletType] = None
    allow_negative: Optional[bool] = None
    is_active: Optional[bool] = None
    account_code: Optional[str] = Field(default=None, max_length=20)
    description: Optional[str] = None


class WalletOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    wallet_type: str
    currency: str
    opening_balance: float
    current_balance: float
    allow_negative: bool
    is_active: bool
    account_code: Optional[str] = None
    description: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class WalletListOut(BaseModel):
    wallets: list[WalletOut]
    total_balance: float


# ----------------------------------------------------------------- adjustment
class WalletAdjustmentCreate(BaseModel):
    amount: Decimal = Field(max_digits=14, decimal_places=2)
    reason: str = Field(min_length=3, max_length=500)
    occurred_on: date = Field(default_factory=_today)
    idempotency_key: Optional[str] = Field(default=None, max_length=160)

    @field_validator("amount")
    @classmethod
    def _not_zero(cls, value: Decimal) -> Decimal:
        if value == 0:
            raise ValueError("Le montant de l'ajustement ne peut pas être nul.")
        return value


class WalletAdjustmentOut(BaseModel):
    wallet_id: int
    transaction_id: int
    amount: float
    new_balance: float
    reason: str
    occurred_on: date
    duplicate: bool = False


# ------------------------------------------------------------------ movements
class WalletMovementOut(BaseModel):
    line_id: int
    transaction_id: int
    date: date
    transaction_type: str
    direction: Direction
    amount: float
    signed_amount: float
    description: Optional[str] = None
    reference: Optional[dict] = None
    created_at: datetime


class WalletMovementListOut(BaseModel):
    movements: list[WalletMovementOut]
    total: int
    wallet: WalletOut


# ------------------------------------------------------------------ transfers
class TransferCreate(BaseModel):
    from_wallet_id: int = Field(gt=0)
    to_wallet_id: int = Field(gt=0)
    amount: Decimal = PositiveMoney
    fee_amount: Decimal = Field(default=Decimal("0.00"), ge=0, max_digits=14, decimal_places=2)
    transfer_date: date = Field(default_factory=_today)
    reference: Optional[str] = Field(default=None, max_length=100)
    notes: Optional[str] = None
    fee_account_code: Optional[str] = Field(default=None, max_length=20)
    idempotency_key: Optional[str] = Field(default=None, max_length=160)

    @model_validator(mode="after")
    def _distinct_wallets(self):
        if self.from_wallet_id == self.to_wallet_id:
            raise ValueError("Les portefeuilles source et destination doivent différer.")
        return self


class TransferOut(BaseModel):
    id: int
    from_wallet_id: int
    from_wallet_name: Optional[str] = None
    to_wallet_id: int
    to_wallet_name: Optional[str] = None
    amount: float
    fee_amount: float
    transfer_date: date
    reference: Optional[str] = None
    notes: Optional[str] = None
    status: str
    transaction_id: int
    created_at: datetime
    duplicate: bool = False


class TransferListOut(BaseModel):
    transfers: list[TransferOut]
    total: int


class TransferCancelIn(BaseModel):
    reason: str = Field(default="Annulation de transfert", max_length=500)


# ----------------------------------------------------------------- receivables
ReceivableType = Literal["CLIENT", "INSURER", "OTHER"]
ReceivableStatus = Literal["OPEN", "PARTIAL", "PAID", "CANCELLED"]
PaymentMethod = Literal["CASH", "BANK", "MOBILE_MONEY", "CARD", "OTHER"]


class DebtorIn(BaseModel):
    kind: Optional[ReceivableType] = None
    external_id: Optional[int] = Field(default=None, ge=0)
    name: str = Field(min_length=1, max_length=200)
    phone: Optional[str] = Field(default=None, max_length=50)


class ReceivableCreate(BaseModel):
    receivable_type: ReceivableType
    debtor: DebtorIn
    reference: Optional[str] = Field(default=None, max_length=120)
    description: Optional[str] = None
    original_amount: Decimal = PositiveMoney
    issue_date: date = Field(default_factory=_today)
    due_date: Optional[date] = None
    account_code: Optional[str] = Field(default=None, max_length=20)
    notes: Optional[str] = None
    idempotency_key: Optional[str] = Field(default=None, max_length=160)

    @model_validator(mode="after")
    def _due_after_issue(self):
        if self.due_date is not None and self.due_date < self.issue_date:
            raise ValueError("La date d'échéance ne peut pas précéder la date d'émission.")
        return self


class ReceivableUpdate(BaseModel):
    debtor_name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    debtor_phone: Optional[str] = Field(default=None, max_length=50)
    reference: Optional[str] = Field(default=None, max_length=120)
    description: Optional[str] = None
    due_date: Optional[date] = None
    account_code: Optional[str] = Field(default=None, max_length=20)
    notes: Optional[str] = None


class ReceivableOut(BaseModel):
    id: int
    receivable_type: str
    debtor_kind: str
    debtor_external_id: Optional[int] = None
    debtor_name: str
    debtor_phone: Optional[str] = None
    reference: Optional[str] = None
    description: Optional[str] = None
    source_module: Optional[str] = None
    external_ref: Optional[str] = None
    original_amount: float
    collected_amount: float
    written_off_amount: float
    outstanding_amount: float
    issue_date: date
    due_date: Optional[date] = None
    status: str
    account_code: Optional[str] = None
    notes: Optional[str] = None
    is_overdue: bool = False
    days_overdue: int = 0
    created_at: datetime
    updated_at: datetime
    duplicate: bool = False
    updated: bool = False


class ReceivableSummaryOut(BaseModel):
    outstanding: float = 0
    overdue: float = 0
    count: int = 0
    by_type: dict[str, float] = Field(default_factory=dict)


class ReceivableListOut(BaseModel):
    receivables: list[ReceivableOut]
    total: int
    summary: ReceivableSummaryOut


class CollectionCreate(BaseModel):
    wallet_id: Optional[int] = Field(default=None, gt=0)
    amount: Decimal = PositiveMoney
    write_off_amount: Decimal = Field(
        default=Decimal("0.00"), ge=0, max_digits=14, decimal_places=2
    )
    collection_date: date = Field(default_factory=_today)
    method: PaymentMethod = "CASH"
    reference: Optional[str] = Field(default=None, max_length=120)
    notes: Optional[str] = None
    idempotency_key: Optional[str] = Field(default=None, max_length=160)


class CollectionOut(BaseModel):
    id: int
    receivable_id: int
    wallet_id: Optional[int] = None
    amount: float
    write_off_amount: float
    collection_date: date
    method: str
    reference: Optional[str] = None
    notes: Optional[str] = None
    transaction_id: int
    created_at: datetime
    duplicate: bool = False


class CollectionListOut(BaseModel):
    collections: list[CollectionOut]
    total: int


class ReceivableWriteOffIn(BaseModel):
    amount: Decimal = PositiveMoney
    reason: str = Field(min_length=3, max_length=500)
    write_off_date: date = Field(default_factory=_today)
    idempotency_key: Optional[str] = Field(default=None, max_length=160)


class ReceivableCancelIn(BaseModel):
    reason: str = Field(default="Annulation de créance", max_length=500)


class ReceivableIntegrationIn(ReceivableCreate):
    source_module: str = Field(min_length=1, max_length=40)
    external_ref: str = Field(min_length=1, max_length=120)


# ------------------------------------------------------- catégories & dépenses
CategoryType = Literal["EXPENSE", "INCOME"]
ExpenseStatus = Literal["POSTED", "REVERSED"]


class CategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    category_type: CategoryType = "EXPENSE"
    account_code: Optional[str] = Field(default=None, max_length=20)
    description: Optional[str] = None
    is_active: bool = True


class CategoryUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    category_type: Optional[CategoryType] = None
    account_code: Optional[str] = Field(default=None, max_length=20)
    description: Optional[str] = None
    is_active: Optional[bool] = None


class CategoryOut(BaseModel):
    id: int
    name: str
    category_type: str
    account_code: Optional[str] = None
    description: Optional[str] = None
    is_active: bool
    is_system: bool
    created_at: datetime
    updated_at: datetime


class CategoryListOut(BaseModel):
    categories: list[CategoryOut]
    total: int


class ExpenseCreate(BaseModel):
    category_id: int = Field(gt=0)
    wallet_id: int = Field(gt=0)
    amount: Decimal = PositiveMoney
    expense_date: date = Field(default_factory=_today)
    beneficiary: Optional[str] = Field(default=None, max_length=200)
    payment_method: PaymentMethod = "CASH"
    reference: Optional[str] = Field(default=None, max_length=120)
    description: Optional[str] = None
    justification: Optional[str] = None
    attachment_url: Optional[str] = None
    account_code: Optional[str] = Field(default=None, max_length=20)
    idempotency_key: Optional[str] = Field(default=None, max_length=160)


class ExpenseOut(BaseModel):
    id: int
    category_id: int
    category_name: Optional[str] = None
    wallet_id: int
    wallet_name: Optional[str] = None
    amount: float
    expense_date: date
    beneficiary: Optional[str] = None
    payment_method: str
    reference: Optional[str] = None
    description: Optional[str] = None
    justification: Optional[str] = None
    attachment_url: Optional[str] = None
    account_code: Optional[str] = None
    status: str
    transaction_id: int
    reversal_transaction_id: Optional[int] = None
    created_at: datetime
    duplicate: bool = False


class ExpenseSummaryOut(BaseModel):
    total: float = 0
    count: int = 0
    by_category: dict[str, float] = Field(default_factory=dict)


class ExpenseListOut(BaseModel):
    expenses: list[ExpenseOut]
    total: int
    summary: ExpenseSummaryOut


class ExpenseReverseIn(BaseModel):
    reason: str = Field(default="Annulation de dépense", max_length=500)


# ------------------------------------------------------ factures fournisseurs
SupplierInvoiceStatus = Literal["OPEN", "PARTIAL", "PAID", "CANCELLED"]


class SupplierInvoiceCreate(BaseModel):
    supplier_external_id: Optional[int] = Field(default=None, ge=0)
    supplier_name: str = Field(min_length=1, max_length=200)
    supplier_phone: Optional[str] = Field(default=None, max_length=50)
    reference: Optional[str] = Field(default=None, max_length=120)
    description: Optional[str] = None
    original_amount: Decimal = PositiveMoney
    issue_date: date = Field(default_factory=_today)
    due_date: Optional[date] = None
    account_code: Optional[str] = Field(default=None, max_length=20)
    notes: Optional[str] = None
    attachment_url: Optional[str] = None
    idempotency_key: Optional[str] = Field(default=None, max_length=160)

    @model_validator(mode="after")
    def _due_after_issue(self):
        if self.due_date is not None and self.due_date < self.issue_date:
            raise ValueError("La date d'échéance ne peut pas précéder la date d'émission.")
        return self


class SupplierInvoiceUpdate(BaseModel):
    supplier_name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    supplier_phone: Optional[str] = Field(default=None, max_length=50)
    reference: Optional[str] = Field(default=None, max_length=120)
    description: Optional[str] = None
    due_date: Optional[date] = None
    account_code: Optional[str] = Field(default=None, max_length=20)
    notes: Optional[str] = None
    attachment_url: Optional[str] = None


class SupplierInvoiceOut(BaseModel):
    id: int
    supplier_external_id: Optional[int] = None
    supplier_name: str
    supplier_phone: Optional[str] = None
    reference: Optional[str] = None
    description: Optional[str] = None
    source_module: Optional[str] = None
    external_ref: Optional[str] = None
    original_amount: float
    paid_amount: float
    outstanding_amount: float
    issue_date: date
    due_date: Optional[date] = None
    status: str
    account_code: Optional[str] = None
    notes: Optional[str] = None
    attachment_url: Optional[str] = None
    is_overdue: bool = False
    days_overdue: int = 0
    transaction_id: int
    cancelled_transaction_id: Optional[int] = None
    created_at: datetime
    updated_at: datetime
    duplicate: bool = False
    updated: bool = False


class SupplierInvoiceSummaryOut(BaseModel):
    outstanding: float = 0
    overdue: float = 0
    count: int = 0
    by_supplier: dict[str, float] = Field(default_factory=dict)


class SupplierInvoiceListOut(BaseModel):
    invoices: list[SupplierInvoiceOut]
    total: int
    summary: SupplierInvoiceSummaryOut


class SupplierPaymentCreate(BaseModel):
    wallet_id: int = Field(gt=0)
    amount: Decimal = PositiveMoney
    payment_date: date = Field(default_factory=_today)
    method: PaymentMethod = "CASH"
    reference: Optional[str] = Field(default=None, max_length=120)
    notes: Optional[str] = None
    idempotency_key: Optional[str] = Field(default=None, max_length=160)


class SupplierPaymentOut(BaseModel):
    id: int
    invoice_id: int
    wallet_id: int
    wallet_name: Optional[str] = None
    amount: float
    payment_date: date
    method: str
    reference: Optional[str] = None
    notes: Optional[str] = None
    transaction_id: int
    created_at: datetime
    duplicate: bool = False


class SupplierPaymentListOut(BaseModel):
    payments: list[SupplierPaymentOut]
    total: int


class SupplierInvoiceCancelIn(BaseModel):
    reason: str = Field(default="Annulation de facture fournisseur", max_length=500)


class SupplierInvoiceIntegrationIn(SupplierInvoiceCreate):
    source_module: str = Field(min_length=1, max_length=40)
    external_ref: str = Field(min_length=1, max_length=120)


# ------------------------------------------------------------------------ ventes
SalePaymentMethod = Literal[
    "CASH", "BANK", "MOBILE_MONEY", "CARD", "OTHER", "CREDIT"
]


class FinanceSaleIn(BaseModel):
    """Instantané d'une vente validée, transmis par le monolithe.

    Tous les montants sont déjà calculés par la caisse : le module finance ne
    recalcule ni le panier, ni le stock, ni la part assureur.
    """

    sale_external_id: int = Field(gt=0)
    sale_number: str = Field(min_length=1, max_length=50)
    sale_date: date = Field(default_factory=_today)
    payment_method: SalePaymentMethod = "CASH"
    payment_reference: Optional[str] = Field(default=None, max_length=120)
    total_amount: Decimal = PositiveMoney
    paid_amount: Decimal = Field(
        default=Decimal("0.00"), ge=0, max_digits=14, decimal_places=2
    )
    client_credit_amount: Decimal = Field(
        default=Decimal("0.00"), ge=0, max_digits=14, decimal_places=2
    )
    insurance_amount: Decimal = Field(
        default=Decimal("0.00"), ge=0, max_digits=14, decimal_places=2
    )
    customer_external_id: Optional[int] = Field(default=None, ge=0)
    customer_name: Optional[str] = Field(default=None, max_length=200)
    customer_phone: Optional[str] = Field(default=None, max_length=50)
    insurer_external_id: Optional[int] = Field(default=None, ge=0)
    insurer_name: Optional[str] = Field(default=None, max_length=200)
    source: Literal["LIVE", "BACKFILL"] = "LIVE"

    @model_validator(mode="after")
    def _amounts_match_total(self):
        total = (self.total_amount or Decimal("0")).quantize(Decimal("0.01"))
        parts = (
            (self.paid_amount or Decimal("0"))
            + (self.client_credit_amount or Decimal("0"))
            + (self.insurance_amount or Decimal("0"))
        ).quantize(Decimal("0.01"))
        if total != parts:
            raise ValueError(
                "La part encaissée, le crédit client et la part assureur "
                "doivent totaliser le montant de la vente."
            )
        if self.payment_method != "CREDIT" and self.paid_amount <= 0 and self.insurance_amount <= 0:
            raise ValueError("Aucun montant à encaisser ni à mettre en créance.")
        return self


class FinanceSaleOut(BaseModel):
    id: int
    sale_external_id: int
    sale_number: str
    customer_external_id: Optional[int] = None
    customer_name: Optional[str] = None
    insurer_external_id: Optional[int] = None
    insurer_name: Optional[str] = None
    payment_method: str
    payment_reference: Optional[str] = None
    sale_date: date
    total_amount: float
    paid_amount: float
    client_credit_amount: float
    insurance_amount: float
    wallet_id: Optional[int] = None
    wallet_name: Optional[str] = None
    receipt_transaction_id: Optional[int] = None
    client_receivable_id: Optional[int] = None
    insurer_receivable_id: Optional[int] = None
    status: str
    source: str
    created_at: datetime
    duplicate: bool = False


class FinanceSaleSummaryOut(BaseModel):
    total_sales: float = 0
    total_received: float = 0
    total_credit: float = 0
    total_insurance: float = 0
    count: int = 0


class FinanceSaleListOut(BaseModel):
    sales: list[FinanceSaleOut]
    total: int
    summary: FinanceSaleSummaryOut


class SalesSyncOut(BaseModel):
    scanned: int = 0
    created: int = 0
    already_present: int = 0
    failed: int = 0
    errors: list[str] = Field(default_factory=list)

