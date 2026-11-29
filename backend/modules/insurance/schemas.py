"""Schemas du module Assurance."""

from datetime import datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class InsuranceStructureBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=150)
    code: Optional[str] = Field(None, max_length=50)
    contact: Optional[str] = Field(None, max_length=150)
    phone: Optional[str] = Field(None, max_length=30)
    email: Optional[str] = Field(None, max_length=120)
    address: Optional[str] = None
    is_active: bool = True


class InsuranceStructureCreate(InsuranceStructureBase):
    pass


class InsuranceStructureUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=150)
    code: Optional[str] = Field(None, max_length=50)
    contact: Optional[str] = Field(None, max_length=150)
    phone: Optional[str] = Field(None, max_length=30)
    email: Optional[str] = Field(None, max_length=120)
    address: Optional[str] = None
    is_active: Optional[bool] = None


class InsuranceStructureResponse(InsuranceStructureBase):
    id: int
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True, json_encoders={Decimal: float})


class InsuranceClientBase(BaseModel):
    structure_id: int
    customer_id: Optional[int] = None
    name: str = Field(..., min_length=1, max_length=150)
    phone: Optional[str] = Field(None, max_length=30)
    policy_number: Optional[str] = Field(None, max_length=80)
    coverage_rate: Decimal = Field(default=0, ge=0, le=100)
    is_active: bool = True


class InsuranceClientCreate(InsuranceClientBase):
    pass


class InsuranceClientUpdate(BaseModel):
    structure_id: Optional[int] = None
    customer_id: Optional[int] = None
    name: Optional[str] = Field(None, min_length=1, max_length=150)
    phone: Optional[str] = Field(None, max_length=30)
    policy_number: Optional[str] = Field(None, max_length=80)
    coverage_rate: Optional[Decimal] = Field(None, ge=0, le=100)
    is_active: Optional[bool] = None


class InsuranceClientResponse(InsuranceClientBase):
    id: int
    structure_name: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True, json_encoders={Decimal: float})


class InsuranceListResponse(BaseModel):
    structures: list[InsuranceStructureResponse] = Field(default_factory=list)
    total: int = 0


class EmployerBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=150)
    address: Optional[str] = None
    phone: Optional[str] = Field(None, max_length=30)
    email: Optional[str] = Field(None, max_length=120)
    notes: Optional[str] = None

class EmployerCreate(EmployerBase):
    pass

class EmployerUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=150)
    address: Optional[str] = None
    phone: Optional[str] = Field(None, max_length=30)
    email: Optional[str] = Field(None, max_length=120)
    notes: Optional[str] = None

class EmployerResponse(EmployerBase):
    id: int
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


class InsuredCustomerResponse(BaseModel):
    """Client assuré : un client dont la case « Assuré » est cochée."""

    id: int
    name: str
    phone: Optional[str] = None
    email: Optional[str] = None
    address: Optional[str] = None
    insurance_structure_id: Optional[int] = None
    structure_name: Optional[str] = None
    employer_id: Optional[int] = None
    employer_name: Optional[str] = None
    policy_number: Optional[str] = None
    member_number: Optional[str] = None
    coverage_rate: Decimal = 0
    covered_category_ids: list[int] = []
    covered_category_names: list[str] = []
    uncovered_category_ids: list[int] = []
    uncovered_category_names: list[str] = []
    uncovered_categories_configured: bool = False
    is_active: bool = True
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True, json_encoders={Decimal: float})


class InsuranceSaleResponse(BaseModel):
    id: int
    sale_number: str
    created_at: datetime
    status: str
    customer_id: Optional[int] = None
    customer_name: Optional[str] = None
    insurance_structure_id: Optional[int] = None
    structure_name: Optional[str] = None
    insurance_rate: float = 0
    insured_customer_name: Optional[str] = None
    insurer_snapshot: Optional[str] = None
    employer_snapshot: Optional[str] = None
    policy_number_snapshot: Optional[str] = None
    member_number_snapshot: Optional[str] = None
    total: float = 0
    insurance_amount: float = 0
    patient_amount: float = 0
    is_invoiced: bool = False

    model_config = ConfigDict(from_attributes=True, json_encoders={Decimal: float})
