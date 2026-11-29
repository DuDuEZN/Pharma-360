"""Routes du module Précommandes.

Préfixe : ``/api/v1/preorders``.

Cycle de vie exposé :
    EN_ATTENTE -> DISPONIBLE (produit reçu, à rappeler)
               -> APPELE (client appelé)
               -> LIVRE (retiré)
    EN_ATTENTE / DISPONIBLE / APPELE -> ANNULE
"""

from html import escape
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.database import get_db
from ...core.security import RBACUtils, get_current_user
from ...models.notification import Notification
from ...models.preorder import Preorder
from ...models.user import User
from .schemas import (
    CancelPreorderRequest,
    PreparationResponse,
    PreorderListResponse,
    PreorderResponse,
)
from .service import PreorderService

router = APIRouter(prefix="/preorders", tags=["preorders"])


def _require_seller(user: User) -> None:
    if not RBACUtils.has_permission(user.role, "seller"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Accès réservé aux vendeurs et supérieurs",
        )


def _require_cashier(user: User) -> None:
    if not RBACUtils.has_permission(user.role, "cashier"):
        raise HTTPException(status_code=403, detail="Accès caisse requis")


def _require_preorder_access(user: User) -> None:
    """Vendeur ou caissier : les deux roles suivent le cycle de retrait."""
    if not (
        RBACUtils.has_permission(user.role, "seller")
        or RBACUtils.has_permission(user.role, "cashier")
    ):
        raise HTTPException(
            status_code=403, detail="Accès réservé aux vendeurs et à la caisse"
        )


@router.get("/", response_model=PreorderListResponse)
async def list_preorders(
    status_filter: Optional[str] = Query(None, alias="status"),
    search: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_preorder_access(current_user)
    return await PreorderService.list(
        db,
        status_filter=status_filter,
        search=search,
        page=page,
        page_size=page_size,
    )


@router.get("/preparation", response_model=PreparationResponse)
async def preparation(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_preorder_access(current_user)
    return await PreorderService.preparation(db)


# --- Notifications (déclarées avant /{preorder_id}) --------------------
@router.get("/notifications")
async def list_notifications(
    unread_only: bool = False,
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = select(Notification).order_by(Notification.created_at.desc()).limit(limit)
    if unread_only:
        query = query.where(Notification.is_read.is_(False))
    rows = (await db.execute(query)).scalars().all()
    return [
        {
            "id": n.id,
            "title": n.title,
            "message": n.message,
            "level": n.level,
            "link": n.link,
            "is_read": n.is_read,
            "created_at": n.created_at,
        }
        for n in rows
    ]


@router.post("/notifications/{nid}/read")
async def mark_read(
    nid: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    notification = await db.get(Notification, nid)
    if notification is None:
        raise HTTPException(status_code=404, detail="Notification introuvable")
    notification.is_read = True
    await db.flush()
    return {"ok": True}


@router.get("/lookup/{pickup_code}", response_model=PreorderResponse)
async def lookup(
    pickup_code: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_preorder_access(current_user)
    preorder = await PreorderService.get_by_pickup_code(db, pickup_code)
    if preorder is None:
        raise HTTPException(status_code=404, detail="Code de retrait inconnu")
    return preorder


@router.get("/{preorder_id}/receipt")
async def preorder_receipt(
    preorder_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Second reçu imprimable remis au client lors d'une précommande."""
    _require_preorder_access(current_user)
    from sqlalchemy.orm import selectinload
    preorder = (
        await db.execute(
            select(Preorder)
            .options(selectinload(Preorder.product), selectinload(Preorder.sale))
            .where(Preorder.id == preorder_id)
        )
    ).scalar_one_or_none()
    if preorder is None:
        raise HTTPException(status_code=404, detail="Précommande introuvable")

    created = preorder.created_at.strftime("%d/%m/%Y %H:%M") if preorder.created_at else "-"
    product_name = preorder.product.name if preorder.product is not None else "-"
    sale_number = preorder.sale.sale_number if preorder.sale is not None else "-"
    html = f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<title>Précommande {escape(str(preorder.pickup_code))}</title>
<style>
  body {{ font-family: Arial, sans-serif; margin: 24px; color: #222; }}
  h1 {{ font-size: 18px; margin: 0 0 4px; }}
  .muted {{ color: #666; font-size: 12px; }}
  .card {{ border: 1px solid #ddd; border-radius: 8px; padding: 14px; margin-top: 14px; }}
  table {{ width: 100%; border-collapse: collapse; margin-top: 12px; }}
  th, td {{ border: 1px solid #ccc; padding: 8px; font-size: 12px; }}
  th {{ background: #f2f2f2; text-align: left; }}
  .noprint {{ margin-bottom: 12px; }}
  @media print {{ .noprint {{ display: none; }} body {{ margin: 8mm; }} }}
</style>
</head>
<body>
  <div class="noprint"><button onclick="window.print()">Imprimer</button></div>
  <h1>Pharma 360</h1>
  <div class="muted">Second reçu — précommande</div>

  <div class="card">
    <p><strong>N° précommande :</strong> {escape(str(preorder.reference))}<br>
    <strong>Code de retrait :</strong> {escape(str(preorder.pickup_code))}<br>
    <strong>Client :</strong> {escape(str(preorder.customer_name))}<br>
    <strong>Téléphone :</strong> {escape(str(preorder.customer_phone))}<br>
    <strong>Date :</strong> {escape(created)}<br>
    <strong>Référence vente :</strong> {escape(str(sale_number))}</p>
  </div>

  <table>
    <thead><tr><th>Produit</th><th style="width:90px;text-align:center">Quantité</th></tr></thead>
    <tbody>
      <tr>
        <td>{escape(str(product_name))}</td>
        <td style="text-align:center">{escape(str(preorder.quantity))}</td>
      </tr>
    </tbody>
  </table>

  <p class="muted" style="margin-top:18px">
    Présentez ce reçu et votre code de retrait au comptoir.
  </p>
</body>
</html>"""
    return HTMLResponse(content=html)


@router.get("/{preorder_id}", response_model=PreorderResponse)
async def get_preorder(
    preorder_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_preorder_access(current_user)
    preorder = await PreorderService.get(db, preorder_id)
    if preorder is None:
        raise HTTPException(status_code=404, detail="Précommande introuvable")
    return preorder


@router.post("/{preorder_id}/mark-available", response_model=PreorderResponse)
async def mark_available(
    preorder_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_preorder_access(current_user)
    try:
        preorder = await PreorderService.mark_available(db, preorder_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if preorder is None:
        raise HTTPException(status_code=404, detail="Précommande introuvable")
    return preorder


@router.post("/{preorder_id}/called", response_model=PreorderResponse)
async def mark_called(
    preorder_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_preorder_access(current_user)
    try:
        preorder = await PreorderService.mark_called(
            db, preorder_id, user_id=current_user.id
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if preorder is None:
        raise HTTPException(status_code=404, detail="Précommande introuvable")
    return preorder


@router.post("/{preorder_id}/deliver", response_model=PreorderResponse)
async def deliver(
    preorder_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_preorder_access(current_user)
    try:
        preorder = await PreorderService.deliver(
            db, preorder_id, user_id=current_user.id
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if preorder is None:
        raise HTTPException(status_code=404, detail="Précommande introuvable")
    return preorder


@router.post("/{preorder_id}/cancel", response_model=PreorderResponse)
async def cancel(
    preorder_id: int,
    body: Optional[CancelPreorderRequest] = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_preorder_access(current_user)
    try:
        preorder = await PreorderService.cancel(
            db, preorder_id, reason=body.reason if body else None
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if preorder is None:
        raise HTTPException(status_code=404, detail="Précommande introuvable")
    return preorder
