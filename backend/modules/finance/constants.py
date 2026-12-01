"""Constantes du module finance.

Les valeurs stockées en base sont volontairement stables (majuscules) : elles
servent de contrat avec l'export comptable et les futurs modules. Les libellés
affichés par l'interface gérant sont traduits côté frontend.
"""

from __future__ import annotations

from decimal import Decimal

MODULE_NAME = "finance"
MODULE_VERSION = "0.1.0"
DEFAULT_CURRENCY = "XOF"
MONEY_QUANT = Decimal("0.01")

# Types de portefeuilles (trésorerie).
WALLET_TYPES = ("CASH", "SAFE", "BANK", "MOBILE_MONEY", "OTHER")

# Types d'opérations du journal interne.
TRANSACTION_TRANSFER = "TRANSFER"
TRANSACTION_ADJUSTMENT = "ADJUSTMENT"
TRANSACTION_OPENING = "OPENING"
TRANSACTION_REVERSAL = "REVERSAL"
TRANSACTION_RECEIVABLE_COLLECTION = "RECEIVABLE_COLLECTION"
TRANSACTION_RECEIVABLE_WRITE_OFF = "RECEIVABLE_WRITE_OFF"
TRANSACTION_EXPENSE = "EXPENSE"
TRANSACTION_SUPPLIER_INVOICE = "SUPPLIER_INVOICE"
TRANSACTION_SUPPLIER_PAYMENT = "SUPPLIER_PAYMENT"
TRANSACTION_SALES_RECEIPT = "SALES_RECEIPT"

# Nature des comptes internes d'une ligne de journal. Seul WALLET porte un
# portefeuille ; les autres natures permettent d'équilibrer la partie double
# sans exposer de comptabilité au gérant.
ACCOUNT_WALLET = "WALLET"
ACCOUNT_EQUITY = "EQUITY"
ACCOUNT_EXPENSE = "EXPENSE"
ACCOUNT_INCOME = "INCOME"
ACCOUNT_RECEIVABLE = "RECEIVABLE"
ACCOUNT_PAYABLE = "PAYABLE"
ACCOUNT_CASH_DIFFERENCE = "CASH_DIFFERENCE"

DIRECTION_IN = "IN"
DIRECTION_OUT = "OUT"

TRANSACTION_POSTED = "POSTED"
TRANSACTION_REVERSED = "REVERSED"

TRANSFER_POSTED = "POSTED"
TRANSFER_CANCELLED = "CANCELLED"

# Compte d'ajustement par défaut (capital d'exploitation / corrections).
DEFAULT_ADJUSTMENT_ACCOUNT = "999000"
DEFAULT_TRANSFER_FEE_ACCOUNT = "627000"
DEFAULT_WRITE_OFF_ACCOUNT = "659000"

# Créances.
RECEIVABLE_TYPES = ("CLIENT", "INSURER", "OTHER")
RECEIVABLE_STATUS_OPEN = "OPEN"
RECEIVABLE_STATUS_PARTIAL = "PARTIAL"
RECEIVABLE_STATUS_PAID = "PAID"
RECEIVABLE_STATUS_CANCELLED = "CANCELLED"
RECEIVABLE_STATUSES = (
    RECEIVABLE_STATUS_OPEN,
    RECEIVABLE_STATUS_PARTIAL,
    RECEIVABLE_STATUS_PAID,
    RECEIVABLE_STATUS_CANCELLED,
)
DEFAULT_RECEIVABLE_ACCOUNTS = {
    "CLIENT": "411000",
    "INSURER": "411100",
    "OTHER": "411900",
}

# Moyens d'encaissement (libellés gérant côté frontend).
PAYMENT_METHODS = ("CASH", "BANK", "MOBILE_MONEY", "CARD", "OTHER", "WRITE_OFF")

# Catégories et dépenses courantes.
CATEGORY_TYPES = ("EXPENSE", "INCOME")
EXPENSE_STATUS_POSTED = "POSTED"
EXPENSE_STATUS_REVERSED = "REVERSED"
EXPENSE_STATUSES = (EXPENSE_STATUS_POSTED, EXPENSE_STATUS_REVERSED)
EXPENSE_PAYMENT_METHODS = ("CASH", "BANK", "MOBILE_MONEY", "CARD", "OTHER")
# Compte générique de charges, surchargeable par catégorie ou par dépense.
DEFAULT_EXPENSE_ACCOUNT = "600000"

# Ventes encaissées par la pharmacie.
# La vente est saisie et validée par le monolithe ; le module finance reçoit
# uniquement des montants finaux (part encaissée, part à crédit, part assureur).
SALE_STATUS_POSTED = "POSTED"
SALE_STATUS_REVERSED = "REVERSED"
SALE_STATUSES = (SALE_STATUS_POSTED, SALE_STATUS_REVERSED)
SALE_SOURCES = ("LIVE", "BACKFILL")
SALE_PAYMENT_METHODS = (
    "CASH",
    "BANK",
    "MOBILE_MONEY",
    "CARD",
    "OTHER",
    "CREDIT",
)
# Compte de produits par défaut. Code générique OHADA, surchargeable plus tard
# par les paramètres du module : il ne s'agit pas d'un modèle fiscal officiel.
DEFAULT_SALES_ACCOUNT = "701000"

# Catégories proposées à la création d'une base (codes comptables vides).
DEFAULT_EXPENSE_CATEGORIES = (
    "Loyer",
    "Électricité et eau",
    "Transport et carburant",
    "Fournitures de bureau",
    "Entretien et réparation",
    "Salaires et primes",
    "Téléphone et internet",
    "Publicité et communication",
    "Frais bancaires",
    "Impôts et taxes",
    "Divers",
)

# Factures fournisseurs.
SUPPLIER_INVOICE_STATUS_OPEN = "OPEN"
SUPPLIER_INVOICE_STATUS_PARTIAL = "PARTIAL"
SUPPLIER_INVOICE_STATUS_PAID = "PAID"
SUPPLIER_INVOICE_STATUS_CANCELLED = "CANCELLED"
SUPPLIER_INVOICE_STATUSES = (
    SUPPLIER_INVOICE_STATUS_OPEN,
    SUPPLIER_INVOICE_STATUS_PARTIAL,
    SUPPLIER_INVOICE_STATUS_PAID,
    SUPPLIER_INVOICE_STATUS_CANCELLED,
)
DEFAULT_PAYABLE_ACCOUNT = "401000"

# Rôles autorisés à consulter / manipuler le module.
FINANCE_ROLES = ("admin", "manager")
FINANCE_ADMIN_ROLES = ("admin",)

# Permissions RBAC (seedées pour préparer une activation par rôle).
PERMISSIONS = (
    ("finance.read", "Consulter la gestion financière", "Finance"),
    ("finance.write", "Enregistrer des opérations financières", "Finance"),
    ("finance.admin", "Administrer les paramètres financiers", "Finance"),
)
