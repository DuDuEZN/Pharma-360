"""
Settings API Endpoints for Pharmacie 360 Backend
Provides system settings management (GET/PUT) and backup listing (GET).
Settings are persisted server-side in a JSON file for simplicity.
"""
from datetime import datetime
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse, JSONResponse

from ...core.database import get_db
from ...core.logging import get_logger
from ...core.security import RBACUtils, get_current_user
from ...models.user import User
from ...services.backup_service import (
    BackupError,
    create_backup,
    delete_backup,
    list_backups,
    resolve_backup,
    restore_backup,
)
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/settings", tags=["settings"])
logger = get_logger(__name__)

# Store partagé avec les intégrations (e-MECeF). Le token API ne doit jamais
# être renvoyé en clair au frontend.
from ...core.settings_store import (  # noqa: E402
    SETTINGS_FILE,
    load_settings as _load_settings,
    save_settings as _save_settings,
)

TOKEN_MASK = "••••••••••••"


def _mask_secrets(data: Dict[str, Any]) -> Dict[str, Any]:
    """Copie sécurisée des paramètres pour toute réponse API."""
    safe = dict(data)
    token = safe.get("emecef_api_token")
    if token:
        safe["emecef_api_token"] = TOKEN_MASK
        safe["has_emecef_api_token"] = True
    else:
        safe.pop("emecef_api_token", None)
        safe["has_emecef_api_token"] = False
    return safe


@router.get("")
async def get_settings(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get all system settings."""
    if not RBACUtils.has_permission(current_user.role, "admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin required",
        )
    return _mask_secrets(_load_settings())


def _safe_positive_int(value, default: int, minimum: int, maximum: int) -> int:
    """Normalise une durée saisie dans les paramètres (chaîne ou nombre)."""
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return max(minimum, min(number, maximum))


@router.get("/security")
async def get_client_security_settings(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Paramètres de verrouillage nécessaires au client, sans secret.

    Accessible à tout utilisateur authentifié : l'écran de verrouillage doit
    pouvoir lire la durée d'inactivité même pour un caissier.
    """
    data = _load_settings()
    return {
        "session_lock": data.get("session_lock") is not False,
        "session_timeout": _safe_positive_int(data.get("session_timeout"), 30, 1, 1440),
        "lockout_duration": _safe_positive_int(data.get("lockout_duration"), 15, 1, 1440),
    }


@router.put("")
async def update_settings(
    settings: Dict[str, Any],
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Update system settings."""
    if not RBACUtils.has_permission(current_user.role, "admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin required",
        )
    current = _load_settings()
    # Le nom du logiciel est figé : il ne peut pas être modifié via l'API.
    settings.pop("app_name", None)
    # Un token masqué renvoyé par GET ne doit pas écraser le vrai secret.
    if settings.get("emecef_api_token") == TOKEN_MASK or settings.get("emecef_api_token") is None:
        settings.pop("emecef_api_token", None)
    current.update(settings)
    current["updated_at"] = datetime.utcnow().isoformat()
    current["updated_by"] = current_user.username
    _save_settings(current)
    return {"status": "success", "message": "Paramètres sauvegardés"}


PHARMACY_FIELDS = (
    "pharmacy_name",
    "pharmacy_address",
    "pharmacy_phone",
    "pharmacy_email",
    "pharmacy_license",
    "pharmacy_tax_id",
    "currency",
    "currency_symbol",
    "tax_rate",
)

# Champs en lecture seule exposés au frontend (nom du logiciel inclus).
PHARMACY_READ_FIELDS = PHARMACY_FIELDS + ("app_name",)


@router.get("/pharmacy")
async def get_pharmacy_settings(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Informations d'affichage de la pharmacie (tickets, factures, étiquettes).

    Accessible à tous les utilisateurs authentifiés : ces données ne sont pas
    sensibles et doivent être disponibles pour l'impression côté caisse.
    """
    data = _load_settings()
    return {field: data.get(field, "") for field in PHARMACY_READ_FIELDS}


@router.put("/pharmacy")
async def update_pharmacy_settings(
    payload: Dict[str, Any],
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Met à jour les informations de la pharmacie (admin et gestionnaire)."""
    if not RBACUtils.has_permission(current_user.role, "manager"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Manager or admin required",
        )
    current = _load_settings()
    current.update({k: v for k, v in payload.items() if k in PHARMACY_FIELDS})
    current["updated_at"] = datetime.utcnow().isoformat()
    current["updated_by"] = current_user.username
    _save_settings(current)
    return {
        "status": "success",
        "message": "Informations de la pharmacie sauvegardées",
        "pharmacy": {field: current.get(field, "") for field in PHARMACY_READ_FIELDS},
    }


@router.get("/backups")
async def list_backups_endpoint(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List available database backups."""
    if not RBACUtils.has_permission(current_user.role, "admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin required",
        )
    return {"backups": list_backups()}


@router.post("/backup", status_code=status.HTTP_201_CREATED)
async def create_backup_endpoint(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Crée une sauvegarde complète de la base de données."""
    if not RBACUtils.has_permission(current_user.role, "admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin required",
        )
    try:
        entry = await create_backup()
    except BackupError as exc:
        logger.error("Backup creation failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        )
    return {"status": "success", "backup": entry, "message": "Sauvegarde créée"}


@router.get("/backups/{backup_id}/download")
async def download_backup_endpoint(
    backup_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Télécharge une sauvegarde."""
    if not RBACUtils.has_permission(current_user.role, "admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin required",
        )
    path = resolve_backup(backup_id)
    if not path:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Sauvegarde introuvable"
        )
    return FileResponse(
        path, media_type="application/octet-stream", filename=path.name
    )


@router.delete("/backups/{backup_id}")
async def delete_backup_endpoint(
    backup_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Supprime une sauvegarde."""
    if not RBACUtils.has_permission(current_user.role, "admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin required",
        )
    if not delete_backup(backup_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Sauvegarde introuvable"
        )
    return {"status": "success", "message": "Sauvegarde supprimée"}


@router.post("/restore/{backup_id}")
async def restore_backup_endpoint(
    backup_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Restaure une sauvegarde (administrateur uniquement)."""
    if not RBACUtils.has_permission(current_user.role, "admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin required",
        )
    try:
        await restore_backup(backup_id)
    except BackupError as exc:
        logger.error("Backup restore failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        )
    return {"status": "success", "message": "Sauvegarde restaurée"}
