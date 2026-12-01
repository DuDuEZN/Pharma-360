"""Module Gestion Financière & Trésorerie — API publique.

Les autres domaines du monolithe ne doivent importer que ce point d'entrée :
``router`` (contrat HTTP), ``services`` (cas d'usage) et ``schemas``.
"""

from fastapi import APIRouter

from .router import router as core_router
from .receivables_router import router as receivables_router
from .expenses_router import router as expenses_router
from .sales_router import router as sales_router
from .supplier_invoices_router import router as supplier_invoices_router
from . import models, schemas
from .services import (
    CategoryService,
    ExpenseService,
    FinanceConflict,
    FinanceError,
    FinanceNotFound,
    FinanceValidation,
    LedgerService,
    ReceivableService,
    SalesService,
    SupplierInvoiceService,
    TransferService,
    WalletService,
)

# Agrégateur du module : chaque sous-routeur porte déjà son préfixe /finance.
router = APIRouter()
router.include_router(core_router)
router.include_router(receivables_router)
router.include_router(expenses_router)
router.include_router(sales_router)
router.include_router(supplier_invoices_router)

__all__ = [
    "router",
    "models",
    "schemas",
    "CategoryService",
    "ExpenseService",
    "FinanceError",
    "FinanceConflict",
    "FinanceNotFound",
    "FinanceValidation",
    "LedgerService",
    "ReceivableService",
    "SalesService",
    "SupplierInvoiceService",
    "TransferService",
    "WalletService",
]
