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

# Rôles autorisés à consulter / manipuler le module.
FINANCE_ROLES = ("admin", "manager")
FINANCE_ADMIN_ROLES = ("admin",)

# Permissions RBAC (seedées pour préparer une activation par rôle).
PERMISSIONS = (
    ("finance.read", "Consulter la gestion financière", "Finance"),
    ("finance.write", "Enregistrer des opérations financières", "Finance"),
    ("finance.admin", "Administrer les paramètres financiers", "Finance"),
)
