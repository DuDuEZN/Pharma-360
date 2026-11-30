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
