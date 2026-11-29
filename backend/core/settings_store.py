"""Stockage JSON partagé des paramètres applicatifs.

Le backend est monté en lecture seule en production : les paramètres sont
écrits dans le volume ``/app/uploads`` (persistant). Ce module est la source
unique utilisée par l'API des réglages et par les intégrations (e-MECeF).
"""

import json
import os
from datetime import datetime
from typing import Any, Dict


def resolve_settings_file() -> str:
    env_path = os.environ.get("SETTINGS_FILE")
    if env_path:
        return env_path
    uploads_dir = "/app/uploads"
    if os.path.isdir(uploads_dir):
        return os.path.join(uploads_dir, "settings.json")
    return os.path.join(os.path.dirname(__file__), "..", "data", "settings.json")


SETTINGS_FILE = resolve_settings_file()


def load_settings() -> Dict[str, Any]:
    if os.path.exists(SETTINGS_FILE):
        try:
            with open(SETTINGS_FILE, "r", encoding="utf-8") as handle:
                return json.load(handle)
        except (json.JSONDecodeError, OSError):
            return {}
    return {}


def save_settings(data: Dict[str, Any]) -> None:
    os.makedirs(os.path.dirname(SETTINGS_FILE), exist_ok=True)
    with open(SETTINGS_FILE, "w", encoding="utf-8") as handle:
        json.dump(
            data,
            handle,
            indent=2,
            ensure_ascii=False,
            default=str,
        )


def touch_settings(data: Dict[str, Any], username: str) -> None:
    """Ajoute les métadonnées de mise à jour puis persiste le fichier."""
    data["updated_at"] = datetime.utcnow().isoformat()
    data["updated_by"] = username
    save_settings(data)
