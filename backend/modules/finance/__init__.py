"""Module Gestion Financière & Trésorerie — API publique.

Les autres domaines du monolithe ne doivent importer que ce point d'entrée :
``router`` (contrat HTTP), ``services`` (cas d'usage) et ``schemas``.
"""

from .router import router
from . import models, schemas
from .services import (
    FinanceConflict,
    FinanceError,
    FinanceNotFound,
    FinanceValidation,
    LedgerService,
    TransferService,
    WalletService,
)

__all__ = [
    "router",
    "models",
    "schemas",
    "FinanceError",
    "FinanceConflict",
    "FinanceNotFound",
    "FinanceValidation",
    "LedgerService",
    "TransferService",
    "WalletService",
]
