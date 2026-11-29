"""Schémas de l'intégration e-MECeF / SyGMEF (DGI Bénin).

Les noms et valeurs suivent exactement le OpenAPI public ``e-MCF 1.0`` :
https://developper.impots.bj/sygmef-emcf/swagger/v1/swagger.json
"""

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

InvoiceType = Literal["FV", "FA", "EV", "EA"]
TaxGroup = Literal["A", "B", "C", "D", "E", "F"]
PaymentType = Literal[
    "ESPECES", "VIREMENT", "CARTEBANCAIRE", "MOBILEMONEY", "CHEQUES", "CREDIT", "AUTRE"
]
AibGroup = Literal["A", "B"]
Environment = Literal["test", "production"]

TOKEN_MASK = "••••••••••••"


class EmecefConfigResponse(BaseModel):
    enabled: bool = False
    environment: Environment = "test"
    base_url: str = ""
    ifu: str = ""
    nim: str = ""
    operator_name: str = ""
    operator_id: str = ""
    default_tax_group: TaxGroup = "A"
    invoice_type: InvoiceType = "FV"
    aib: AibGroup = "A"
    payment_reference: str = ""
    has_api_token: bool = False
    api_token: str = ""


class EmecefConfigUpdate(BaseModel):
    enabled: Optional[bool] = None
    environment: Optional[Environment] = None
    api_token: Optional[str] = None
    ifu: Optional[str] = None
    nim: Optional[str] = None
    operator_name: Optional[str] = None
    operator_id: Optional[str] = None
    default_tax_group: Optional[TaxGroup] = None
    invoice_type: Optional[InvoiceType] = None
    aib: Optional[AibGroup] = None
    payment_reference: Optional[str] = None


class SecurityElementsDto(BaseModel):
    """Réponse de ``PUT /api/invoice/{uid}/confirm`` (champs DGI d'origine)."""

    dateTime: Optional[str] = None
    qrCode: Optional[str] = None
    codeMECeFDGI: Optional[str] = None
    counters: Optional[str] = None
    nim: Optional[str] = None
    errorCode: Optional[str] = None
    errorDesc: Optional[str] = None


class EmecefConnectionTest(BaseModel):
    status: bool
    version: Optional[str] = None
    ifu: Optional[str] = None
    nim: Optional[str] = None
    tokenValid: Optional[str] = None
    serverDateTime: Optional[str] = None
    emcfList: List[Dict[str, Any]] = Field(default_factory=list)
    taxGroups: Optional[Dict[str, Any]] = None
    invoiceTypes: List[Dict[str, Any]] = Field(default_factory=list)
    paymentTypes: List[Dict[str, Any]] = Field(default_factory=list)


class EmecefIssueRequest(BaseModel):
    """Référence idempotente fournie par la caisse hors ligne."""

    idempotency_key: Optional[str] = None


class EmecefIssueResponse(BaseModel):
    sale_id: int
    sale_number: str
    uid: Optional[str] = None
    status: str
    already_issued: bool = False
    code_mecef_dgi: Optional[str] = None
    nim: Optional[str] = None
    counters: Optional[str] = None
    qr_code: Optional[str] = None
    date_time: Optional[str] = None
    totals: Dict[str, Any] = Field(default_factory=dict)
    error_code: Optional[str] = None
    error_desc: Optional[str] = None
