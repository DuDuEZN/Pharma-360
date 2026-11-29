"""Schemas du module Ordonnancier."""

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class PrescriptionBase(BaseModel):
    prescription_type: Literal["SIMPLE", "ASSURANCE"] = "SIMPLE"
    patient_name: str = Field(..., min_length=1, max_length=150)
    prescriber_name: str = Field(..., min_length=1, max_length=150)
    prescriber_registration: str = Field(..., min_length=1, max_length=100)
    health_structure: str = Field(..., min_length=1, max_length=150)
    notes: Optional[str] = None
    scan_path: Optional[str] = Field(None, max_length=255)


class PrescriptionCreate(PrescriptionBase):
    sale_id: Optional[int] = None
    customer_id: Optional[int] = None
    insurance_structure_id: Optional[int] = None
    insurance_client_id: Optional[int] = None


class PrescriptionUpdate(BaseModel):
    """Correction partielle : les champs liés à la vente ne sont pas modifiables."""

    prescription_type: Optional[Literal["SIMPLE", "ASSURANCE"]] = None
    patient_name: Optional[str] = Field(None, min_length=1, max_length=150)
    prescriber_name: Optional[str] = Field(None, min_length=1, max_length=150)
    prescriber_registration: Optional[str] = Field(None, min_length=1, max_length=100)
    health_structure: Optional[str] = Field(None, min_length=1, max_length=150)
    notes: Optional[str] = None
    scan_path: Optional[str] = Field(None, max_length=255)
    correction_reason: Optional[str] = Field(
        None, max_length=255, description="Motif obligatoire pour toute correction"
    )


class PrescriptionResponse(PrescriptionBase):
    id: int
    prescription_number: str
    sale_id: Optional[int] = None
    sale_number: Optional[str] = None
    customer_id: Optional[int] = None
    customer_name: Optional[str] = None
    patient_id: Optional[int] = None
    corrected_by: Optional[int] = None
    correction_count: int = 0
    insurance_structure_id: Optional[int] = None
    insurance_structure_name: Optional[str] = None
    insurance_client_id: Optional[int] = None
    insurance_client_name: Optional[str] = None
    created_by: Optional[int] = None
    author_name: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class PrescriptionListResponse(BaseModel):
    items: list[PrescriptionResponse] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 20


class AutocompleteItem(BaseModel):
    value: str
    registration: Optional[str] = None
    prescriber_name: Optional[str] = None


class AutocompleteResponse(BaseModel):
    items: list[AutocompleteItem] = Field(default_factory=list)


class PatientBase(BaseModel):
    client_id: Optional[int] = None
    insured_client_id: Optional[int] = None
    relation_type: Optional[str] = Field(None, max_length=30)
    name: str = Field(..., min_length=1, max_length=150)
    phone: Optional[str] = Field(None, max_length=30)
    address: Optional[str] = None
    birth_date: Optional[str] = None
    notes: Optional[str] = None

class PatientCreate(PatientBase):
    pass

class PatientUpdate(BaseModel):
    client_id: Optional[int] = None
    insured_client_id: Optional[int] = None
    relation_type: Optional[str] = Field(None, max_length=30)
    name: Optional[str] = Field(None, min_length=1, max_length=150)
    phone: Optional[str] = Field(None, max_length=30)
    address: Optional[str] = None
    birth_date: Optional[str] = None
    notes: Optional[str] = None

class PatientResponse(PatientBase):
    id: int
    created_at: datetime
    updated_at: datetime
    client_name: Optional[str] = None
    insured_client_name: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)
