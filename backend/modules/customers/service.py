"""
Customer Service for Pharmacie 360 Backend
Business logic for customer management
"""

from datetime import datetime
from typing import List, Optional

from sqlalchemy import and_, asc, desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from ...models.category import Category
from ...models.customer import Customer
from ...models.sale import Sale
from ...models.sale_item import SaleItem
from .schemas import (
    CustomerCreate,
    CustomerResponse,
    CustomerStatsResponse,
    CustomerUpdate,
)


def _category_csv(ids: set[int] | list[int]) -> str:
    """Sérialise des identifiants de catégories de façon déterministe."""
    return ",".join(str(value) for value in sorted({int(value) for value in ids}))


async def _apply_insurance_categories(
    db: AsyncSession,
    customer: Customer,
    *,
    uncovered_ids: list[int] | None = None,
    covered_ids: list[int] | None = None,
) -> None:
    """Enregistre les exclusions et maintient la relation couverte compatible.

    Les nouvelles fiches fournissent ``uncovered_ids``. Les appels historiques
    fournissant ``covered_ids`` sont convertis en complément, tout en gardant
    la convention « liste vide = toutes les catégories couvertes ».
    """
    all_ids = set((await db.execute(select(Category.id))).scalars().all())
    if uncovered_ids is not None:
        excluded = {int(value) for value in uncovered_ids} & all_ids
        allowed = all_ids - excluded
    else:
        allowed = {int(value) for value in (covered_ids or [])} & all_ids
        excluded = set() if not allowed else all_ids - allowed
        # Une liste couverte vide historique signifiait « aucune restriction ».
        allowed = all_ids if not (covered_ids or []) else allowed

    customer.uncovered_category_ids_csv = _category_csv(excluded)
    customer.covered_categories = (
        await db.execute(select(Category).where(Category.id.in_(allowed)))
    ).scalars().all()


class CustomerService:
    """Service class for customer operations"""

    @staticmethod
    async def create_customer(
        customer_data: CustomerCreate, db: AsyncSession
    ) -> CustomerResponse:
        """Create a new customer"""
        new_customer = Customer(
            name=customer_data.name,
            contact=customer_data.contact,
            email=customer_data.email,
            phone=customer_data.phone,
            address=customer_data.address,
            city=customer_data.city,
            country=customer_data.country,
            tax_id=customer_data.tax_id,
            loyalty_points=customer_data.loyalty_points or 0,
            is_insured=bool(customer_data.is_insured),
            insurance_structure_id=customer_data.insurance_structure_id,
            employer_id=customer_data.employer_id,
            policy_number=customer_data.policy_number,
            member_number=customer_data.member_number,
            coverage_rate=customer_data.coverage_rate or 0,
        )
        if customer_data.is_insured:
            if "uncovered_category_ids" in customer_data.model_fields_set:
                await _apply_insurance_categories(
                    db, new_customer, uncovered_ids=customer_data.uncovered_category_ids
                )
            elif "covered_category_ids" in customer_data.model_fields_set:
                await _apply_insurance_categories(
                    db, new_customer, covered_ids=customer_data.covered_category_ids
                )

        db.add(new_customer)
        await db.flush()
        await db.refresh(new_customer)
        new_customer = (
            await db.execute(
                select(Customer)
                .options(selectinload(Customer.covered_categories))
                .where(Customer.id == new_customer.id)
            )
        ).scalar_one()

        return CustomerResponse.model_validate(new_customer)

    @staticmethod
    async def get_customer_by_id(
        customer_id: int, db: AsyncSession
    ) -> Optional[Customer]:
        """Get a customer by ID"""
        result = await db.execute(select(Customer).where(Customer.id == customer_id))
        return result.scalar_one_or_none()

    @staticmethod
    async def get_customer_by_name(name: str, db: AsyncSession) -> Optional[Customer]:
        """Get a customer by name"""
        result = await db.execute(select(Customer).where(Customer.name == name))
        return result.scalar_one_or_none()

    @staticmethod
    async def list_customers(
        db: AsyncSession,
        name: Optional[str] = None,
        phone: Optional[str] = None,
        skip: int = 0,
        limit: int = 20,
    ) -> List[CustomerResponse]:
        """List all customers with optional filters"""
        query = select(Customer).options(selectinload(Customer.covered_categories))

        # Apply filters
        if name:
            query = query.where(Customer.name.ilike(f"%{name}%"))
        if phone:
            query = query.where(Customer.phone.ilike(f"%{phone}%"))

        query = query.offset(skip).limit(limit).order_by(asc(Customer.name))

        result = await db.execute(query)
        customers = result.scalars().all()

        return [CustomerResponse.model_validate(customer) for customer in customers]

    @staticmethod
    async def update_customer(
        customer_id: int, customer_data: CustomerUpdate, db: AsyncSession
    ) -> Optional[CustomerResponse]:
        """Update a customer"""
        customer = await CustomerService.get_customer_by_id(customer_id, db)
        if not customer:
            return None

        # Update fields
        if customer_data.name is not None:
            customer.name = customer_data.name
        if customer_data.contact is not None:
            customer.contact = customer_data.contact
        if customer_data.email is not None:
            customer.email = customer_data.email
        if customer_data.phone is not None:
            customer.phone = customer_data.phone
        if customer_data.address is not None:
            customer.address = customer_data.address
        if customer_data.city is not None:
            customer.city = customer_data.city
        if customer_data.country is not None:
            customer.country = customer_data.country
        if customer_data.tax_id is not None:
            customer.tax_id = customer_data.tax_id
        if customer_data.loyalty_points is not None:
            customer.loyalty_points = customer_data.loyalty_points

        # Assurance
        if customer_data.is_insured is not None:
            customer.is_insured = customer_data.is_insured
        if customer_data.insurance_structure_id is not None:
            customer.insurance_structure_id = customer_data.insurance_structure_id
        if customer_data.employer_id is not None:
            customer.employer_id = customer_data.employer_id
        if customer_data.policy_number is not None:
            customer.policy_number = customer_data.policy_number
        if customer_data.member_number is not None:
            customer.member_number = customer_data.member_number
        if customer_data.coverage_rate is not None:
            customer.coverage_rate = customer_data.coverage_rate
        if customer_data.uncovered_category_ids is not None:
            await _apply_insurance_categories(
                db, customer, uncovered_ids=customer_data.uncovered_category_ids
            )
        elif customer_data.covered_category_ids is not None:
            await _apply_insurance_categories(
                db, customer, covered_ids=customer_data.covered_category_ids
            )
        if customer_data.is_insured is False:
            customer.covered_categories = []
            customer.uncovered_category_ids_csv = None

        customer.updated_at = func.now()
        await db.flush()
        await db.refresh(customer)
        customer = (
            await db.execute(
                select(Customer)
                .options(selectinload(Customer.covered_categories))
                .where(Customer.id == customer.id)
            )
        ).scalar_one()

        return CustomerResponse.model_validate(customer)

    @staticmethod
    async def delete_customer(customer_id: int, db: AsyncSession) -> bool:
        """Delete a customer"""
        customer = await CustomerService.get_customer_by_id(customer_id, db)
        if not customer:
            return False

        await db.delete(customer)
        await db.flush()
        return True

    @staticmethod
    async def get_customer_orders(customer_id: int, db: AsyncSession) -> List[dict]:
        """Get all orders for a customer"""
        result = await db.execute(
            select(Sale)
            .where(
                Sale.customer_id == customer_id,
                Sale.status.in_(["paid", "partial"]),
            )
            .options(selectinload(Sale.items))
            .order_by(desc(Sale.created_at))
        )
        orders = result.scalars().all()
        return [
            {
                "id": order.id,
                "date": order.created_at,
                "total": order.total,
                "status": order.status,
                "items_count": len(order.items) if order.items else 0,
            }
            for order in orders
        ]

    @staticmethod
    async def get_customer_invoices(customer_id: int, db: AsyncSession) -> List[dict]:
        """Get all sales/invoices for a customer"""
        result = await db.execute(
            select(Sale)
            .where(
                Sale.customer_id == customer_id,
                Sale.status.in_(["paid", "partial"]),
            )
            .order_by(desc(Sale.created_at))
        )
        sales = result.scalars().all()
        return [
            {
                "id": sale.id,
                "sale_number": sale.sale_number,
                "date": sale.created_at,
                "total": sale.total,
                "status": sale.status,
            }
            for sale in sales
        ]

    @staticmethod
    async def get_customer_purchases(customer_id: int, db: AsyncSession) -> List[dict]:
        """Get purchase history for a customer.

        On exclut les ventes annulées et remboursées : l'historique
        d'achat ne contient que les ventes réglées et à crédit.
        """
        result = await db.execute(
            select(Sale)
            .where(
                Sale.customer_id == customer_id,
                Sale.status.in_(["paid", "partial"]),
            )
            .options(
                selectinload(Sale.items).selectinload(SaleItem.product)
            )
            .order_by(desc(Sale.created_at))
            .limit(50)
        )
        purchases = result.scalars().all()
        return [
            {
                "id": purchase.id,
                "sale_number": purchase.sale_number,
                "date": purchase.created_at,
                "subtotal": float(purchase.subtotal or 0),
                "tax_amount": float(purchase.tax_amount or 0),
                "discount": float(purchase.discount or 0),
                "total": purchase.total,
                "status": purchase.status,
                "payment_method": purchase.payment_method,
                "is_credit": CustomerService._is_credit(purchase),
                "items": [
                    {
                        "product_id": item.product_id,
                        "product_name": item.product_name,
                        "quantity": item.quantity,
                        "unit_price": item.unit_price,
                        "total": item.total_price,
                    }
                    for item in (purchase.items if purchase.items else [])
                ],
            }
            for purchase in purchases
        ]

    @staticmethod
    def _is_credit(sale: Sale) -> bool:
        """Un achat est considéré à crédit tant qu'il n'est pas réglé.

        Les ventes annulées et remboursées sont exclues : elles ne
        constituent ni un crédit ni un achat valide.
        """
        if sale.status in ("cancelled", "refunded", "pending"):
            return False
        return sale.payment_method == "credit"

    @staticmethod
    async def get_customer_credit(customer_id: int, db: AsyncSession) -> dict:
        """Solde de crédit et liste des achats à crédit d'un client."""
        result = await db.execute(
            select(Sale)
            .where(
                Sale.customer_id == customer_id,
                Sale.status.in_(["paid", "partial"]),
            )
            .options(selectinload(Sale.items))
            .order_by(desc(Sale.created_at))
        )
        sales = result.scalars().all()

        credit_sales = [sale for sale in sales if CustomerService._is_credit(sale)]
        credit_balance = sum(float(sale.total or 0) for sale in credit_sales)
        paid_sales = [sale for sale in sales if sale.status == "paid"]

        return {
            "customer_id": customer_id,
            "credit_balance": round(credit_balance, 2),
            "credit_purchases_count": len(credit_sales),
            "paid_purchases_count": len(paid_sales),
            "total_paid": round(sum(float(s.total or 0) for s in paid_sales), 2),
            "credit_purchases": [
                {
                    "id": sale.id,
                    "sale_number": sale.sale_number,
                    "date": sale.created_at,
                    "total": float(sale.total or 0),
                    "status": sale.status,
                    "payment_method": sale.payment_method,
                    "items_count": len(sale.items) if sale.items else 0,
                }
                for sale in credit_sales
            ],
        }


    @staticmethod
    async def get_customer_stats(
        customer_id: int, db: AsyncSession
    ) -> CustomerStatsResponse:
        """Get statistics for a customer"""
        # Get total purchases (on exclut annulées et remboursées)
        result = await db.execute(
            select(func.coalesce(func.sum(Sale.total), 0)).where(
                Sale.customer_id == customer_id,
                Sale.status.in_(["paid", "partial"]),
            )
        )
        total_purchases = float(result.scalar() or 0)

        # Get purchase count
        result = await db.execute(
            select(func.count(Sale.id)).where(
                Sale.customer_id == customer_id,
                Sale.status.in_(["paid", "partial"]),
            )
        )
        purchase_count = int(result.scalar() or 0)

        # Get first and last purchase dates
        result = await db.execute(
            select(func.min(Sale.created_at)).where(
                Sale.customer_id == customer_id,
                Sale.status.in_(["paid", "partial"]),
            )
        )
        first_purchase_date = result.scalar()

        result = await db.execute(
            select(func.max(Sale.created_at)).where(
                Sale.customer_id == customer_id,
                Sale.status.in_(["paid", "partial"]),
            )
        )
        last_purchase_date = result.scalar()

        # Calculate average purchase value
        avg_purchase_value = (
            total_purchases / purchase_count if purchase_count > 0 else 0.0
        )

        # Crédit : ventes non réglées
        result = await db.execute(
            select(
                func.coalesce(func.sum(Sale.total), 0),
                func.count(Sale.id),
            ).where(
                Sale.customer_id == customer_id,
                Sale.status.in_(["pending", "partial"]),
            )
        )
        credit_row = result.one()
        credit_balance = float(credit_row[0] or 0)
        credit_purchases_count = int(credit_row[1] or 0)

        # Ventes réglées
        result = await db.execute(
            select(
                func.coalesce(func.sum(Sale.total), 0),
                func.count(Sale.id),
            ).where(
                Sale.customer_id == customer_id,
                Sale.status == "paid",
            )
        )
        paid_row = result.one()
        total_paid = float(paid_row[0] or 0)
        paid_purchases_count = int(paid_row[1] or 0)

        return CustomerStatsResponse(
            customer_id=customer_id,
            total_purchases=total_purchases,
            purchase_count=purchase_count,
            avg_purchase_value=avg_purchase_value,
            first_purchase_date=first_purchase_date,
            last_purchase_date=last_purchase_date,
            most_purchased_category=None,  # Would need additional query
            credit_balance=round(credit_balance, 2),
            credit_purchases_count=credit_purchases_count,
            paid_purchases_count=paid_purchases_count,
            total_paid=round(total_paid, 2),
        )


# Singleton instance
customer_service = CustomerService()
