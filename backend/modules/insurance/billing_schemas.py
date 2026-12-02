from datetime import datetime, date
from decimal import Decimal
from typing import Optional, List

from pydantic import BaseModel, ConfigDict, Field

class InvoiceGenerateRequest(BaseModel):
    insurance_structure_id: int
    period_start: str
    period_end: str
    due_date: Optional[str] = None
    notes: Optional[str] = None

class InvoiceLineResponse(BaseModel):
    id: int
    sale_id: int
    sale_number: Optional[str] = None
    sale_date: Optional[datetime] = None
    assured_name: Optional[str] = None
    patient_name: Optional[str] = None
    employer_name: Optional[str] = None
    policy_number: Optional[str] = None
    member_number: Optional[str] = None
    prescriber_name: Optional[str] = None
    total_amount: float = 0
    insurance_amount: float = 0
    patient_amount: float = 0
    model_config = ConfigDict(from_attributes=True)

class InvoicePaymentResponse(BaseModel):
    """Paiement assureur alloué à une facture."""

    id: int
    payment_id: int
    amount: float = 0
    payment_date: Optional[datetime] = None
    method: Optional[str] = None
    reference: Optional[str] = None
    model_config = ConfigDict(from_attributes=True)


class InvoiceResponse(BaseModel):
    id: int
    invoice_number: str
    insurance_structure_id: int
    structure_name: Optional[str] = None
    period_start: date
    period_end: date
    status: str
    issue_date: Optional[datetime] = None
    due_date: Optional[date] = None
    total_amount: float = 0
    paid_amount: float = 0
    remaining: float = 0
    notes: Optional[str] = None
    created_at: datetime
    lines: List[InvoiceLineResponse] = Field(default_factory=list)
    payments: List[InvoicePaymentResponse] = Field(default_factory=list)
    model_config = ConfigDict(from_attributes=True)

class InvoiceListResponse(BaseModel):
    items: List[InvoiceResponse] = Field(default_factory=list)
    total: int = 0


class InvoiceUpdate(BaseModel):
    """Champs modifiables d'une facture de recouvrement."""

    due_date: Optional[date] = None
    notes: Optional[str] = None

class PaymentCreate(BaseModel):
    insurance_structure_id: int
    amount: float
    method: Optional[str] = None
    reference: Optional[str] = None
    notes: Optional[str] = None
    allocations: List[dict] = Field(default_factory=list)  # [{invoice_id, amount}]


class PaymentResponse(BaseModel):
    id: int
    insurance_structure_id: int
    structure_name: Optional[str] = None
    amount: float
    method: Optional[str] = None
    reference: Optional[str] = None
    notes: Optional[str] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class PaymentListResponse(BaseModel):
    items: List[PaymentResponse] = Field(default_factory=list)
    total: int = 0
