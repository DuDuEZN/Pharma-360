"""Registre des modules métier (monolithe modulaire).

Chaque module expose un ``ModuleSpec``. Le registre permet :
- d'activer/désactiver un module par variable d'environnement ;
- de connaître ses dépendances déclaratives ;
- de préparer un futur activation par licence/abonnement.

Aucun import de routeur legacy ici : seuls les modules déjà migrés sont
enregistrés. Les routeurs historiques restent inclus par
``backend.api.v1.routers`` pendant la migration.
"""

import os
from dataclasses import dataclass, field

from fastapi import APIRouter

from .catalog import router as catalog_router
from .cash import router as cash_router
from .customers import router as customers_router
from .emecef import router as emecef_router
from .finance import router as finance_router
from .insurance import router as insurance_router
from .inventory import router as inventory_router
from .orders import router as orders_router
from .preorders import router as preorders_router
from .prescriptions import router as prescriptions_router
from .reports import router as reports_router
from .sales import router as sales_router


@dataclass(frozen=True)
class ModuleSpec:
    """Description d'un bloc métier."""

    name: str
    router: APIRouter
    enabled: bool = True
    depends_on: tuple[str, ...] = field(default_factory=tuple)
    license_feature: str | None = None
    description: str = ""


def _module_flag(name: str, default: bool = True) -> bool:
    """Lit ``MODULE_<NAME>_ENABLED`` (true/false, 1/0, yes/no, on/off)."""
    raw = os.getenv(f"MODULE_{name.upper()}_ENABLED")
    if raw is None:
        return default
    return raw.strip().lower() not in {"0", "false", "no", "off", "disabled"}


MODULES: tuple[ModuleSpec, ...] = (
    ModuleSpec(
        name="catalog",
        router=catalog_router,
        enabled=_module_flag("catalog"),
        depends_on=(),
        license_feature="catalog",
        description="Catalogue produits, catégories et recherche par code-barres.",
    ),
    ModuleSpec(
        name="sales",
        router=sales_router,
        enabled=_module_flag("sales"),
        depends_on=("catalog",),
        license_feature="sales",
        description="Ventes, encaissement, annulation et file d'attente caisse.",
    ),
    ModuleSpec(
        name="emecef",
        router=emecef_router,
        enabled=_module_flag("emecef"),
        depends_on=("sales",),
        license_feature="emecef",
        description="Factures normalisées e-MECeF / code MECeF-DGI et QR fiscal.",
    ),
    ModuleSpec(
        name="insurance",
        router=insurance_router,
        enabled=_module_flag("insurance"),
        depends_on=(),
        license_feature="insurance",
        description="Structures d'assurance et clients assurés (taux de couverture).",
    ),
    ModuleSpec(
        name="prescriptions",
        router=prescriptions_router,
        enabled=_module_flag("prescriptions"),
        depends_on=("sales", "insurance"),
        license_feature="prescriptions",
        description="Ordonnancier : registre, auto-complétion et export.",
    ),
    ModuleSpec(
        name="preorders",
        router=preorders_router,
        enabled=_module_flag("preorders"),
        depends_on=("sales", "catalog"),
        license_feature="preorders",
        description="Précommandes sur stock zéro, réservation et remise au retrait.",
    ),
    ModuleSpec(
        name="cash",
        router=cash_router,
        enabled=_module_flag("cash"),
        depends_on=("sales",),
        license_feature="cash",
        description="Sessions de caisse, encaissement et rapports d'écarts.",
    ),
    ModuleSpec(
        name="customers",
        router=customers_router,
        enabled=_module_flag("customers"),
        depends_on=("sales",),
        license_feature="customers",
        description="Clients, historique d'achats, crédit et statistiques.",
    ),
    ModuleSpec(
        name="finance",
        router=finance_router,
        enabled=_module_flag("finance"),
        depends_on=(),
        license_feature="finance",
        description=(
            "Gestion financière gérant : portefeuilles, créances, dettes, "
            "dépenses, transferts, patrimoine et emprunts."
        ),
    ),
    ModuleSpec(
        name="inventory",
        router=inventory_router,
        enabled=_module_flag("inventory"),
        depends_on=("catalog",),
        license_feature="inventory",
        description="Stock, lots, seuils, péremptions et mouvements de stock.",
    ),
    ModuleSpec(
        name="orders",
        router=orders_router,
        enabled=_module_flag("orders"),
        depends_on=("catalog",),
        license_feature="orders",
        description="Commandes fournisseurs, validation et réception.",
    ),
    ModuleSpec(
        name="reports",
        router=reports_router,
        enabled=_module_flag("reports"),
        depends_on=("catalog", "sales"),
        license_feature="reports",
        description="Rapports de ventes, stock, caisse et génération de fichiers.",
    ),
)


def get_module(name: str) -> ModuleSpec | None:
    return next((module for module in MODULES if module.name == name), None)


def enabled_modules() -> list[ModuleSpec]:
    """Modules actifs dont toutes les dépendances (transitives) sont actives."""
    active = {module.name: module for module in MODULES if module.enabled}

    # Résolution transitive : retirer les modules dont une dépendance manque,
    # jusqu'à stabilisation (ex. catalog off => sales off => customers off).
    changed = True
    while changed:
        changed = False
        for name in list(active):
            if any(dep not in active for dep in active[name].depends_on):
                del active[name]
                changed = True

    return [module for module in MODULES if module.name in active]


__all__ = [
    "ModuleSpec",
    "MODULES",
    "enabled_modules",
    "get_module",
]
