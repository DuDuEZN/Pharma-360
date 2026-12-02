"""
Sale Schemas for Pharmacie 360 Backend
Pydantic models for sale-related API validation
"""

from datetime import datetime
from decimal import Decimal
from typing import Literal, Optional, List

from pydantic import BaseModel, ConfigDict, Field, computed_field

from .rules import amount_due as compute_amount_due


class InsuranceClientInline(BaseModel):
    """Client assuré créé à la volée depuis la caisse."""

    structure_id: Optional[int] = Field(None, description="Structure d'assurance")
    name: str = Field(..., min_length=1, max_length=150)
    phone: Optional[str] = Field(None, max_length=30)
    policy_number: Optional[str] = Field(None, max_length=80)
    coverage_rate: Decimal = Field(default=0, ge=0, le=100)


class PrescriptionInline(BaseModel):
    """Ordonnance saisie au comptoir."""

    prescription_type: Literal["SIMPLE", "ASSURANCE"] = "SIMPLE"
    prescriber_name: str = Field(..., min_length=1, max_length=150)
    prescriber_registration: str = Field(..., min_length=1, max_length=100)
    health_structure: str = Field(..., min_length=1, max_length=150)
    patient_name: str = Field(..., min_length=1, max_length=150)
    patient_client_id: Optional[int] = Field(
        None, description="Client lié au patient, lorsqu'il est enregistré"
    )
    patient_id: Optional[int] = Field(
        None, description="Patient existant (entité distincte du client)"
    )
    patient_phone: Optional[str] = Field(
        None, max_length=30, description="Téléphone d'un nouveau patient"
    )
    scan_path: Optional[str] = Field(
        None, max_length=255, description="Chemin du scan de l'ordonnance"
    )
    notes: Optional[str] = None


# Base Sale Schema
class SaleBase(BaseModel):
    """Base sale schema with common fields"""

    sale_number: Optional[str] = Field(None, max_length=50, description="Sale number")
    customer_id: Optional[int] = Field(None, description="Customer ID")
    user_id: int = Field(..., description="User ID (who created the sale)")
    status: str = Field(
        default="pending",
        description="Sale status (pending, paid, cancelled, refunded)",
    )
    subtotal: Decimal = Field(default=0.00, ge=0, description="Subtotal amount")
    tax_amount: Decimal = Field(default=0.00, ge=0, description="Tax amount")
    discount: Decimal = Field(default=0.00, ge=0, description="Discount amount")
    total: Decimal = Field(default=0.00, ge=0, description="Total amount")
    payment_method: Optional[str] = Field(
        None, max_length=50, description="Payment method"
    )
    payment_reference: Optional[str] = Field(
        None, max_length=100, description="Payment reference"
    )
    notes: Optional[str] = Field(None, description="Additional notes")
    # Assurance
    insurance_structure_id: Optional[int] = Field(None, description="Structure d'assurance")
    insurance_client_id: Optional[int] = Field(None, description="Client assuré existant")
    is_insurance_sale: bool = Field(default=False, description="Vente en mode assurance")
    insurance_rate: Decimal = Field(
        default=0, ge=0, le=100, description="Taux de couverture appliqué (%)"
    )
    insurance_amount: Decimal = Field(default=Decimal("0"), ge=0, description="Part assurance")
    patient_amount: Decimal = Field(default=Decimal("0"), ge=0, description="Part client")
    has_preorder: bool = Field(default=False, description="La vente contient une précommande")
    insured_customer_id: Optional[int] = None
    insured_customer_name: Optional[str] = None
    insurer_snapshot: Optional[str] = None
    employer_snapshot: Optional[str] = None
    policy_number_snapshot: Optional[str] = None
    member_number_snapshot: Optional[str] = None
    covered_categories_snapshot: Optional[str] = None
    uncovered_categories_snapshot: Optional[str] = None
    is_credit: bool = Field(default=False, description="Vente a credit (reserve au gestionnaire)")


# Sale Item Create Schema
class SaleItemCreate(BaseModel):
    """Schema for creating a sale item"""

    batch_id: Optional[int] = Field(
        None, description="Batch ID (NULL pour une ligne en précommande)"
    )
    product_id: int = Field(..., description="Product ID")
    quantity: int = Field(..., ge=1, description="Quantity")
    unit_price: Decimal = Field(..., ge=0, description="Unit price")
    sale_unit: str = Field(
        default="box",
        pattern="^(box|bulk)$",
        description="Unité vendue : 'box' (boîte) ou 'bulk' (vrac)",
    )
    is_preorder: bool = Field(
        default=False, description="Vendre ce produit en précommande (stock zéro)"
    )


# Sale Item Response Schema
class SaleItemResponse(BaseModel):
    """Schema for sale item response"""

    id: int = Field(..., description="Sale item ID")
    sale_id: int = Field(..., description="Sale ID")
    batch_id: Optional[int] = Field(None, description="Batch ID (NULL en précommande)")
    product_id: int = Field(..., description="Product ID")
    product_name: str = Field(..., description="Product name")
    product_code: Optional[str] = Field(None, description="Product code/SKU")
    product_barcode: Optional[str] = Field(None, description="Product barcode")
    batch_barcode: Optional[str] = Field(
        None,
        description="Code-barres du lot (code produit + numéro de lot), tel qu'imprimé sur l'étiquette",
    )
    batch_number: Optional[str] = Field(None, description="Batch number")
    batch_location: Optional[str] = Field(
        None, description="Batch storage location (rayon)"
    )
    quantity: int = Field(..., description="Quantity")
    sale_unit: str = Field(default="box", description="box ou bulk")
    unit_price: Decimal = Field(..., description="Unit price")
    total_price: Decimal = Field(..., description="Total price")
    tax_rate: Decimal = Field(default=0, description="Taux de TVA de la ligne (%)")
    tax_amount: Decimal = Field(default=0, description="Montant de TVA de la ligne")
    is_preorder: bool = Field(default=False, description="Ligne en précommande")
    is_reimbursable: bool = Field(default=True, description="Produit éligible assurance")
    insurance_rate: Decimal = Field(default=0, description="Taux de couverture (%)")
    insurance_amount: Decimal = Field(default=Decimal("0"), description="Part assurance")
    patient_amount: Decimal = Field(default=Decimal("0"), description="Part client")
    expiry_date: Optional[str] = Field(None, description="Expiry date at time of sale")
    created_at: datetime = Field(..., description="Creation timestamp")

    model_config = ConfigDict(from_attributes=True, json_encoders={Decimal: float})


# Sale Create Schema
class SaleCreate(SaleBase):
    """Schema for creating a new sale"""

    items: List[SaleItemCreate] = Field(..., description="List of sale items")
    insurance_client: Optional[InsuranceClientInline] = Field(
        None, description="Client assuré à créer à la volée"
    )
    prescription: Optional[PrescriptionInline] = Field(
        None, description="Ordonnance (obligatoire si un produit l'exige)"
    )
    allow_preorder: bool = Field(
        default=False,
        description="Autoriser le basculement automatique en précommande si stock nul",
    )
    preorder_customer_name: Optional[str] = Field(None, max_length=150)
    preorder_customer_phone: Optional[str] = Field(None, max_length=30)


# Sale Update Schema
class SaleUpdate(BaseModel):
    """Schema for updating a sale"""

    customer_id: Optional[int] = Field(None)
    status: Optional[str] = Field(None)
    subtotal: Optional[Decimal] = Field(None, ge=0)
    tax_amount: Optional[Decimal] = Field(None, ge=0)
    discount: Optional[Decimal] = Field(None, ge=0)
    total: Optional[Decimal] = Field(None, ge=0)
    payment_method: Optional[str] = Field(None, max_length=50)
    payment_reference: Optional[str] = Field(None, max_length=100)
    notes: Optional[str] = Field(None)


# Sale Response Schema
class SaleResponse(SaleBase):
    """Schema for sale response (includes computed fields)"""

    id: int = Field(..., description="Sale ID")
    customer_name: Optional[str] = Field(None, description="Customer name")
    user_name: str = Field(..., description="User name")
    is_pending: bool = Field(..., description="Whether sale is pending")
    is_paid: bool = Field(..., description="Whether sale is paid")
    is_cancelled: bool = Field(..., description="Whether sale is cancelled")
    is_refunded: bool = Field(..., description="Whether sale is refunded")
    item_count: int = Field(..., description="Number of items")
    total_items: int = Field(..., description="Total quantity")
    payment_date: Optional[datetime] = Field(None, description="Payment date")
    created_at: datetime = Field(..., description="Creation timestamp")
    updated_at: datetime = Field(..., description="Last update timestamp")

    model_config = ConfigDict(from_attributes=True, json_encoders={Decimal: float})

    @computed_field
    @property
    def amount_due(self) -> Decimal:
        """Montant à encaisser en caisse (part client pour une vente assurée)."""
        return compute_amount_due(self.is_insurance_sale, self.total, self.patient_amount)


# Sale Detail Response Schema
class SaleDetailResponse(SaleResponse):
    """Schema for detailed sale response"""

    items: List[SaleItemResponse] = Field(..., description="List of sale items")
    prescription_id: Optional[int] = Field(None, description="Ordonnance liée")
    prescription_number: Optional[str] = Field(None, description="Numéro d'ordonnance")
    prescription_scan_path: Optional[str] = Field(
        None, description="Scan de l'ordonnance liée"
    )


# Sale List Response Schema
class SaleListResponse(BaseModel):
    """Schema for listing sales with pagination"""

    sales: List[SaleResponse] = Field(..., description="List of sales")
    total: int = Field(..., description="Total number of sales")
    page: int = Field(..., description="Current page")
    page_size: int = Field(..., description="Number of items per page")
    total_pages: int = Field(..., description="Total number of pages")


# Sale Validation Response Schema
class BulkLabel(BaseModel):
    """Étiquettes à imprimer pour les unités de vrac reconditionnées."""

    product_id: int = Field(..., description="Product ID")
    product_name: str = Field(..., description="Product name")
    barcode: Optional[str] = Field(None, description="Product barcode (inchangé)")
    price: Decimal = Field(default=0, description="Prix de vente de l'unité")
    batch_number: Optional[str] = Field(None, description="Batch number")
    expiry_date: Optional[str] = Field(None, description="Date de péremption")
    sale_date: Optional[str] = Field(None, description="Date de reconditionnement")
    quantity: int = Field(default=0, description="Nombre d'étiquettes à imprimer")
    units_per_box: int = Field(default=1, description="Unités par boîte")


class PreorderInfo(BaseModel):
    """Précommande créée par une vente."""

    id: int
    product_id: int
    product_name: str
    quantity: int
    pickup_code: str
    status: str = "EN_ATTENTE"


class SaleValidationResponse(BaseModel):
    """Schema for sale validation response"""

    success: bool = Field(..., description="Whether validation was successful")
    sale_id: Optional[int] = Field(None, description="Sale ID if created")
    sale_number: Optional[str] = Field(None, description="Sale number if created")
    errors: List[str] = Field(
        default_factory=list, description="List of validation errors"
    )
    warnings: List[str] = Field(
        default_factory=list, description="Avertissements non bloquants"
    )
    bulk_labels: List[BulkLabel] = Field(
        default_factory=list,
        description="Étiquettes de vrac à imprimer après reconditionnement",
    )
    reconditioned_boxes: int = Field(
        default=0, description="Nombre de boîtes ouvertes pour le vrac"
    )
    insurance_amount: Decimal = Field(
        default=0, description="Part assurance calculée sur la vente"
    )
    patient_amount: Decimal = Field(
        default=0, description="Part restant à charge du client"
    )
    prescription_number: Optional[str] = Field(
        None, description="Numéro d'ordonnance enregistrée"
    )
    preorders: List[PreorderInfo] = Field(
        default_factory=list, description="Précommandes générées"
    )


# --- Devis panier (calcul avant validation caisse) -----------------------
class SaleQuoteRequest(BaseModel):
    """Demande de calcul d'un panier, sans créer de vente."""

    customer_id: Optional[int] = None
    insurance_structure_id: Optional[int] = None
    insurance_client_id: Optional[int] = None
    is_insurance_sale: bool = False
    insurance_rate: Optional[Decimal] = Field(None, ge=0, le=100)
    discount: Decimal = Field(default=0, ge=0)
    items: List[SaleItemCreate] = Field(..., description="Articles du panier")


class QuoteLine(BaseModel):
    product_id: int
    product_name: str
    category_id: Optional[int] = None
    category_name: Optional[str] = None
    quantity: int
    sale_unit: str = "box"
    unit_price: Decimal
    subtotal: Decimal
    tax_rate: Decimal = 0
    tax_amount: Decimal = 0
    total: Decimal
    insurance_rate: Decimal = 0
    insurance_amount: Decimal = 0
    patient_amount: Decimal = 0
    is_reimbursable: bool = True
    category_covered: bool = True
    is_preorder: bool = False

    model_config = ConfigDict(json_encoders={Decimal: float})


class QuoteResponse(BaseModel):
    insurance_mode: bool = False
    insured_customer_id: Optional[int] = None
    insured_customer_name: Optional[str] = None
    insurer_name: Optional[str] = None
    coverage_rate: Decimal = 0
    covered_category_ids: List[int] = Field(default_factory=list)
    lines: List[QuoteLine] = Field(default_factory=list)
    subtotal: Decimal = 0
    discount: Decimal = 0
    tax_amount: Decimal = 0
    total: Decimal = 0
    insurance_amount: Decimal = 0
    patient_amount: Decimal = 0

    model_config = ConfigDict(json_encoders={Decimal: float})


# Sale Payment Schema
class SalePayment(BaseModel):
    """Schema for sale payment"""

    payment_method: str = Field(..., description="Payment method")
    payment_reference: Optional[str] = Field(None, description="Payment reference")


# Sale Payment Response Schema
class SalePaymentResponse(BaseModel):
    """Schema for sale payment response"""

    success: bool = Field(..., description="Whether payment was successful")
    sale_id: int = Field(..., description="Sale ID")
    sale_number: Optional[str] = Field(None, description="Sale number")
    payment_date: Optional[datetime] = Field(None, description="Payment date")
    cash_session_id: Optional[int] = Field(
        None, description="Cash session that processed the payment"
    )
    error: Optional[str] = Field(None, description="Error message if failed")


class OfflinePaymentReconcileRequest(BaseModel):
    """Encaissement validé hors ligne puis rejoué au retour du réseau."""

    local_reference: str = Field(..., min_length=3, max_length=120)
    sale_id: int = Field(..., gt=0)
    payment_method: str = Field(..., min_length=1, max_length=50)
    amount_paid: Optional[Decimal] = Field(None, ge=0)
    payment_date: Optional[datetime] = Field(None, description="Date locale de l'encaissement")


class OfflinePaymentReconcileResponse(BaseModel):
    """Résultat idempotent de la réconciliation d'un encaissement hors ligne."""

    success: bool
    already_reconciled: bool = False
    local_reference: str
    sale_id: int
    sale_number: Optional[str] = None
    payment_date: Optional[datetime] = None
    cash_session_id: Optional[int] = None
    error: Optional[str] = None

    model_config = ConfigDict(json_encoders={Decimal: float})


# Queue Item Schema (for WebSocket communication)
class QueueItem(BaseModel):
    """Schema for queue item (WebSocket communication)"""

    sale_id: int = Field(..., description="Sale ID")
    sale_number: str = Field(..., description="Sale number")
    customer_name: Optional[str] = Field(None, description="Customer name")
    total: Decimal = Field(..., description="Montant à encaisser en caisse")
    item_count: int = Field(..., description="Number of items")
    timestamp: datetime = Field(..., description="Timestamp")

    model_config = ConfigDict(json_encoders={Decimal: float})
