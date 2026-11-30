"""Endpoints HTTP du module Gestion Financière & Trésorerie.

Contrat public : ``/api/v1/finance/*``. Toutes les routes métier sont
réservées aux rôles ``admin`` et ``manager``. Les erreurs des services sont
traduites en ``HTTPException`` au niveau du routeur.
"""

from __future__ import annotations

import os
from datetime import date
from typing import Annotated, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.database import get_db
from ...core.security import get_current_user
from ...models.user import User
from .constants import DEFAULT_CURRENCY, FINANCE_ROLES, MODULE_VERSION
from .schemas import (
    FinanceHealthOut,
    TransferCancelIn,
    TransferCreate,
    TransferListOut,
    TransferOut,
    WalletAdjustmentCreate,
    WalletAdjustmentOut,
    WalletCreate,
    WalletListOut,
    WalletMovementListOut,
    WalletOut,
    WalletUpdate,
)
from .services import (
    FinanceError,
    LedgerService,
    TransferService,
    WalletService,
)

router = APIRouter(prefix="/finance", tags=["finance"])


async def require_finance(
    current_user: User = Depends(get_current_user),
) -> User:
    """Accès réservé aux gérants et administrateurs."""
    if getattr(current_user, "role", None) not in FINANCE_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Accès réservé aux gérants et administrateurs.",
        )
    return current_user


def _http_error(exc: FinanceError) -> HTTPException:
    return HTTPException(
        status_code=exc.status_code,
        detail={"code": exc.code, "message": exc.message},
    )


def _module_enabled() -> bool:
    raw = os.getenv("MODULE_FINANCE_ENABLED")
    if raw is None:
        return True
    return raw.strip().lower() not in {"0", "false", "no", "off", "disabled"}


# --------------------------------------------------------------------- health
@router.get(
    "/health",
    response_model=FinanceHealthOut,
    summary="Santé du module finance",
    description="Vérification légère, sans accès aux données financières.",
)
async def finance_health() -> FinanceHealthOut:
    return FinanceHealthOut(
        version=MODULE_VERSION,
        enabled=_module_enabled(),
        currency=DEFAULT_CURRENCY,
    )


# -------------------------------------------------------------------- wallets
@router.get(
    "/wallets",
    response_model=WalletListOut,
    summary="Lister les portefeuilles",
)
async def list_wallets(
    include_inactive: Annotated[bool, Query()] = False,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_finance),
) -> WalletListOut:
    wallets = await WalletService.list(db, include_inactive=include_inactive)
    total = sum((wallet.current_balance for wallet in wallets), start=0)
    return WalletListOut(
        wallets=[WalletOut.model_validate(wallet) for wallet in wallets],
        total_balance=float(total),
    )


@router.post(
    "/wallets",
    response_model=WalletOut,
    status_code=status.HTTP_201_CREATED,
    summary="Créer un portefeuille",
)
async def create_wallet(
    payload: WalletCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_finance),
) -> WalletOut:
    try:
        wallet = await WalletService.create(db, payload, actor=current_user)
    except FinanceError as exc:
        raise _http_error(exc) from exc
    return WalletOut.model_validate(wallet)


@router.get(
    "/wallets/{wallet_id}",
    response_model=WalletOut,
    summary="Détail d'un portefeuille",
)
async def get_wallet(
    wallet_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_finance),
) -> WalletOut:
    try:
        wallet = await WalletService.get(db, wallet_id)
    except FinanceError as exc:
        raise _http_error(exc) from exc
    return WalletOut.model_validate(wallet)


@router.patch(
    "/wallets/{wallet_id}",
    response_model=WalletOut,
    summary="Modifier un portefeuille",
)
async def update_wallet(
    wallet_id: int,
    payload: WalletUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_finance),
) -> WalletOut:
    try:
        wallet = await WalletService.update(db, wallet_id, payload, actor=current_user)
    except FinanceError as exc:
        raise _http_error(exc) from exc
    return WalletOut.model_validate(wallet)


@router.get(
    "/wallets/{wallet_id}/movements",
    response_model=WalletMovementListOut,
    summary="Journal d'un portefeuille",
)
async def list_wallet_movements(
    wallet_id: int,
    date_from: Annotated[Optional[date], Query(alias="from")] = None,
    date_to: Annotated[Optional[date], Query(alias="to")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_finance),
) -> WalletMovementListOut:
    try:
        wallet = await WalletService.get(db, wallet_id)
        movements, total = await WalletService.movements(
            db,
            wallet_id,
            date_from=date_from,
            date_to=date_to,
            limit=limit,
            offset=offset,
        )
    except FinanceError as exc:
        raise _http_error(exc) from exc
    return WalletMovementListOut(
        movements=movements,
        total=total,
        wallet=WalletOut.model_validate(wallet),
    )


@router.post(
    "/wallets/{wallet_id}/adjustment",
    response_model=WalletAdjustmentOut,
    status_code=status.HTTP_201_CREATED,
    summary="Ajuster manuellement un portefeuille",
    description="Correction motivée, journalisée et idempotente.",
)
async def adjust_wallet(
    wallet_id: int,
    payload: WalletAdjustmentCreate,
    response: Response,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_finance),
) -> WalletAdjustmentOut:
    try:
        transaction, duplicate = await WalletService.adjust(
            db,
            wallet_id,
            amount=payload.amount,
            reason=payload.reason,
            occurred_on=payload.occurred_on,
            actor=current_user,
            idempotency_key=payload.idempotency_key,
        )
        wallet = await WalletService.get(db, wallet_id)
        balance = await LedgerService.wallet_ledger_net(db, wallet_id)
        new_balance = float((wallet.opening_balance + balance))
    except FinanceError as exc:
        raise _http_error(exc) from exc
    if duplicate:
        response.status_code = status.HTTP_200_OK
    return WalletAdjustmentOut(
        wallet_id=wallet_id,
        transaction_id=transaction.id,
        amount=float(payload.amount),
        new_balance=new_balance,
        reason=payload.reason,
        occurred_on=payload.occurred_on,
        duplicate=duplicate,
    )


# ------------------------------------------------------------------ transfers
@router.get(
    "/transfers",
    response_model=TransferListOut,
    summary="Lister les transferts internes",
)
async def list_transfers(
    date_from: Annotated[Optional[date], Query(alias="from")] = None,
    date_to: Annotated[Optional[date], Query(alias="to")] = None,
    wallet_id: Annotated[Optional[int], Query()] = None,
    transfer_status: Annotated[Optional[str], Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_finance),
) -> TransferListOut:
    transfers, total = await TransferService.list(
        db,
        date_from=date_from,
        date_to=date_to,
        wallet_id=wallet_id,
        status=transfer_status,
        limit=limit,
        offset=offset,
    )
    return TransferListOut(
        transfers=[TransferOut(**transfer) for transfer in transfers], total=total
    )


@router.post(
    "/transfers",
    response_model=TransferOut,
    status_code=status.HTTP_201_CREATED,
    summary="Créer un transfert interne",
    description=(
        "Déplace de l'argent entre deux portefeuilles, avec frais optionnels "
        "imputés au portefeuille source. Rejeu idempotent accepté."
    ),
)
async def create_transfer(
    payload: TransferCreate,
    response: Response,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_finance),
) -> TransferOut:
    try:
        transfer, duplicate = await TransferService.create(
            db, payload, actor=current_user
        )
    except FinanceError as exc:
        raise _http_error(exc) from exc

    data = TransferService._to_dict(transfer)
    # Complète les noms de portefeuilles pour l'affichage gérant.
    try:
        data["from_wallet_name"] = (
            await WalletService.get(db, transfer.from_wallet_id)
        ).name
        data["to_wallet_name"] = (
            await WalletService.get(db, transfer.to_wallet_id)
        ).name
    except FinanceError:
        pass
    if duplicate:
        response.status_code = status.HTTP_200_OK
    return TransferOut(**data, duplicate=duplicate)


@router.get(
    "/transfers/{transfer_id}",
    response_model=TransferOut,
    summary="Détail d'un transfert",
)
async def get_transfer(
    transfer_id: int,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_finance),
) -> TransferOut:
    try:
        transfer = await TransferService.get(db, transfer_id)
        data = TransferService._to_dict(transfer)
        data["from_wallet_name"] = (
            await WalletService.get(db, transfer.from_wallet_id)
        ).name
        data["to_wallet_name"] = (
            await WalletService.get(db, transfer.to_wallet_id)
        ).name
    except FinanceError as exc:
        raise _http_error(exc) from exc
    return TransferOut(**data)


@router.post(
    "/transfers/{transfer_id}/cancel",
    response_model=TransferOut,
    summary="Annuler un transfert (contre-passation)",
)
async def cancel_transfer(
    transfer_id: int,
    payload: TransferCancelIn,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_finance),
) -> TransferOut:
    try:
        transfer = await TransferService.cancel(
            db, transfer_id, reason=payload.reason, actor=current_user
        )
        data = TransferService._to_dict(transfer)
        data["from_wallet_name"] = (
            await WalletService.get(db, transfer.from_wallet_id)
        ).name
        data["to_wallet_name"] = (
            await WalletService.get(db, transfer.to_wallet_id)
        ).name
    except FinanceError as exc:
        raise _http_error(exc) from exc
    return TransferOut(**data)
