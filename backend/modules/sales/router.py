"""
Sales API Endpoints for Pharmacie 360 Backend
FastAPI endpoints for sale management with FEFO batch selection
"""

import os
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Annotated, Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.config import settings
from ...core.database import get_db
from ...core.logging import get_logger
from ...core.security import RBACUtils, get_current_user, get_current_user_with_role
from ...models.offline_sale import OfflineSalePayment
from ...models.patient import Employer
from ...models.sale import Sale
from ...models.user import User
from ..finance.schemas import SalesSyncOut
from .finance_bridge import sync_paid_sales
from .schemas import (
    OfflinePaymentReconcileRequest,
    OfflinePaymentReconcileResponse,
    QueueItem,
    QuoteResponse,
    SaleCreate,
    SaleQuoteRequest,
    SaleDetailResponse,
    SaleItemResponse,
    SaleListResponse,
    SalePayment,
    SalePaymentResponse,
    SaleResponse,
    SaleValidationResponse,
)
from .service import SaleService

# Create router
router = APIRouter(prefix="/sales", tags=["sales"])

logger = get_logger(__name__)


def _label_barcode(item) -> Optional[str]:
    """Code-barres imprimé sur l'étiquette du lot : code produit + n° de lot.

    C'est cette valeur que le caissier scanne et contrôle. On préfère le
    code-barres enregistré sur le lot ; à défaut on le reconstruit comme le
    fait la validation de livraison (code racine + '-' + numéro de lot).
    """
    batch = getattr(item, "batch", None)
    product = getattr(item, "product", None)
    if batch is not None and batch.barcode:
        return batch.barcode
    root = (getattr(product, "code", None) or "").strip()
    lot = (getattr(batch, "batch_number", None) or "").strip() if batch else ""
    if root and lot:
        return f"{root}-{lot}"
    if root:
        return root
    return getattr(product, "barcode", None)


@router.get(
    "/",
    response_model=SaleListResponse,
    summary="List all sales",
    description="Get a paginated list of all sales",
)
async def list_sales(
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    status: Annotated[Optional[str], Query()] = None,
    user_id: Annotated[Optional[int], Query()] = None,
    customer_id: Annotated[Optional[int], Query()] = None,
    date_from: Annotated[Optional[str], Query()] = None,
    date_to: Annotated[Optional[str], Query()] = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> SaleListResponse:
    """List sales endpoint"""
    return await SaleService.list_sales(
        page=page,
        page_size=page_size,
        status=status,
        user_id=user_id,
        customer_id=customer_id,
        date_from=date_from,
        date_to=date_to,
        db=db,
    )


@router.get(
    "/today",
    response_model=SaleListResponse,
    summary="Get today's sales",
    description="Get all sales created today",
)
async def get_today_sales(
    db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)
) -> SaleListResponse:
    """Get today's sales endpoint"""
    from datetime import datetime

    today = datetime.now().strftime("%Y-%m-%d")

    return await SaleService.list_sales(
        page=1, page_size=100, date_from=today, date_to=today, db=db
    )


@router.get(
    "/pending",
    response_model=SaleListResponse,
    summary="Get pending sales",
    description="Get all pending sales (seller, cashier, manager, or admin only)",
)
async def get_pending_sales(
    db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)
) -> SaleListResponse:
    """Get pending sales endpoint"""
    return await SaleService.list_sales(page=1, page_size=100, status="pending", db=db)


@router.get(
    "/queue",
    response_model=list[QueueItem],
    summary="Get cashier queue",
    description="Get list of pending sales for cashier queue (cashier or admin only)",
)
async def get_queue(
    db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_user)
) -> list[QueueItem]:
    """Get queue endpoint"""
    # Check permissions
    if not RBACUtils.has_permission(current_user.role, "cashier"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only cashier or admin users can view the queue",
        )

    return await SaleService.get_queue_items(db)


@router.post(
    "/quote",
    response_model=QuoteResponse,
    summary="Calculer un panier avant validation",
    description="Applique le taux de l'assuré et ses catégories couvertes, sans créer de vente",
)
async def quote_sale(
    quote_data: SaleQuoteRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> QuoteResponse:
    return await SaleService.quote_sale(quote_data, db)


@router.post(
    "/finance-sync",
    response_model=SalesSyncOut,
    summary="Reprendre les ventes payées dans la gestion financière",
    description=(
        "Crée le suivi financier des ventes payées qui n'ont pas encore "
        "alimenté la trésorerie ou les créances. Rejeu sans double comptage."
    ),
)
async def sync_finance_sales(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> SalesSyncOut:
    if current_user.role not in ("manager", "admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Seuls le gérant et l'administrateur peuvent reprendre les ventes.",
        )
    result = await sync_paid_sales(db, actor=current_user)
    return SalesSyncOut(**result)


@router.get(
    "/{sale_id}",
    response_model=SaleDetailResponse,
    summary="Get a specific sale",
    description="Get detailed sale information including all items",
)
async def get_sale(
    sale_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> SaleDetailResponse:
    """Get sale endpoint"""
    sale = await SaleService.get_sale_by_id(sale_id, db)

    if not sale:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Sale not found"
        )

    # Check permissions (cashier, seller, manager, admin, or the sale owner).
    # Le caissier doit pouvoir consulter le détail pour contrôler les produits
    # (code-barres + rayon) avant validation du paiement.
    if (
        not RBACUtils.has_permission(current_user.role, "cashier")
        and sale.user_id != current_user.id
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only view your own sales or have manager/admin privileges",
        )

    # Les ventes créées avant la mise en place des snapshots ont ces champs
    # vides. On les reconstitue à la lecture, sans réécrire l'historique.
    customer = sale.customer
    employer = None
    if customer is not None and customer.employer_id:
        employer = await db.get(Employer, customer.employer_id)

    insurer_snapshot = sale.insurer_snapshot
    if not insurer_snapshot:
        if sale.insurance_structure is not None:
            insurer_snapshot = sale.insurance_structure.name
        elif sale.insurance_client is not None:
            insurer_snapshot = sale.insurance_client.name

    policy_number_snapshot = (
        sale.policy_number_snapshot
        or (sale.insurance_client.policy_number if sale.insurance_client else None)
        or (customer.policy_number if customer else None)
    )
    member_number_snapshot = (
        sale.member_number_snapshot
        or getattr(sale.insurance_client, "member_number", None)
        or (customer.member_number if customer else None)
    )

    # Convert to detail response (construction explicite : les champs calculés
    # `user_name`, `item_count`, `total_items` ne sont pas des colonnes).
    detail_response = SaleDetailResponse(
        id=sale.id,
        sale_number=sale.sale_number,
        customer_id=sale.customer_id,
        user_id=sale.user_id,
        status=sale.status,
        subtotal=sale.subtotal,
        tax_amount=sale.tax_amount,
        discount=sale.discount,
        total=sale.total,
        payment_method=sale.payment_method,
        payment_reference=sale.payment_reference,
        notes=sale.notes,
        insurance_structure_id=sale.insurance_structure_id,
        insurance_client_id=sale.insurance_client_id,
        is_insurance_sale=sale.is_insurance_sale,
        insurance_rate=sale.insurance_rate,
        insurance_amount=sale.insurance_amount,
        patient_amount=sale.patient_amount,
        has_preorder=sale.has_preorder,
        insured_customer_id=sale.insured_customer_id,
        insured_customer_name=sale.insured_customer_name or (customer.name if customer else None),
        insurer_snapshot=insurer_snapshot,
        employer_snapshot=sale.employer_snapshot or (employer.name if employer else None),
        policy_number_snapshot=policy_number_snapshot,
        member_number_snapshot=member_number_snapshot,
        covered_categories_snapshot=sale.covered_categories_snapshot,
        uncovered_categories_snapshot=sale.uncovered_categories_snapshot,
        prescription_id=sale.prescription.id if sale.prescription else None,
        prescription_number=(
            sale.prescription.prescription_number if sale.prescription else None
        ),
        prescription_scan_path=(
            sale.prescription.scan_path if sale.prescription else None
        ),
        customer_name=sale.customer.name if sale.customer else None,
        user_name=sale.user.username if sale.user else "",
        is_pending=sale.is_pending,
        is_paid=sale.is_paid,
        is_cancelled=sale.is_cancelled,
        is_refunded=sale.is_refunded,
        item_count=sale.item_count,
        total_items=sale.total_items,
        payment_date=sale.payment_date,
        created_at=sale.created_at,
        updated_at=sale.updated_at,
        items=[
            SaleItemResponse(
                id=item.id,
                sale_id=item.sale_id,
                batch_id=item.batch_id,
                product_id=item.product_id,
                product_name=item.product.name if item.product else "Unknown",
                product_code=item.product.code if item.product else None,
                product_barcode=item.product.barcode if item.product else None,
                batch_barcode=_label_barcode(item),
                batch_number=item.batch.batch_number if item.batch else None,
                batch_location=item.batch.location if item.batch else None,
                quantity=item.quantity,
                sale_unit=item.sale_unit or "box",
                unit_price=item.unit_price,
                total_price=item.total_price,
                tax_rate=item.tax_rate,
                tax_amount=item.tax_amount,
                is_preorder=item.is_preorder,
                is_reimbursable=item.is_reimbursable,
                insurance_rate=item.insurance_rate,
                insurance_amount=item.insurance_amount,
                patient_amount=item.patient_amount,
                expiry_date=(
                    item.expiry_date.isoformat() if item.expiry_date else None
                ),
                created_at=item.created_at,
            )
            for item in sale.items
        ],
    )

    return detail_response


@router.post(
    "/",
    response_model=SaleValidationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new sale",
    description="Create a new sale with FEFO batch selection (seller or admin only)",
)
async def create_sale(
    sale_data: SaleCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> SaleValidationResponse:
    """Create sale endpoint"""
    # Check permissions
    if not RBACUtils.has_permission(current_user.role, "seller"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only seller or admin users can create sales",
        )

    return await SaleService.create_sale(
        sale_data=sale_data, db=db, current_user=current_user
    )


@router.post(
    "/prescription-scans",
    summary="Joindre le scan d'une ordonnance",
    description="Enregistre le scan/photo saisi depuis la page Vente",
)
async def upload_prescription_scan(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
):
    if not RBACUtils.has_permission(current_user.role, "seller"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Accès réservé aux vendeurs et supérieurs",
        )

    allowed = {".jpg", ".jpeg", ".png", ".webp", ".pdf"}
    extension = Path(file.filename or "").suffix.lower()
    if extension not in allowed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Format accepté : JPG, PNG, WEBP ou PDF",
        )

    content = await file.read()
    if len(content) > settings.max_upload_size:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Le fichier dépasse la taille maximale autorisée",
        )

    base_dir = (
        "/app/uploads/prescriptions"
        if os.path.isdir("/app/uploads")
        else os.path.join(os.getcwd(), "uploads", "prescriptions")
    )
    os.makedirs(base_dir, exist_ok=True)
    filename = f"{uuid4().hex}{extension}"
    with open(os.path.join(base_dir, filename), "wb") as destination:
        destination.write(content)

    return {"path": f"/uploads/prescriptions/{filename}", "filename": filename}


@router.post(
    "/reconcile-payment",
    response_model=OfflinePaymentReconcileResponse,
    summary="Réconcilier un encaissement validé hors ligne",
    description=(
        "Rejoue un paiement local avec une référence idempotente. "
        "Un rejeu renvoie le résultat initial sans réencaisser la vente."
    ),
)
async def reconcile_offline_payment(
    payload: OfflinePaymentReconcileRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> OfflinePaymentReconcileResponse:
    """Valide côté serveur un encaissement effectué sans réseau."""
    if not RBACUtils.has_permission(current_user.role, "cashier"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only cashier or admin users can reconcile offline payments",
        )

    local_reference = payload.local_reference.strip()
    existing_query = select(OfflineSalePayment).where(
        OfflineSalePayment.local_reference == local_reference
    )

    existing = (await db.execute(existing_query)).scalar_one_or_none()
    if existing:
        saved = existing.response_dict()
        return OfflinePaymentReconcileResponse(
            success=bool(saved.get("success", True)),
            already_reconciled=True,
            local_reference=local_reference,
            sale_id=existing.sale_id,
            sale_number=saved.get("sale_number"),
            payment_date=saved.get("payment_date"),
            cash_session_id=saved.get("cash_session_id"),
            error=saved.get("error"),
        )

    payment = await SaleService.validate_payment(
        sale_id=payload.sale_id,
        payment_method=payload.payment_method,
        payment_reference=local_reference,
        db=db,
        current_user=current_user,
    )

    if not payment.success:
        return OfflinePaymentReconcileResponse(
            success=False,
            already_reconciled=False,
            local_reference=local_reference,
            sale_id=payload.sale_id,
            error=payment.error,
        )

    record = OfflineSalePayment(
        local_reference=local_reference,
        sale_id=payload.sale_id,
        payment_method=payload.payment_method,
        status="reconciled",
        local_payload=OfflineSalePayment.dumps(payload.model_dump(mode="json")),
        response_payload=OfflineSalePayment.dumps(payment.model_dump(mode="json")),
        reconciled_at=datetime.now(timezone.utc),
    )
    db.add(record)

    try:
        await db.flush()
    except IntegrityError:
        # Concurrence : une autre requête a gagné avec la même référence.
        await db.rollback()
        existing = (await db.execute(existing_query)).scalar_one_or_none()
        if existing:
            saved = existing.response_dict()
            return OfflinePaymentReconcileResponse(
                success=bool(saved.get("success", True)),
                already_reconciled=True,
                local_reference=local_reference,
                sale_id=existing.sale_id,
                sale_number=saved.get("sale_number"),
                payment_date=saved.get("payment_date"),
                cash_session_id=saved.get("cash_session_id"),
                error=saved.get("error"),
            )
        raise

    return OfflinePaymentReconcileResponse(
        success=True,
        already_reconciled=False,
        local_reference=local_reference,
        sale_id=payment.sale_id,
        sale_number=payment.sale_number,
        payment_date=payment.payment_date,
        cash_session_id=payment.cash_session_id,
        error=None,
    )


@router.post(
    "/{sale_id}/pay",
    response_model=SalePaymentResponse,
    summary="Validate payment for a sale",
    description="Validate payment and finalize sale (cashier or admin only)",
)
async def validate_payment(
    sale_id: int,
    payment_data: SalePayment,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> SalePaymentResponse:
    """Validate payment endpoint"""
    # Check permissions
    if not RBACUtils.has_permission(current_user.role, "cashier"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only cashier or admin users can validate payments",
        )

    return await SaleService.validate_payment(
        sale_id=sale_id,
        payment_method=payment_data.payment_method,
        payment_reference=payment_data.payment_reference,
        db=db,
        current_user=current_user,
    )


@router.post(
    "/{sale_id}/cancel",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Cancel a sale",
    description="Cancel a pending sale and restore stock (seller or admin only)",
)
async def cancel_sale(
    sale_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    """Cancel sale endpoint"""
    # Check permissions
    if not RBACUtils.has_permission(current_user.role, "seller"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only seller or admin users can cancel sales",
        )

    success = await SaleService.cancel_sale(
        sale_id=sale_id, db=db, current_user=current_user
    )

    if not success:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to cancel sale (may already be processed)",
        )
