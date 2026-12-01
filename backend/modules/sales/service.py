"""
Sale Service for Pharmacie 360 Backend
Handles sale creation, FEFO batch selection, and sale processing
"""

from datetime import datetime, timezone
from typing import Optional
from uuid import uuid4

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ...models.batch import Batch
from ...models.cash_session import CashSession
from ...models.category import Category
from ...models.customer import Customer
from ...models.insurance import InsuranceClient, InsuranceStructure
from ...models.movement import Movement
from ...models.preorder import Preorder
from ...models.patient import Employer, Patient
from ...models.prescription import Prescription
from ...models.product import Product
from ...models.sale import Sale
from ...models.sale_item import SaleItem
from ...models.user import User
from . import rules
from .schemas import (
    PreorderInfo,
    QueueItem,
    QuoteLine,
    QuoteResponse,
    SaleCreate,
    SaleQuoteRequest,
    SaleDetailResponse,
    SaleListResponse,
    SalePaymentResponse,
    SaleResponse,
    SaleValidationResponse,
)
from .catalog import catalog


async def _generate_prescription_number(db: AsyncSession) -> str:
    """Numéro d'ordonnance unique (horodatage + suffixe si collision)."""
    base = f"ORD-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    candidate = base
    suffix = 1
    while (
        await db.execute(
            select(Prescription.id).where(
                Prescription.prescription_number == candidate
            )
        )
    ).scalar_one_or_none() is not None:
        suffix += 1
        candidate = f"{base}-{suffix}"
    return candidate


async def _generate_pickup_code(db: AsyncSession) -> str:
    """Code de retrait unique et lisible."""
    for _ in range(25):
        candidate = rules.build_pickup_code()
        exists = (
            await db.execute(
                select(Preorder.id).where(Preorder.pickup_code == candidate)
            )
        ).scalar_one_or_none()
        if exists is None:
            return candidate
    return f"PK-{uuid4().hex[:8].upper()}"


async def _insurance_category_filters(
    db: AsyncSession, customer: Customer | None
):
    """Résout les filtres de catégories d'une vente assurée.

    Retourne ``(couvertes, non_couvertes, snapshot_couvert, snapshot_non_couvert)``.
    Les fiches historiques conservent leur logique « catégories couvertes ».
    """
    if customer is None:
        return None, None, None, None

    def as_csv(values) -> str:
        return ",".join(str(value) for value in sorted(set(values)))

    if customer.uncovered_categories_configured:
        uncovered = set(customer.uncovered_category_ids)
        all_ids = set((await db.execute(select(Category.id))).scalars().all())
        covered = all_ids - uncovered
        return covered, uncovered, as_csv(covered), as_csv(uncovered)

    covered_ids = list(customer.covered_category_ids or [])
    covered = set(covered_ids) if covered_ids else None
    return covered, None, (as_csv(covered_ids) if covered_ids else None), None


class SaleService:
    """Service for handling sale operations"""

    @staticmethod
    async def _preorder_unit_price(
        db: AsyncSession, product: Product, batch_id: Optional[int] = None
    ) -> float:
        """Prix d'une précommande, aligné sur le prix de vente en stock.

        Le lot fourni par la caisse est prioritaire ; à défaut, on reprend le
        dernier lot connu du produit, puis son prix catalogue. Le prix envoyé
        par le client n'est jamais utilisé comme source de vérité.
        """
        batch = None
        if batch_id:
            candidate = await db.get(Batch, batch_id)
            if candidate is not None and candidate.product_id == product.id:
                batch = candidate
        if batch is None:
            batch = (
                await db.execute(
                    select(Batch)
                    .where(Batch.product_id == product.id)
                    .order_by(Batch.created_at.desc(), Batch.id.desc())
                    .limit(1)
                )
            ).scalar_one_or_none()
        batch_price = batch.selling_price if batch is not None else None
        return float(rules.unit_sale_price(product.price, batch_price))

    @staticmethod
    async def create_sale(
        sale_data: SaleCreate, db: AsyncSession, current_user: User
    ) -> SaleValidationResponse:
        """
        Create a new sale with FEFO batch selection

        Workflow:
        1. Validate all items have valid batches
        2. Check stock availability
        3. Reserve stock (temporarily)
        4. Create sale record
        5. Create sale items
        6. Create movement records
        """
        # Validate items and select FEFO batches
        validated_items = []
        errors = []
        role = getattr(current_user, "role", None)
        if getattr(sale_data, "is_credit", False) and role not in ("manager", "admin"):
            return SaleValidationResponse(
                success=False,
                errors=["La vente a credit est reservee au gestionnaire"],
            )
        # Une précommande engage le stock futur : réservé au gestionnaire.
        wants_preorder = bool(sale_data.allow_preorder) or any(
            bool(getattr(item, "is_preorder", False)) for item in sale_data.items
        )
        if wants_preorder and role not in ("manager", "admin"):
            return SaleValidationResponse(
                success=False,
                errors=[
                    "La précommande sur stock insuffisant est réservée au gestionnaire"
                ],
            )
        warnings: list[str] = []
        # Quantités de vrac déjà demandées par les autres lignes du panier,
        # pour ne pas survendre un même lot sur plusieurs lignes.
        bulk_requests: dict[int, int] = {}
        products_by_id: dict[int, Product] = {}
        requires_prescription = False
        has_preorder = False

        # ------------------------------------------------------------------
        # Assurance : structure + client (existant ou créé à la volée)
        # ------------------------------------------------------------------
        rate_explicit = (
            "insurance_rate" in getattr(sale_data, "model_fields_set", set())
            and bool(sale_data.insurance_rate)
        )
        insurance_mode = rules.insurance_mode_enabled(
            structure_id=sale_data.insurance_structure_id,
            client_id=sale_data.insurance_client_id,
            explicit=bool(sale_data.is_insurance_sale),
        )
        if sale_data.insurance_client is not None:
            insurance_mode = True

        insurance_structure = None
        insurance_client = None
        insured_customer = None
        coverage_rate = rules.normalize_rate(sale_data.insurance_rate or 0)

        # L'assuré est un client avec la case « Assuré » cochée : la vente
        # sélectionne ce client, jamais une entité séparée.
        if insurance_mode and sale_data.customer_id:
            insured_customer = (
                await db.execute(
                    select(Customer)
                    .options(selectinload(Customer.covered_categories))
                    .where(Customer.id == sale_data.customer_id)
                )
            ).scalar_one_or_none()
            if insured_customer is None or not insured_customer.is_insured:
                errors.append("Le client sélectionné n'est pas un client assuré")
            else:
                if not sale_data.insurance_structure_id:
                    sale_data.insurance_structure_id = (
                        insured_customer.insurance_structure_id
                    )
                if not rate_explicit and insured_customer.coverage_rate is not None:
                    coverage_rate = rules.normalize_rate(
                        insured_customer.coverage_rate
                    )

        if sale_data.insurance_structure_id:
            insurance_structure = await db.get(
                InsuranceStructure, sale_data.insurance_structure_id
            )
            if not insurance_structure:
                errors.append("Structure d'assurance introuvable")

        if sale_data.insurance_client_id:
            insurance_client = await db.get(
                InsuranceClient, sale_data.insurance_client_id
            )
            if not insurance_client:
                errors.append("Client assuré introuvable")
        elif sale_data.insurance_client is not None:
            inline = sale_data.insurance_client
            structure_id = inline.structure_id or sale_data.insurance_structure_id
            if not structure_id:
                errors.append(
                    "Structure d'assurance requise pour le client assuré"
                )
            else:
                insurance_structure = insurance_structure or await db.get(
                    InsuranceStructure, structure_id
                )
                if not insurance_structure:
                    errors.append("Structure d'assurance introuvable")
                else:
                    insurance_client = InsuranceClient(
                        structure_id=insurance_structure.id,
                        customer_id=sale_data.customer_id,
                        name=inline.name.strip(),
                        phone=(inline.phone or "").strip() or None,
                        policy_number=(inline.policy_number or "").strip() or None,
                        coverage_rate=rules.normalize_rate(inline.coverage_rate),
                        is_active=True,
                    )
                    db.add(insurance_client)
                    await db.flush()

        if insurance_client is not None:
            if insurance_structure is None:
                insurance_structure = await db.get(
                    InsuranceStructure, insurance_client.structure_id
                )
            if not rate_explicit:
                coverage_rate = rules.normalize_rate(insurance_client.coverage_rate)

        if insurance_mode and insurance_structure is None:
            errors.append(
                "Structure d'assurance requise pour une vente en mode assurance"
            )
        coverage_rate = rules.normalize_rate(coverage_rate)
        # Le taux de la vente est toujours celui de l'assuré sélectionné :
        # ni le taux par défaut de la structure, ni un taux saisi à la caisse
        # ne peuvent le remplacer.
        if insured_customer is not None:
            coverage_rate = rules.normalize_rate(
                insured_customer.coverage_rate or 0
            )

        # Données d'assurance figées sur la vente. Une modification future de
        # la fiche client ne doit pas toucher aux ventes/factures passées.
        insured_snapshot = {
            "insured_customer_id": insured_customer.id if insured_customer else None,
            "insured_customer_name": insured_customer.name if insured_customer else None,
            "insurer_snapshot": insurance_structure.name if insurance_structure else None,
            "employer_snapshot": None,
            "policy_number_snapshot": (
                insured_customer.policy_number if insured_customer else None
            ),
            "member_number_snapshot": (
                insured_customer.member_number if insured_customer else None
            ),
            "covered_categories_snapshot": None,
            "uncovered_categories_snapshot": None,
        }
        covered_category_ids: Optional[set[int]] = None
        uncovered_category_ids: Optional[set[int]] = None
        if insured_customer is not None:
            (
                covered_category_ids,
                uncovered_category_ids,
                covered_snapshot,
                uncovered_snapshot,
            ) = await _insurance_category_filters(db, insured_customer)
            insured_snapshot["covered_categories_snapshot"] = covered_snapshot
            insured_snapshot["uncovered_categories_snapshot"] = uncovered_snapshot
            if insured_customer.employer_id:
                employer = await db.get(Employer, insured_customer.employer_id)
                insured_snapshot["employer_snapshot"] = (
                    employer.name if employer is not None else None
                )

        # Coordonnées de retrait pour les précommandes : client enregistré ou
        # saisie directe au comptoir.
        preorder_customer = None
        if sale_data.customer_id:
            preorder_customer = await db.get(Customer, sale_data.customer_id)
        preorder_name = (sale_data.preorder_customer_name or "").strip() or (
            preorder_customer.name if preorder_customer else ""
        )
        preorder_phone = (sale_data.preorder_customer_phone or "").strip() or (
            (preorder_customer.phone or "") if preorder_customer else ""
        )

        for item in sale_data.items:
            # Get product
            product = await catalog.get_product_by_id(item.product_id, db)
            if not product:
                errors.append(f"Produit {item.product_id} non trouvé")
                continue
            products_by_id[product.id] = product
            if product.requires_prescription:
                requires_prescription = True

            sale_unit = "bulk" if (item.sale_unit or "box") == "bulk" else "box"

            # Ligne explicitement vendue en précommande : aucun lot, aucun
            # contrôle de stock, aucune décrémentation.
            if item.is_preorder:
                if sale_unit == "bulk":
                    errors.append(
                        f"Produit {product.name}: la précommande est réservée "
                        "à la vente à la boîte"
                    )
                    continue
                validated_items.append(
                    {
                        "item": item,
                        "product": product,
                        "batch": None,
                        "sale_unit": "box",
                        "units_per_box": 1,
                        "is_preorder": True,
                        # Tarif identique à une vente depuis le stock.
                        "unit_price": await SaleService._preorder_unit_price(
                            db, product, item.batch_id
                        ),
                    }
                )
                has_preorder = True
                warnings.append(
                    f"{product.name} : précommande enregistrée — le stock "
                    "physique n'est pas décrémenté"
                )
                continue

            if sale_unit == "bulk":
                if not product.is_bulk:
                    errors.append(
                        f"Produit {product.name}: ce produit n'est pas vendable en vrac"
                    )
                    continue

                units_per_box = int(product.units_per_box or 1)
                if units_per_box < 1:
                    errors.append(
                        f"Produit {product.name}: nombre d'unités par boîte invalide"
                    )
                    continue

                batch = await catalog.get_batch_for_bulk(
                    product_id=product.id,
                    quantity=item.quantity,
                    units_per_box=units_per_box,
                    db=db,
                    preferred_batch_id=item.batch_id,
                )

                if not batch:
                    errors.append(
                        f"Produit {product.name}: stock vrac insuffisant "
                        f"({item.quantity} unité(s) demandée(s))"
                    )
                    continue

                already_requested = bulk_requests.get(batch.id, 0)
                batch_capacity = rules.bulk_capacity(batch, units_per_box)
                if already_requested + item.quantity > batch_capacity:
                    errors.append(
                        f"Produit {product.name}, lot {batch.batch_number}: "
                        f"stock vrac insuffisant pour la quantité totale "
                        f"demandée ({batch_capacity} unité(s) disponible(s))"
                    )
                    continue
                bulk_requests[batch.id] = already_requested + item.quantity

                validated_items.append(
                    {
                        "item": item,
                        "product": product,
                        "batch": batch,
                        "sale_unit": "bulk",
                        "units_per_box": units_per_box,
                        "is_preorder": False,
                    }
                )
                continue

            # Get FEFO batch
            batch = await catalog.get_fefo_batch(
                item.product_id, item.quantity, db
            )

            if not batch:
                # Stock nul / insuffisant : bascule en précommande uniquement
                # si la caisse a explicitement activé ce mode.
                if sale_data.allow_preorder:
                    validated_items.append(
                        {
                            "item": item,
                            "product": product,
                            "batch": None,
                            "sale_unit": "box",
                            "units_per_box": 1,
                            "is_preorder": True,
                            "unit_price": await SaleService._preorder_unit_price(
                                db, product, item.batch_id
                            ),
                        }
                    )
                    has_preorder = True
                    warnings.append(
                        f"{product.name} : stock insuffisant — le produit est "
                        "automatiquement passé en précommande"
                    )
                    continue
                errors.append(
                    f"Produit {product.name}: pas de lot disponible "
                    f"avec quantité suffisante ({item.quantity} demandé)"
                )
                continue

            # Validate batch belongs to product
            if batch.product_id != item.product_id:
                errors.append(
                    f"Produit {product.name}: lot {batch.batch_number} "
                    f"n'appartient pas à ce produit"
                )
                continue

            # Check if batch has enough available stock (physique - réservé)
            available = rules.available_quantity(batch)
            if available < item.quantity:
                errors.append(
                    f"Produit {product.name}, lot {batch.batch_number}: "
                    f"stock insuffisant ({available} disponible, "
                    f"{item.quantity} demandé)"
                )
                continue

            # Check if batch is expired
            if batch.is_expired:
                errors.append(
                    f"Produit {product.name}, lot {batch.batch_number}: "
                    f"lot périmé (date: {batch.expiry_date})"
                )
                continue

            # All validations passed
            validated_items.append(
                {
                    "item": item,
                    "product": product,
                    "batch": batch,
                    "sale_unit": "box",
                    "units_per_box": 1,
                    "is_preorder": False,
                }
            )

        # Une précommande doit toujours pouvoir être retirée par quelqu'un.
        if has_preorder and (not preorder_name or not preorder_phone):
            errors.append(
                "Précommande : le nom et le téléphone du client sont requis "
                "pour générer le code de retrait"
            )

        # Toute vente sous assurance est aussi sous ordonnance.
        if insurance_mode:
            requires_prescription = True

        # Verrou ordonnance : produit concerné ou vente sous assurance.
        if requires_prescription and sale_data.prescription is None:
            errors.append(
                "Ordonnance obligatoire : un produit du panier exige une "
                "ordonnance (prescripteur, enregistrement, structure, patient)"
            )
        if sale_data.prescription is not None:
            errors.extend(rules.prescription_errors(sale_data.prescription))

        # If there are errors, return them
        if errors:
            return SaleValidationResponse(
                success=False,
                sale_id=None,
                sale_number=None,
                errors=errors,
                warnings=warnings,
            )

        # If no valid items, return error
        if not validated_items:
            return SaleValidationResponse(
                success=False,
                sale_id=None,
                sale_number=None,
                errors=["Aucun article valide dans la vente"],
                warnings=warnings,
            )

        # Generate a unique sale number. Deux ventes peuvent être créées dans
        # la même seconde : on ajoute un suffixe tant que le numéro existe.
        base_number = f"SALE-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
        sale_number = base_number
        suffix = 1
        while (
            await db.execute(select(Sale.id).where(Sale.sale_number == sale_number))
        ).scalar_one_or_none() is not None:
            suffix += 1
            sale_number = f"{base_number}-{suffix}"

        # Create sale
        new_sale = Sale(
            sale_number=sale_number,
            customer_id=sale_data.customer_id,
            user_id=current_user.id,
            status="pending",
            subtotal=0.00,
            tax_amount=0.00,
            discount=0.00,
            total=0.00,
            payment_method=("credit" if getattr(sale_data, "is_credit", False) else None),
            notes=sale_data.notes,
            insurance_structure_id=(
                insurance_structure.id if insurance_structure else None
            ),
            insurance_client_id=(
                insurance_client.id if insurance_client else None
            ),
            is_insurance_sale=insurance_mode,
            insurance_rate=coverage_rate if insurance_mode else 0,
            has_preorder=has_preorder,
            **insured_snapshot,
        )

        db.add(new_sale)
        await db.flush()
        await db.refresh(new_sale)

        # Ordonnance liée à la vente (si saisie, ou exigée par un produit).
        prescription_record = None
        if sale_data.prescription is not None:
            rx = sale_data.prescription
            rx_type = rx.prescription_type or (
                "ASSURANCE" if insurance_mode else "SIMPLE"
            )
            # Le patient est une entité distincte : il n'est créé que depuis
            # une vente avec ordonnance, jamais à la création d'un client.
            patient_record = None
            if rx.patient_id:
                patient_record = await db.get(Patient, rx.patient_id)
            if patient_record is None:
                patient_query = select(Patient).where(
                    Patient.name == rx.patient_name.strip()
                )
                if rx.patient_client_id:
                    patient_query = patient_query.where(
                        Patient.client_id == rx.patient_client_id
                    )
                elif insurance_mode and insured_customer is not None:
                    patient_query = patient_query.where(
                        Patient.insured_client_id == insured_customer.id
                    )
                patient_record = (
                    await db.execute(patient_query.limit(1))
                ).scalar_one_or_none()
            if patient_record is None:
                patient_record = Patient(
                    name=rx.patient_name.strip(),
                    client_id=rx.patient_client_id,
                    insured_client_id=(
                        insured_customer.id
                        if insurance_mode and insured_customer is not None
                        else None
                    ),
                    relation_type=(
                        "AYANT_DROIT"
                        if insurance_mode
                        and insured_customer is not None
                        and rx.patient_client_id != insured_customer.id
                        else None
                    ),
                    phone=(rx.patient_phone or "").strip() or None,
                    notes="Créé depuis la vente " + new_sale.sale_number,
                )
                db.add(patient_record)
                await db.flush()

            prescription_record = Prescription(
                prescription_number=await _generate_prescription_number(db),
                sale_id=new_sale.id,
                customer_id=rx.patient_client_id or sale_data.customer_id,
                prescription_type=rx_type,
                patient_name=rx.patient_name.strip(),
                patient_id=patient_record.id,
                prescriber_name=rx.prescriber_name.strip(),
                prescriber_registration=rx.prescriber_registration.strip(),
                health_structure=rx.health_structure.strip(),
                insurance_structure_id=(
                    insurance_structure.id if insurance_structure else None
                ),
                insurance_client_id=(
                    insurance_client.id if insurance_client else None
                ),
                notes=rx.notes,
                scan_path=rx.scan_path,
                created_by=current_user.id,
            )
            db.add(prescription_record)
            await db.flush()

        # Create sale items and reserve stock
        pricing_records = []
        preorders_created = []
        total_subtotal = 0.0
        total_tax = 0.0
        bulk_labels: dict[tuple[int, int], dict] = {}
        reconditioned_boxes = 0
        now_iso = datetime.now().isoformat()

        for validated_item in validated_items:
            item = validated_item["item"]
            product = validated_item["product"]
            batch = validated_item["batch"]
            sale_unit = validated_item["sale_unit"]
            is_preorder = bool(validated_item.get("is_preorder"))
            is_reimbursable = bool(product.is_reimbursable)
            expiry_date = batch.expiry_date if batch else None

            if sale_unit == "bulk" and not is_preorder:
                units_per_box = validated_item["units_per_box"]
                needed = item.quantity

                # Reconditionnement : on ouvre juste assez de boîtes pour
                # couvrir la quantité de vrac demandée. Le code-barres du
                # produit reste inchangé, seules de nouvelles étiquettes sont
                # imprimées pour les unités obtenues.
                opened_units = 0
                if int(batch.bulk_quantity or 0) < needed:
                    boxes_to_open = rules.boxes_to_open(
                        batch, needed, units_per_box
                    )
                    opened_units = boxes_to_open * units_per_box

                    old_boxes = batch.quantity
                    batch.quantity -= boxes_to_open
                    batch.bulk_quantity = int(batch.bulk_quantity or 0) + opened_units
                    reconditioned_boxes += boxes_to_open

                    db.add(
                        Movement(
                            type="adjustment",
                            reference_id=new_sale.id,
                            reference_type="sale",
                            product_id=product.id,
                            batch_id=batch.id,
                            old_quantity=old_boxes,
                            new_quantity=batch.quantity,
                            quantity_change=-boxes_to_open,
                            user_id=current_user.id,
                            notes=(
                                f"Reconditionnement vrac {product.name} : "
                                f"{boxes_to_open} boîte(s) ouverte(s) "
                                f"→ {opened_units} unité(s)"
                            ),
                        )
                    )

                # Déduction des unités de vrac réellement vendues
                old_bulk = int(batch.bulk_quantity or 0)
                batch.bulk_quantity = old_bulk - needed

                # Prix de vente du vrac : prix dédié, sinon prix boîte / unités
                unit_price = float(product.bulk_unit_price)
                pricing = rules.price_line(
                    unit_price=unit_price,
                    quantity=needed,
                    tax_rate=float(product.tax_rate or 0),
                    apply_tax=bool(product.apply_tax),
                    is_reimbursable=is_reimbursable,
                    insurance_mode=insurance_mode,
                    coverage_rate=coverage_rate,
                    category_id=product.category_id,
                    covered_category_ids=covered_category_ids,
                    uncovered_category_ids=uncovered_category_ids,
                )
                total_subtotal += float(pricing.subtotal)
                total_tax += float(pricing.tax_amount)

                sale_item = SaleItem(
                    sale_id=new_sale.id,
                    batch_id=batch.id,
                    product_id=product.id,
                    quantity=needed,
                    sale_unit="bulk",
                    unit_price=unit_price,
                    total_price=float(pricing.subtotal),
                    tax_rate=float(pricing.tax_rate),
                    tax_amount=float(pricing.tax_amount),
                    is_preorder=False,
                    is_reimbursable=is_reimbursable,
                    insurance_rate=float(pricing.insurance_rate),
                    insurance_amount=float(pricing.insurance_amount),
                    patient_amount=float(pricing.patient_amount),
                    expiry_date=expiry_date,
                )
                db.add(sale_item)
                await db.flush()
                pricing_records.append((sale_item, pricing))

                db.add(
                    Movement(
                        type="sale",
                        reference_id=new_sale.id,
                        reference_type="sale",
                        product_id=product.id,
                        batch_id=batch.id,
                        old_quantity=old_bulk,
                        new_quantity=batch.bulk_quantity,
                        quantity_change=-needed,
                        user_id=current_user.id,
                        notes=(
                            f"Réservation vrac pour vente {new_sale.sale_number} "
                            f"({needed} unité(s))"
                        ),
                    )
                )

                if opened_units > 0:
                    key = (product.id, batch.id)
                    label = bulk_labels.setdefault(
                        key,
                        {
                            "product_id": product.id,
                            "product_name": product.name,
                            "barcode": batch.barcode or product.barcode,
                            "price": unit_price,
                            "batch_number": batch.batch_number,
                            "expiry_date": (
                                batch.expiry_date.isoformat()
                                if batch.expiry_date
                                else None
                            ),
                            "sale_date": now_iso,
                            "quantity": 0,
                            "units_per_box": units_per_box,
                        },
                    )
                    label["quantity"] += opened_units

                continue

            # Vente à la boîte, ou ligne de précommande (batch = None).
            # Pour une précommande, le tarif est imposé par le produit (et non
            # par le panier) afin d'égaler le prix pratiqué en stock.
            unit_price = (
                float(validated_item["unit_price"])
                if "unit_price" in validated_item
                else float(item.unit_price)
            )
            pricing = rules.price_line(
                unit_price=unit_price,
                quantity=item.quantity,
                tax_rate=float(product.tax_rate or 0),
                apply_tax=bool(product.apply_tax),
                is_reimbursable=is_reimbursable,
                insurance_mode=insurance_mode,
                coverage_rate=coverage_rate,
                category_id=product.category_id,
                covered_category_ids=covered_category_ids,
                uncovered_category_ids=uncovered_category_ids,
            )
            total_subtotal += float(pricing.subtotal)
            total_tax += float(pricing.tax_amount)

            sale_item = SaleItem(
                sale_id=new_sale.id,
                batch_id=batch.id if batch else None,
                product_id=product.id,
                quantity=item.quantity,
                sale_unit="box",
                unit_price=unit_price,
                total_price=float(pricing.subtotal),
                tax_rate=float(pricing.tax_rate),
                tax_amount=float(pricing.tax_amount),
                is_preorder=is_preorder,
                is_reimbursable=is_reimbursable,
                insurance_rate=float(pricing.insurance_rate),
                insurance_amount=float(pricing.insurance_amount),
                patient_amount=float(pricing.patient_amount),
                expiry_date=expiry_date,
            )
            db.add(sale_item)
            await db.flush()
            pricing_records.append((sale_item, pricing))

            if is_preorder:
                # Aucun stock décrémenté : simple engagement client.
                preorder = Preorder(
                    reference=(
                        f"PRE-{new_sale.sale_number}-"
                        f"{len(preorders_created) + 1}"
                    ),
                    pickup_code=await _generate_pickup_code(db),
                    sale_id=new_sale.id,
                    sale_item_id=sale_item.id,
                    product_id=product.id,
                    customer_id=sale_data.customer_id,
                    customer_name=preorder_name,
                    customer_phone=preorder_phone,
                    quantity=item.quantity,
                    unit_price=unit_price,
                    status="EN_ATTENTE",
                )
                db.add(preorder)
                await db.flush()
                preorders_created.append((preorder, product))
                continue

            # Reserve stock (temporarily)
            batch.quantity -= item.quantity

            # Create movement record for reservation
            movement = Movement(
                type="sale",
                reference_id=new_sale.id,
                reference_type="sale",
                product_id=product.id,
                batch_id=batch.id,
                old_quantity=batch.quantity + item.quantity,
                new_quantity=batch.quantity,
                quantity_change=-item.quantity,
                user_id=current_user.id,
                notes=f"Réservation temporaire pour vente {new_sale.sale_number}",
            )

            db.add(movement)

        # Totaux : la remise est proratisée, ainsi que la TVA et la part
        # assurance. Le serveur reste la source de vérité.
        totals = rules.aggregate_sale(
            [pricing for _, pricing in pricing_records],
            discount=sale_data.discount or 0,
        )

        new_sale.subtotal = float(totals.subtotal)
        new_sale.tax_amount = float(totals.tax_amount)
        new_sale.discount = float(totals.discount)
        new_sale.total = float(totals.total)
        new_sale.insurance_amount = float(totals.insurance_amount)
        new_sale.patient_amount = float(totals.patient_amount)
        new_sale.insurance_rate = float(coverage_rate) if insurance_mode else 0.0

        # Traçabilité ligne par ligne après proratisation de la remise.
        prorated_lines = rules.prorate_line_amounts(
            [pricing for _, pricing in pricing_records], totals
        )
        for (sale_item, _), amounts in zip(pricing_records, prorated_lines):
            sale_item.total_price = float(amounts.subtotal)
            sale_item.tax_amount = float(amounts.tax_amount)
            sale_item.insurance_amount = float(amounts.insurance_amount)
            sale_item.patient_amount = float(amounts.patient_amount)

        await db.flush()
        await db.refresh(new_sale)

        return SaleValidationResponse(
            success=True,
            sale_id=new_sale.id,
            sale_number=new_sale.sale_number,
            errors=[],
            warnings=warnings,
            bulk_labels=list(bulk_labels.values()),
            reconditioned_boxes=reconditioned_boxes,
            insurance_amount=totals.insurance_amount,
            patient_amount=totals.patient_amount,
            prescription_number=(
                prescription_record.prescription_number
                if prescription_record is not None
                else None
            ),
            preorders=[
                PreorderInfo(
                    id=preorder.id,
                    product_id=product.id,
                    product_name=product.name,
                    quantity=preorder.quantity,
                    pickup_code=preorder.pickup_code,
                    status=preorder.status,
                )
                for preorder, product in preorders_created
            ],
        )

    @staticmethod
    async def quote_sale(
        data: SaleQuoteRequest, db: AsyncSession
    ) -> QuoteResponse:
        """Calcule un panier sans créer de vente.

        Mêmes règles que :meth:`create_sale` : taux de l'assuré, catégories
        couvertes, TVA par ligne et proratisation de la remise.
        """
        insurance_mode = rules.insurance_mode_enabled(
            structure_id=data.insurance_structure_id,
            client_id=data.insurance_client_id,
            explicit=bool(data.is_insurance_sale),
        )
        coverage_rate = rules.normalize_rate(data.insurance_rate or 0)
        structure = None
        insured_customer = None
        insurance_client = None
        covered_category_ids: Optional[set[int]] = None
        uncovered_category_ids: Optional[set[int]] = None
        structure_id = data.insurance_structure_id

        if insurance_mode and data.customer_id:
            insured_customer = (
                await db.execute(
                    select(Customer)
                    .options(selectinload(Customer.covered_categories))
                    .where(Customer.id == data.customer_id)
                )
            ).scalar_one_or_none()
            if (
                insured_customer is not None
                and insured_customer.is_insured
            ):
                structure_id = structure_id or insured_customer.insurance_structure_id
                coverage_rate = rules.normalize_rate(
                    insured_customer.coverage_rate or 0
                )
                (
                    covered_category_ids,
                    uncovered_category_ids,
                    _,
                    _,
                ) = await _insurance_category_filters(db, insured_customer)
            else:
                insured_customer = None

        if structure_id:
            structure = await db.get(InsuranceStructure, structure_id)

        if data.insurance_client_id:
            insurance_client = await db.get(
                InsuranceClient, data.insurance_client_id
            )
            if insurance_client is not None:
                if structure is None:
                    structure = await db.get(
                        InsuranceStructure, insurance_client.structure_id
                    )
                if data.insurance_rate is None:
                    coverage_rate = rules.normalize_rate(
                        insurance_client.coverage_rate
                    )

        if not insurance_mode:
            coverage_rate = rules.normalize_rate(0)
        elif insured_customer is not None:
            # Verrou final : le devis utilise toujours le taux du client assuré.
            coverage_rate = rules.normalize_rate(
                insured_customer.coverage_rate or 0
            )

        lines: list[QuoteLine] = []
        pricings = []
        category_names: dict[int, Optional[str]] = {}
        for item in data.items:
            product = await catalog.get_product_by_id(item.product_id, db)
            if product is None:
                continue
            sale_unit = "bulk" if (item.sale_unit or "box") == "bulk" else "box"
            if sale_unit == "bulk":
                unit_price = float(product.bulk_unit_price)
            elif getattr(item, "is_preorder", False):
                # Même règle que la validation : une précommande est tarifée
                # au prix de vente du produit en stock.
                unit_price = await SaleService._preorder_unit_price(
                    db, product, getattr(item, "batch_id", None)
                )
            else:
                unit_price = float(item.unit_price)
            category_name = None
            if product.category_id:
                if product.category_id not in category_names:
                    category = await db.get(Category, product.category_id)
                    category_names[product.category_id] = (
                        category.name if category is not None else None
                    )
                category_name = category_names[product.category_id]

            pricing = rules.price_line(
                unit_price=unit_price,
                quantity=item.quantity,
                tax_rate=float(product.tax_rate or 0),
                apply_tax=bool(product.apply_tax),
                is_reimbursable=bool(product.is_reimbursable),
                insurance_mode=insurance_mode,
                coverage_rate=coverage_rate,
                category_id=product.category_id,
                covered_category_ids=covered_category_ids,
                uncovered_category_ids=uncovered_category_ids,
            )
            pricings.append(pricing)
            lines.append(
                QuoteLine(
                    product_id=product.id,
                    product_name=product.name,
                    category_id=product.category_id,
                    category_name=category_name,
                    quantity=item.quantity,
                    sale_unit=sale_unit,
                    unit_price=pricing.subtotal / max(int(item.quantity or 1), 1),
                    subtotal=pricing.subtotal,
                    tax_rate=pricing.tax_rate,
                    tax_amount=pricing.tax_amount,
                    total=pricing.total,
                    insurance_rate=pricing.insurance_rate,
                    insurance_amount=pricing.insurance_amount,
                    patient_amount=pricing.patient_amount,
                    is_reimbursable=pricing.is_reimbursable,
                    category_covered=pricing.category_covered,
                    is_preorder=bool(getattr(item, "is_preorder", False)),
                )
            )

        totals = rules.aggregate_sale(pricings, discount=data.discount or 0)
        for line, amounts in zip(
            lines, rules.prorate_line_amounts(pricings, totals)
        ):
            line.subtotal = amounts.subtotal
            line.tax_amount = amounts.tax_amount
            line.total = amounts.total
            line.insurance_amount = amounts.insurance_amount
            line.patient_amount = amounts.patient_amount
        return QuoteResponse(
            insurance_mode=insurance_mode,
            insured_customer_id=insured_customer.id if insured_customer else None,
            insured_customer_name=insured_customer.name if insured_customer else None,
            insurer_name=structure.name if structure is not None else None,
            coverage_rate=coverage_rate if insurance_mode else rules.ZERO,
            covered_category_ids=sorted(covered_category_ids or []),
            lines=lines,
            subtotal=totals.subtotal,
            discount=totals.discount,
            tax_amount=totals.tax_amount,
            total=totals.total,
            insurance_amount=totals.insurance_amount,
            patient_amount=totals.patient_amount,
        )

    @staticmethod
    async def get_sale_by_id(sale_id: int, db: AsyncSession) -> Optional[Sale]:
        """Get sale by ID with its relations eagerly loaded"""
        result = await db.execute(
            select(Sale)
            .options(
                selectinload(Sale.user),
                selectinload(Sale.customer),
                selectinload(Sale.insurance_structure),
                selectinload(Sale.insurance_client),
                selectinload(Sale.prescription),
                selectinload(Sale.items).selectinload(SaleItem.product),
                selectinload(Sale.items).selectinload(SaleItem.batch),
            )
            .where(Sale.id == sale_id)
        )
        return result.scalar_one_or_none()

    @staticmethod
    async def get_sale_by_number(sale_number: str, db: AsyncSession) -> Optional[Sale]:
        """Get sale by sale number"""
        result = await db.execute(select(Sale).where(Sale.sale_number == sale_number))
        return result.scalar_one_or_none()

    @staticmethod
    async def list_sales(
        page: int = 1,
        page_size: int = 20,
        status: Optional[str] = None,
        user_id: Optional[int] = None,
        customer_id: Optional[int] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        db: AsyncSession = None,
    ) -> SaleListResponse:
        """List sales with pagination and filters"""
        from datetime import datetime

        from sqlalchemy import Date, func

        offset = (page - 1) * page_size

        # Build query
        query = select(Sale)
        count_query = select(func.count()).select_from(Sale)

        # Apply filters
        if status:
            query = query.where(Sale.status == status)
            count_query = count_query.where(Sale.status == status)

        if user_id:
            query = query.where(Sale.user_id == user_id)
            count_query = count_query.where(Sale.user_id == user_id)

        if customer_id:
            query = query.where(Sale.customer_id == customer_id)
            count_query = count_query.where(Sale.customer_id == customer_id)

        if date_from:
            try:
                from_date = datetime.strptime(date_from, "%Y-%m-%d").date()
                query = query.where(func.date(Sale.created_at) >= from_date)
                count_query = count_query.where(func.date(Sale.created_at) >= from_date)
            except:
                pass

        if date_to:
            try:
                to_date = datetime.strptime(date_to, "%Y-%m-%d").date()
                query = query.where(func.date(Sale.created_at) <= to_date)
                count_query = count_query.where(func.date(Sale.created_at) <= to_date)
            except:
                pass

        # Execute count query
        total_result = await db.execute(count_query)
        total = total_result.scalar()

        # Execute main query
        # Les relations sont chargées explicitement : l'accès paresseux à
        # `user` / `items` hors greenlet provoque une MissingGreenlet.
        query = (
            query.options(
                selectinload(Sale.user),
                selectinload(Sale.customer),
                selectinload(Sale.items),
            )
            .offset(offset)
            .limit(page_size)
            .order_by(Sale.created_at.desc())
        )
        result = await db.execute(query)
        sales = result.scalars().all()

        # Calculate pagination
        total_pages = (total + page_size - 1) // page_size

        # Convert to response objects
        sale_responses = []
        for sale in sales:
            # Construction explicite : SaleResponse exige `user_name`,
            # `item_count` et `total_items` qui ne sont pas des colonnes.
            response = SaleResponse(
                id=sale.id,
                sale_number=sale.sale_number,
                customer_id=sale.customer_id,
                user_id=sale.user_id,
                status=sale.status,
                subtotal=sale.subtotal,
                tax_amount=sale.tax_amount,
                discount=sale.discount,
                total=sale.total,
                payment_method=sale.payment_method,
                payment_reference=sale.payment_reference,
                notes=sale.notes,
                insurance_structure_id=sale.insurance_structure_id,
                insurance_client_id=sale.insurance_client_id,
                is_insurance_sale=sale.is_insurance_sale,
                insurance_rate=sale.insurance_rate,
                insurance_amount=sale.insurance_amount,
                patient_amount=sale.patient_amount,
                has_preorder=sale.has_preorder,
                insured_customer_id=sale.insured_customer_id,
                insured_customer_name=sale.insured_customer_name,
                insurer_snapshot=sale.insurer_snapshot,
                employer_snapshot=sale.employer_snapshot,
                policy_number_snapshot=sale.policy_number_snapshot,
                member_number_snapshot=sale.member_number_snapshot,
                covered_categories_snapshot=sale.covered_categories_snapshot,
                uncovered_categories_snapshot=sale.uncovered_categories_snapshot,
                customer_name=sale.customer.name if sale.customer else None,
                user_name=sale.user.username if sale.user else "",
                is_pending=sale.is_pending,
                is_paid=sale.is_paid,
                is_cancelled=sale.is_cancelled,
                is_refunded=sale.is_refunded,
                item_count=sale.item_count,
                total_items=sale.total_items,
                payment_date=sale.payment_date,
                created_at=sale.created_at,
                updated_at=sale.updated_at,
            )

            sale_responses.append(response)

        return SaleListResponse(
            sales=sale_responses,
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )

    @staticmethod
    async def get_pending_sales(db: AsyncSession) -> list[Sale]:
        """Get all pending sales (for cashier queue)"""
        result = await db.execute(
            select(Sale).where(Sale.status == "pending").order_by(Sale.created_at.asc())
        )
        return result.scalars().all()

    @staticmethod
    async def validate_payment(
        sale_id: int,
        payment_method: str,
        payment_reference: Optional[str] = None,
        db: AsyncSession = None,
        current_user: User = None,
    ) -> SalePaymentResponse:
        """Validate payment and finalize sale"""
        sale = await SaleService.get_sale_by_id(sale_id, db)

        if not sale:
            return SalePaymentResponse(
                success=False,
                sale_id=sale_id,
                sale_number=None,
                payment_date=None,
                error="Vente non trouvée",
            )

        if sale.status != "pending":
            return SalePaymentResponse(
                success=False,
                sale_id=sale_id,
                sale_number=sale.sale_number,
                payment_date=None,
                error=f"La vente ne peut pas être validée (statut: {sale.status})",
            )

        # Une vente ne peut être encaissée que dans une session de caisse
        # ouverte par le caissier : chaque vente est ainsi corrélée en temps réel.
        if current_user is None:
            return SalePaymentResponse(
                success=False,
                sale_id=sale_id,
                sale_number=sale.sale_number,
                payment_date=None,
                error="Utilisateur requis pour valider le paiement.",
            )

        cash_session_query = (
            select(CashSession)
            .where(
                CashSession.user_id == current_user.id,
                CashSession.status == "open",
            )
            .order_by(CashSession.opening_at.desc())
            .limit(1)
        )
        cash_session = (await db.execute(cash_session_query)).scalars().first()

        if not cash_session:
            return SalePaymentResponse(
                success=False,
                sale_id=sale_id,
                sale_number=sale.sale_number,
                payment_date=None,
                error=(
                    "Aucune session de caisse ouverte. Ouvrez la caisse avec "
                    "un fonds initial avant d'encaisser une vente."
                ),
            )

        # Update sale status and attach it to the cash session
        sale.status = "paid"
        sale.payment_method = payment_method
        sale.payment_reference = payment_reference
        sale.payment_date = datetime.now(timezone.utc)
        sale.cash_session_id = cash_session.id

        # Update batch quantities (final deduction)
        result = await db.execute(select(SaleItem).where(SaleItem.sale_id == sale.id))
        sale_items = result.scalars().all()

        for item in sale_items:
            # Ligne de précommande : aucun lot, aucun mouvement de stock.
            if item.is_preorder or item.batch_id is None:
                continue
            # Get batch and update movement to reflect final sale
            result = await db.execute(select(Batch).where(Batch.id == item.batch_id))
            batch = result.scalar_one_or_none()

            if batch:
                is_bulk = (item.sale_unit or "box") == "bulk"
                if is_bulk:
                    old_quantity = int(batch.bulk_quantity or 0) + item.quantity
                    new_quantity = int(batch.bulk_quantity or 0)
                else:
                    old_quantity = batch.quantity + item.quantity
                    new_quantity = batch.quantity

                # Create final movement record
                movement = Movement(
                    type="sale",
                    reference_id=sale.id,
                    reference_type="sale",
                    product_id=item.product_id,
                    batch_id=batch.id,
                    old_quantity=old_quantity,
                    new_quantity=new_quantity,
                    quantity_change=-item.quantity,
                    user_id=current_user.id,
                    notes=(
                        f"Vente finalisée {sale.sale_number} - paiement validé"
                        + (" (vrac)" if is_bulk else "")
                    ),
                )

                db.add(movement)

        await db.flush()

        # Alimente la trésorerie et les créances de la gestion financière.
        # L'appel est isolé : un incident financier ne bloque jamais la caisse.
        from .finance_bridge import record_sale_safely

        await record_sale_safely(db, sale, actor=current_user, source="LIVE")

        await db.refresh(sale)

        return SalePaymentResponse(
            success=True,
            sale_id=sale.id,
            sale_number=sale.sale_number,
            payment_date=sale.payment_date,
            cash_session_id=sale.cash_session_id,
            error=None,
        )

    @staticmethod
    async def cancel_sale(sale_id: int, db: AsyncSession, current_user: User) -> bool:
        """Cancel a sale and restore stock"""
        sale = await SaleService.get_sale_by_id(sale_id, db)

        if not sale:
            return False

        if sale.status != "pending":
            return False

        # Annuler d'abord les précommandes liées : si l'une était déjà
        # disponible, sa réservation est libérée.
        linked_preorders = (
            await db.execute(
                select(Preorder).where(
                    Preorder.sale_id == sale.id,
                    Preorder.status.in_(("EN_ATTENTE", "DISPONIBLE", "APPELE")),
                )
            )
        ).scalars().all()
        for preorder in linked_preorders:
            if preorder.status in ("DISPONIBLE", "APPELE") and preorder.reserved_batch_id:
                reserved_batch = await db.get(Batch, preorder.reserved_batch_id)
                if reserved_batch is not None:
                    reserved_batch.reserved_quantity = max(
                        0,
                        int(reserved_batch.reserved_quantity or 0)
                        - int(preorder.quantity or 0),
                    )
            preorder.status = "ANNULE"
            preorder.cancelled_at = datetime.utcnow()

        # Restore stock from all items
        result = await db.execute(select(SaleItem).where(SaleItem.sale_id == sale.id))
        sale_items = result.scalars().all()

        for item in sale_items:
            # Ligne de précommande : rien à restaurer.
            if item.is_preorder or item.batch_id is None:
                continue
            # Get batch and restore quantity
            result = await db.execute(select(Batch).where(Batch.id == item.batch_id))
            batch = result.scalar_one_or_none()

            if batch:
                is_bulk = (item.sale_unit or "box") == "bulk"

                if is_bulk:
                    batch.bulk_quantity = int(batch.bulk_quantity or 0) + item.quantity
                    old_quantity = batch.bulk_quantity - item.quantity
                    new_quantity = batch.bulk_quantity
                    note = (
                        f"Annulation vente {sale.sale_number} - vrac restauré "
                        f"({item.quantity} unité(s))"
                    )
                else:
                    batch.quantity += item.quantity
                    old_quantity = batch.quantity - item.quantity
                    new_quantity = batch.quantity
                    note = f"Annulation vente {sale.sale_number} - stock restauré"

                # Create movement record for stock restoration
                movement = Movement(
                    type="return",
                    reference_id=sale.id,
                    reference_type="sale",
                    product_id=item.product_id,
                    batch_id=batch.id,
                    old_quantity=old_quantity,
                    new_quantity=new_quantity,
                    quantity_change=item.quantity,
                    user_id=current_user.id,
                    notes=note,
                )

                db.add(movement)

        # Update sale status
        sale.status = "cancelled"

        await db.flush()
        await db.commit()

        return True

    @staticmethod
    async def get_queue_items(db: AsyncSession) -> list[QueueItem]:
        """Get queue items for cashier display"""
        pending_sales = await SaleService.get_pending_sales(db)

        queue_items = []
        for sale in pending_sales:
            # Calculate total
            result = await db.execute(
                select(SaleItem).where(SaleItem.sale_id == sale.id)
            )
            items = result.scalars().all()
            # La file caisse affiche le montant à encaisser, pas le total de la
            # facture : pour une vente assurance, l'assureur règle le reste.
            total = rules.amount_due(
                sale.is_insurance_sale, sale.total, sale.patient_amount
            )

            queue_items.append(
                QueueItem(
                    sale_id=sale.id,
                    sale_number=sale.sale_number,
                    customer_name=sale.customer.name if sale.customer else None,
                    total=total,
                    item_count=len(items),
                    timestamp=sale.created_at,
                )
            )

        return queue_items


# Singleton instance
sale_service = SaleService()
