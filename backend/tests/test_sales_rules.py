"""Tests des règles métier pures de la vente."""

from decimal import Decimal

from backend.modules.sales import rules
from backend.modules.sales.schemas import SaleResponse


def test_amount_due_insurance_sale_is_patient_share():
    """La caisse n'encaisse que la part client d'une vente assurée."""
    assert rules.amount_due(True, "2239.64", "721.24") == Decimal("721.24")


def test_amount_due_standard_sale_is_full_total():
    """Une vente normale reste encaissée à son total TTC."""
    assert rules.amount_due(False, "2239.64", "0") == Decimal("2239.64")


def test_sale_response_exposes_amount_due():
    """Le montant à encaisser est exposé par l'API, sans changer le total facture."""
    response = SaleResponse.model_validate({
        "id": 1,
        "user_id": 1,
        "status": "paid",
        "subtotal": "100.00",
        "tax_amount": "0",
        "discount": "0",
        "total": "100.00",
        "is_insurance_sale": True,
        "insurance_rate": "80",
        "insurance_amount": "80.00",
        "patient_amount": "20.00",
        "customer_name": "Afiwa Dossou",
        "user_name": "vendeur",
        "is_pending": False,
        "is_paid": True,
        "is_cancelled": False,
        "is_refunded": False,
        "item_count": 1,
        "total_items": 1,
        "created_at": "2026-01-01T00:00:00",
        "updated_at": "2026-01-01T00:00:00",
    })
    assert response.total == Decimal("100.00")
    assert response.amount_due == Decimal("20.00")
    assert response.model_dump()["amount_due"] == Decimal("20.00")


def test_preorder_uses_stock_selling_price():
    """Une précommande est facturée au prix du lot vendu en stock."""
    assert rules.unit_sale_price("12.50", "14.00") == Decimal("14.00")


def test_preorder_falls_back_to_catalog_price():
    """Sans lot renseigné (ou lot à 0), on reprend le prix catalogue."""
    assert rules.unit_sale_price("12.50", None) == Decimal("12.50")
    assert rules.unit_sale_price("12.50", 0) == Decimal("12.50")


def test_price_line_no_insurance():
    result = rules.price_line(
        unit_price="10.00", quantity=2, tax_rate=18, apply_tax=True
    )
    assert result.subtotal == Decimal("20.00")
    assert result.tax_amount == Decimal("3.60")
    assert result.total == Decimal("23.60")
    assert result.insurance_amount == Decimal("0.00")
    assert result.patient_amount == Decimal("23.60")


def test_price_line_non_reimbursable_forced_zero():
    result = rules.price_line(
        unit_price="10.00",
        quantity=1,
        tax_rate=0,
        is_reimbursable=False,
        insurance_mode=True,
        coverage_rate=80,
    )
    assert result.insurance_rate == Decimal("0.00")
    assert result.insurance_amount == Decimal("0.00")
    assert result.patient_amount == result.total


def test_price_line_insurance_mode_active():
    result = rules.price_line(
        unit_price="10.00",
        quantity=1,
        tax_rate=0,
        is_reimbursable=True,
        insurance_mode=True,
        coverage_rate=80,
    )
    assert result.insurance_rate == Decimal("80.00")
    assert result.insurance_amount == Decimal("8.00")
    assert result.patient_amount == Decimal("2.00")


def test_insurance_coverage_applies_to_tax_included_total():
    """80 % de couverture = 80 % du TTC à l'assureur, 20 % au client."""
    result = rules.price_line(
        unit_price="150.00",
        quantity=3,
        tax_rate=18,
        apply_tax=True,
        is_reimbursable=True,
        insurance_mode=True,
        coverage_rate=80,
    )
    assert result.subtotal == Decimal("450.00")
    assert result.tax_amount == Decimal("81.00")
    assert result.total == Decimal("531.00")
    assert result.insurance_amount == Decimal("424.80")
    assert result.patient_amount == Decimal("106.20")


def test_effective_rate_clamped():
    assert rules.normalize_rate(150) == Decimal("100.00")
    assert rules.normalize_rate(-5) == Decimal("0.00")


def test_aggregate_sale_prorates_discount_and_insurance():
    p1 = rules.price_line(
        unit_price="10.00", quantity=1, tax_rate=0, is_reimbursable=True,
        insurance_mode=True, coverage_rate=50,
    )
    p2 = rules.price_line(
        unit_price="10.00", quantity=1, tax_rate=0, is_reimbursable=True,
        insurance_mode=True, coverage_rate=50,
    )
    totals = rules.aggregate_sale([p1, p2], discount=4)
    assert totals.subtotal == Decimal("20.00")
    assert totals.discount == Decimal("4.00")
    assert totals.total == Decimal("16.00")
    assert totals.insurance_amount == Decimal("8.00")
    assert totals.patient_amount == Decimal("8.00")


def test_prorated_lines_match_sale_totals():
    p1 = rules.price_line(
        unit_price="10.33", quantity=1, tax_rate=0, is_reimbursable=True,
        insurance_mode=True, coverage_rate=50,
    )
    p2 = rules.price_line(
        unit_price="10.33", quantity=1, tax_rate=0, is_reimbursable=True,
        insurance_mode=True, coverage_rate=50,
    )
    totals = rules.aggregate_sale([p1, p2], discount=5)
    lines = rules.prorate_line_amounts([p1, p2], totals)

    assert sum((line.total for line in lines), Decimal("0")) == totals.total
    assert (
        sum((line.insurance_amount for line in lines), Decimal("0"))
        == totals.insurance_amount
    )
    assert (
        sum((line.patient_amount for line in lines), Decimal("0"))
        == totals.patient_amount
    )


def test_category_coverage_restricts_insurance():
    covered = rules.price_line(
        unit_price="10.00",
        quantity=1,
        tax_rate=0,
        insurance_mode=True,
        coverage_rate=80,
        category_id=3,
        covered_category_ids=[3, 5],
    )
    assert covered.category_covered is True
    assert covered.insurance_amount == Decimal("8.00")

    excluded = rules.price_line(
        unit_price="10.00",
        quantity=1,
        tax_rate=0,
        insurance_mode=True,
        coverage_rate=80,
        category_id=9,
        covered_category_ids=[3, 5],
    )
    assert excluded.category_covered is False
    assert excluded.insurance_rate == Decimal("0.00")
    assert excluded.insurance_amount == Decimal("0.00")
    assert excluded.patient_amount == excluded.total


def test_product_without_category_not_reimbursed():
    result = rules.price_line(
        unit_price="10.00",
        quantity=1,
        insurance_mode=True,
        coverage_rate=100,
        category_id=None,
        covered_category_ids=[1],
    )
    assert result.category_covered is False
    assert result.insurance_amount == Decimal("0.00")


def test_no_category_filter_reimburses_all():
    result = rules.price_line(
        unit_price="10.00",
        quantity=1,
        insurance_mode=True,
        coverage_rate=50,
        category_id=None,
        covered_category_ids=None,
    )
    assert result.category_covered is True
    assert result.insurance_amount == Decimal("5.00")


def test_empty_category_list_means_no_restriction():
    result = rules.price_line(
        unit_price="10.00",
        quantity=1,
        insurance_mode=True,
        coverage_rate=50,
        category_id=7,
        covered_category_ids=[],
    )
    assert result.category_covered is True
    assert result.insurance_amount == Decimal("5.00")


def test_uncovered_categories_are_excluded():
    covered = rules.price_line(
        unit_price="10.00",
        quantity=1,
        insurance_mode=True,
        coverage_rate=80,
        category_id=3,
        uncovered_category_ids=[9],
    )
    assert covered.category_covered is True
    assert covered.insurance_amount == Decimal("8.00")

    excluded = rules.price_line(
        unit_price="10.00",
        quantity=1,
        insurance_mode=True,
        coverage_rate=80,
        category_id=9,
        uncovered_category_ids=[9],
    )
    assert excluded.category_covered is False
    assert excluded.insurance_amount == Decimal("0.00")
    assert excluded.patient_amount == excluded.total


def test_all_uncovered_categories_stay_excluded():
    result = rules.price_line(
        unit_price="10.00",
        quantity=1,
        insurance_mode=True,
        coverage_rate=80,
        category_id=7,
        uncovered_category_ids=[1, 7],
    )
    assert result.category_covered is False
    assert result.insurance_amount == Decimal("0.00")


def test_prescription_required_only_if_product_requires():
    class P:
        requires_prescription = False

    class Q:
        requires_prescription = True

    assert rules.requires_prescription([P()]) is False
    assert rules.requires_prescription([P(), Q()]) is True


def test_prescription_errors_missing():
    errors = rules.prescription_errors(None)
    assert errors
    errors = rules.prescription_errors(
        {"prescription_type": "SIMPLE", "prescriber_name": "Dr X"}
    )
    assert len(errors) >= 3


def test_prescription_errors_valid():
    rx = {
        "prescription_type": "SIMPLE",
        "prescriber_name": "Dr X",
        "prescriber_registration": "123",
        "health_structure": "Hopital",
        "patient_name": "Patient",
    }
    assert rules.prescription_errors(rx) == []


def test_available_quantity_never_negative():
    class B:
        quantity = 5
        reserved_quantity = 7

    assert rules.available_quantity(B()) == 0


def test_pickup_code_format():
    code = rules.build_pickup_code()
    assert code.startswith("PK-")
    assert len(code) == 9


def test_insurance_mode_enabled():
    assert rules.insurance_mode_enabled(structure_id=None, client_id=None) is False
    assert rules.insurance_mode_enabled(structure_id=1, client_id=None) is True
    assert rules.insurance_mode_enabled(structure_id=None, client_id=None, explicit=True) is True


def test_bulk_capacity():
    class B:
        quantity = 2
        reserved_quantity = 1
        bulk_quantity = 3

    assert rules.bulk_capacity(B(), 4) == 3 + 1 * 4
    assert rules.can_supply(B(), 5, units_per_box=4, bulk=True) is True
    assert rules.can_supply(B(), 8, units_per_box=4, bulk=True) is False
