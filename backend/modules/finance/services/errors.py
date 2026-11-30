"""Erreurs métier du module finance.

Les services ne lèvent jamais ``HTTPException`` : le routeur traduit ces
erreurs en codes HTTP. Cela garde la logique réutilisable par le port interne
``FinancePort`` du monolithe.
"""

from __future__ import annotations


class FinanceError(Exception):
    status_code = 400
    code = "finance_error"

    def __init__(self, message: str, *, code: str | None = None):
        super().__init__(message)
        self.message = message
        if code:
            self.code = code


class FinanceValidation(FinanceError):
    status_code = 422
    code = "finance_validation"


class FinanceNotFound(FinanceError):
    status_code = 404
    code = "finance_not_found"


class FinanceConflict(FinanceError):
    status_code = 409
    code = "finance_conflict"
