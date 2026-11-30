"""Dépendances partagées par les routeurs du module finance."""

from __future__ import annotations

import os

from fastapi import Depends, HTTPException, status

from ...core.security import get_current_user
from ...models.user import User
from .constants import FINANCE_ROLES
from .services import FinanceError


async def require_finance(current_user: User = Depends(get_current_user)) -> User:
    """Accès réservé aux gérants et administrateurs."""
    if getattr(current_user, "role", None) not in FINANCE_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Accès réservé aux gérants et administrateurs.",
        )
    return current_user


def finance_error_to_http(exc: FinanceError) -> HTTPException:
    return HTTPException(
        status_code=exc.status_code,
        detail={"code": exc.code, "message": exc.message},
    )


def module_enabled() -> bool:
    raw = os.getenv("MODULE_FINANCE_ENABLED")
    if raw is None:
        return True
    return raw.strip().lower() not in {"0", "false", "no", "off", "disabled"}
