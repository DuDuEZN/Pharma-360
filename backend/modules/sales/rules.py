"""Règles métier pures de la vente (testables sans base de données).

Cette couche centralise les calculs qui doivent rester identiques côté
backend et côté interface :

- part assurance / part client par ligne, avec verrou ``is_reimbursable`` ;
- TVA par ligne et proratisation de la remise ;
- verrou ordonnance ;
- disponibilité réelle d'un lot (physique - réservé).

Aucune dépendance à SQLAlchemy ni à FastAPI : uniquement des valeurs.
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Iterable, Mapping, Optional

MONEY = Decimal("0.01")
ZERO = Decimal("0")
HUNDRED = Decimal("100")

PRESCRIPTION_TYPES = ("SIMPLE", "ASSURANCE")


def as_decimal(value) -> Decimal:
    """Convertit une valeur numérique (str, float, Decimal, None) en Decimal."""
    if value is None:
        return ZERO
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def money(value) -> Decimal:
    """Arrondit au centime (arrondi commercial)."""
    return as_decimal(value).quantize(MONEY, rounding=ROUND_HALF_UP)


def normalize_rate(rate) -> Decimal:
    """Borne un taux de couverture dans l'intervalle 0–100 %."""
    value = as_decimal(rate)
    if value <= ZERO:
        return ZERO
    if value >= HUNDRED:
        return HUNDRED
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def amount_due(is_insurance_sale: bool, total, patient_amount) -> Decimal:
    """Montant réellement dû par le client à la caisse.

    Pour une vente assurance, ``total`` reste le total de la facture adressée
    à l'assureur : la caisse n'encaisse que ``patient_amount``. Pour une vente
    normale, le montant dû est le total de la facture.
    """
    if is_insurance_sale:
        return money(patient_amount)
    return money(total)


def unit_sale_price(product_price, batch_price=None) -> Decimal:
    """Prix unitaire de vente d'un produit, stocké ou précommandé.

    Une précommande se facture au même prix que le produit vendu depuis le
    stock : le prix du lot est prioritaire lorsqu'il est renseigné, sinon on
    retombe sur le prix catalogue du produit. Un lot à 0 (non renseigné) ne
    doit jamais faire descendre le prix de la ligne à zéro.
    """
    candidate = as_decimal(batch_price)
    if candidate > ZERO:
        return money(candidate)
    return money(as_decimal(product_price))


def category_is_covered(
    category_id,
    covered_category_ids=None,
    uncovered_category_ids=None,
) -> bool:
    """Vrai si la catégorie du produit est couverte par l'assuré.

    ``covered_category_ids=None`` signifie « pas de filtre de catégorie »
    (vente normale ou assuré sans restriction explicite). Les nouvelles fiches
    clients utilisent ``uncovered_category_ids`` : seules les catégories
    exclues sont alors non remboursées, y compris lorsque toutes le sont.
    """
    if uncovered_category_ids is not None:
        try:
            excluded = {int(value) for value in uncovered_category_ids}
        except (TypeError, ValueError):
            return False
        if category_id is None:
            return not excluded
        try:
            return int(category_id) not in excluded
        except (TypeError, ValueError):
            return False
    if covered_category_ids is None:
        return True
    if category_id is None:
        return False
    try:
        allowed = {int(value) for value in covered_category_ids}
    except (TypeError, ValueError):
        return False
    # Une liste vide signifie « aucune restriction renseignée » sur la fiche
    # client : toutes les catégories restent remboursables.
    if not allowed:
        return True
    try:
        return int(category_id) in allowed
    except (TypeError, ValueError):
        return False


def effective_insurance_rate(
    *,
    is_reimbursable: bool = True,
    insurance_mode: bool = False,
    coverage_rate=0,
    category_covered: Optional[bool] = None,
) -> Decimal:
    """Taux réellement appliqué à une ligne.

    Le mode assurance, l'éligibilité produit et la catégorie couverte par
    l'assuré sont tous nécessaires. Un produit non éligible ou hors catégorie
    est forcé à 0 %, même si le client bénéficie d'un taux élevé.
    """
    if not insurance_mode or not is_reimbursable:
        return ZERO
    if category_covered is False:
        return ZERO
    return normalize_rate(coverage_rate)


@dataclass(frozen=True)
class LinePricing:
    """Résultat du calcul d'une ligne de panier."""

    subtotal: Decimal
    tax_rate: Decimal
    tax_amount: Decimal
    total: Decimal
    insurance_rate: Decimal
    insurance_amount: Decimal
    patient_amount: Decimal
    is_reimbursable: bool
    category_covered: bool = True


def price_line(
    *,
    unit_price,
    quantity,
    tax_rate=0,
    apply_tax: bool = True,
    is_reimbursable: bool = True,
    insurance_mode: bool = False,
    coverage_rate=0,
    category_covered: Optional[bool] = None,
    category_id=None,
    covered_category_ids=None,
    uncovered_category_ids=None,
) -> LinePricing:
    """Calcule une ligne : sous-total, TVA, total, part assurance et part client.

    Le taux de couverture s'applique au total TTC de la ligne (TVA incluse).
    Le client supporte le solde : ``patient = total TTC - assurance``, soit
    20 % du TTC pour une couverture de 80 %.
    """
    qty = int(quantity or 0)
    subtotal = money(as_decimal(unit_price) * qty)
    line_tax_rate = normalize_rate(tax_rate) if apply_tax else ZERO
    tax_amount = money(subtotal * line_tax_rate / HUNDRED)
    total = money(subtotal + tax_amount)

    covered = (
        bool(category_covered)
        if category_covered is not None
        else category_is_covered(
            category_id, covered_category_ids, uncovered_category_ids
        )
    )
    rate = effective_insurance_rate(
        is_reimbursable=is_reimbursable,
        insurance_mode=insurance_mode,
        coverage_rate=coverage_rate,
        category_covered=covered,
    )
    insurance_amount = money(total * rate / HUNDRED)
    if insurance_amount > total:
        insurance_amount = total
    patient_amount = money(total - insurance_amount)

    return LinePricing(
        subtotal=subtotal,
        tax_rate=line_tax_rate,
        tax_amount=tax_amount,
        total=total,
        insurance_rate=rate,
        insurance_amount=insurance_amount,
        patient_amount=patient_amount,
        is_reimbursable=bool(is_reimbursable),
        category_covered=covered,
    )


@dataclass(frozen=True)
class SaleTotals:
    """Totaux d'une vente après remise."""

    subtotal: Decimal
    discount: Decimal
    tax_amount: Decimal
    total: Decimal
    insurance_amount: Decimal
    patient_amount: Decimal
    ratio: Decimal


def aggregate_sale(pricings: Iterable[LinePricing], discount=0) -> SaleTotals:
    """Agrège les lignes et proratise remise, TVA et part assurance.

    La remise est répartie proportionnellement sur le sous-total. La part
    assurance suit la même proratisation afin de ne jamais dépasser le total.
    """
    lines = list(pricings)
    gross_subtotal = money(sum((line.subtotal for line in lines), ZERO))
    gross_tax = money(sum((line.tax_amount for line in lines), ZERO))
    gross_insurance = money(sum((line.insurance_amount for line in lines), ZERO))

    discount_amount = money(discount)
    if discount_amount < ZERO:
        discount_amount = ZERO
    if discount_amount > gross_subtotal:
        discount_amount = gross_subtotal

    ratio = ZERO
    if gross_subtotal > ZERO:
        ratio = (gross_subtotal - discount_amount) / gross_subtotal

    tax_amount = money(gross_tax * ratio)
    total = money(gross_subtotal - discount_amount + tax_amount)
    insurance_amount = money(gross_insurance * ratio)
    if insurance_amount > total:
        insurance_amount = total
    patient_amount = money(total - insurance_amount)

    return SaleTotals(
        subtotal=gross_subtotal,
        discount=discount_amount,
        tax_amount=tax_amount,
        total=total,
        insurance_amount=insurance_amount,
        patient_amount=patient_amount,
        ratio=ratio,
    )


@dataclass(frozen=True)
class ProratedLineAmounts:
    """Montants d'une ligne après proratisation de la remise."""

    subtotal: Decimal
    tax_amount: Decimal
    total: Decimal
    insurance_amount: Decimal
    patient_amount: Decimal


def _line_value(line, name: str) -> Decimal:
    if isinstance(line, Mapping):
        return as_decimal(line.get(name))
    return as_decimal(getattr(line, name, None))


def prorate_line_amounts(
    lines: Iterable, totals: SaleTotals
) -> list[ProratedLineAmounts]:
    """Répartit la remise sur chaque ligne sans perdre les centimes.

    La dernière ligne absorbe l'écart d'arrondi afin que la somme des lignes
    soit exactement égale aux totaux calculés par :func:`aggregate_sale`.
    """
    items = list(lines)
    if not items:
        return []

    ratio = totals.ratio
    targets = (
        ("total", totals.total),
        ("subtotal", money(totals.subtotal - totals.discount)),
        ("tax_amount", totals.tax_amount),
        ("insurance_amount", totals.insurance_amount),
    )
    allocated = {name: ZERO for name, _ in targets}
    prorated: list[ProratedLineAmounts] = []

    for index, line in enumerate(items):
        values: dict[str, Decimal] = {}
        for name, target in targets:
            if index == len(items) - 1:
                value = money(target - allocated[name])
            else:
                value = money(_line_value(line, name) * ratio)
            value = max(ZERO, value)
            if name == "insurance_amount":
                value = min(value, values["total"])
            values[name] = value
            allocated[name] = money(allocated[name] + value)

        prorated.append(
            ProratedLineAmounts(
                subtotal=values["subtotal"],
                tax_amount=values["tax_amount"],
                total=values["total"],
                insurance_amount=values["insurance_amount"],
                patient_amount=money(values["total"] - values["insurance_amount"]),
            )
        )

    return prorated


def requires_prescription(products: Iterable) -> bool:
    """Vrai dès qu'un produit du panier exige une ordonnance."""
    return any(bool(getattr(product, "requires_prescription", False)) for product in products)


def prescription_errors(prescription) -> list[str]:
    """Liste les champs manquants d'une ordonnance (dict ou objet)."""

    def _get(name):
        if prescription is None:
            return None
        if isinstance(prescription, Mapping):
            return prescription.get(name)
        return getattr(prescription, name, None)

    errors: list[str] = []
    if prescription is None:
        return ["Ordonnance obligatoire pour un produit du panier"]

    required = {
        "prescription_type": "type d'ordonnance",
        "prescriber_name": "nom du prescripteur",
        "prescriber_registration": "numéro d'enregistrement du prescripteur",
        "health_structure": "structure sanitaire",
        "patient_name": "nom du patient",
    }
    for field, label in required.items():
        value = _get(field)
        if not (str(value).strip() if value is not None else ""):
            errors.append(f"Ordonnance : {label} requis")

    prescription_type = str(_get("prescription_type") or "").strip().upper()
    if prescription_type and prescription_type not in PRESCRIPTION_TYPES:
        errors.append("Ordonnance : type invalide (SIMPLE ou ASSURANCE)")
    return errors


def available_quantity(batch) -> int:
    """Disponible réel d'un lot : physique - réservé, jamais négatif."""
    if batch is None:
        return 0
    physical = int(getattr(batch, "quantity", 0) or 0)
    reserved = int(getattr(batch, "reserved_quantity", 0) or 0)
    return max(physical - reserved, 0)


def bulk_capacity(batch, units_per_box: int = 1) -> int:
    """Unités de vrac mobilisables sans toucher aux boîtes réservées."""
    if batch is None:
        return 0
    units_per_box = max(int(units_per_box or 1), 1)
    return int(getattr(batch, "bulk_quantity", 0) or 0) + available_quantity(batch) * units_per_box


def can_supply(batch, quantity: int, *, units_per_box: int = 1, bulk: bool = False) -> bool:
    """Vrai si le lot peut fournir la quantité demandée."""
    needed = int(quantity or 0)
    if bulk:
        return bulk_capacity(batch, units_per_box) >= needed
    return available_quantity(batch) >= needed


def boxes_to_open(batch, bulk_quantity: int, units_per_box: int = 1) -> int:
    """Nombre de boîtes à ouvrir pour couvrir un besoin de vrac."""
    units_per_box = max(int(units_per_box or 1), 1)
    missing = int(bulk_quantity or 0) - int(getattr(batch, "bulk_quantity", 0) or 0)
    if missing <= 0:
        return 0
    return -(-missing // units_per_box)


def build_pickup_code(prefix: str = "PK") -> str:
    """Code de retrait lisible (6 caractères sans ambiguïté)."""
    import secrets

    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    suffix = "".join(secrets.choice(alphabet) for _ in range(6))
    return f"{prefix}-{suffix}"


def insurance_mode_enabled(
    *, structure_id: Optional[int], client_id: Optional[int], explicit: bool = False
) -> bool:
    """Le mode assurance est actif si une structure ou un client est fourni."""
    return bool(explicit or structure_id or client_id)
