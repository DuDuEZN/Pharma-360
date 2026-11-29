"""Service du module Assurance (structures + clients assurés)."""

from typing import Optional

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ...models.category import Category
from ...models.customer import Customer
from ...models.insurance import InsuranceClient, InsuranceStructure
from ...models.patient import Employer as EmployerModel
from ...models.sale import Sale
from .schemas import (
    InsuredCustomerResponse,
    InsuranceClientCreate,
    InsuranceClientResponse,
    InsuranceClientUpdate,
    InsuranceSaleResponse,
    InsuranceStructureCreate,
    InsuranceStructureResponse,
    InsuranceStructureUpdate,
)


def _client_response(client: InsuranceClient) -> InsuranceClientResponse:
    response = InsuranceClientResponse.model_validate(client)
    response.structure_name = (
        client.structure.name if client.structure is not None else None
    )
    return response


class InsuranceService:
    # ------------------------------------------------------------------
    # Structures
    # ------------------------------------------------------------------
    @staticmethod
    async def list_structures(
        db: AsyncSession,
        *,
        search: Optional[str] = None,
        active_only: bool = False,
    ) -> list[InsuranceStructureResponse]:
        query = select(InsuranceStructure)
        if active_only:
            query = query.where(InsuranceStructure.is_active == True)  # noqa: E712
        if search:
            like = f"%{search.strip()}%"
            query = query.where(
                or_(
                    InsuranceStructure.name.ilike(like),
                    InsuranceStructure.code.ilike(like),
                )
            )
        query = query.order_by(InsuranceStructure.name.asc())
        rows = (await db.execute(query)).scalars().all()
        return [InsuranceStructureResponse.model_validate(row) for row in rows]

    @staticmethod
    async def get_structure(
        structure_id: int, db: AsyncSession
    ) -> Optional[InsuranceStructure]:
        return await db.get(InsuranceStructure, structure_id)

    @staticmethod
    async def create_structure(
        db: AsyncSession, data: InsuranceStructureCreate
    ) -> InsuranceStructureResponse:
        existing = await db.execute(
            select(InsuranceStructure.id).where(
                InsuranceStructure.name == data.name.strip()
            )
        )
        if existing.scalar_one_or_none() is not None:
            raise ValueError(f"La structure « {data.name} » existe déjà")
        structure = InsuranceStructure(
            name=data.name.strip(),
            code=(data.code or "").strip() or None,
            contact=data.contact,
            phone=data.phone,
            email=data.email,
            address=data.address,
            is_active=data.is_active,
        )
        db.add(structure)
        await db.flush()
        await db.refresh(structure)
        return InsuranceStructureResponse.model_validate(structure)

    @staticmethod
    async def update_structure(
        db: AsyncSession, structure_id: int, data: InsuranceStructureUpdate
    ) -> Optional[InsuranceStructureResponse]:
        structure = await db.get(InsuranceStructure, structure_id)
        if structure is None:
            return None
        updates = data.model_dump(exclude_unset=True)
        for field, value in updates.items():
            if field in ("code", "name") and isinstance(value, str):
                value = value.strip() or (None if field == "code" else value)
            setattr(structure, field, value)
        await db.flush()
        await db.refresh(structure)
        return InsuranceStructureResponse.model_validate(structure)

    @staticmethod
    async def delete_structure(db: AsyncSession, structure_id: int) -> bool:
        structure = await db.get(InsuranceStructure, structure_id)
        if structure is None:
            return False
        await db.delete(structure)
        await db.flush()
        return True

    # ------------------------------------------------------------------
    # Clients assurés
    # ------------------------------------------------------------------
    @staticmethod
    async def list_clients(
        db: AsyncSession,
        *,
        search: Optional[str] = None,
        structure_id: Optional[int] = None,
        active_only: bool = False,
        limit: int = 100,
    ) -> list[InsuranceClientResponse]:
        query = select(InsuranceClient)
        if structure_id:
            query = query.where(InsuranceClient.structure_id == structure_id)
        if active_only:
            query = query.where(InsuranceClient.is_active == True)  # noqa: E712
        if search:
            like = f"%{search.strip()}%"
            query = query.where(
                or_(
                    InsuranceClient.name.ilike(like),
                    InsuranceClient.phone.ilike(like),
                    InsuranceClient.policy_number.ilike(like),
                )
            )
        query = (
            query.order_by(InsuranceClient.name.asc())
            .limit(max(1, min(limit, 500)))
        )
        rows = (await db.execute(query)).scalars().all()
        return [_client_response(row) for row in rows]

    @staticmethod
    async def get_client(
        client_id: int, db: AsyncSession
    ) -> Optional[InsuranceClient]:
        return await db.get(InsuranceClient, client_id)

    @staticmethod
    async def create_client(
        db: AsyncSession, data: InsuranceClientCreate
    ) -> InsuranceClientResponse:
        structure = await db.get(InsuranceStructure, data.structure_id)
        if structure is None:
            raise ValueError("Structure d'assurance introuvable")
        client = InsuranceClient(
            structure_id=data.structure_id,
            customer_id=data.customer_id,
            name=data.name.strip(),
            phone=(data.phone or "").strip() or None,
            policy_number=(data.policy_number or "").strip() or None,
            coverage_rate=data.coverage_rate,
            is_active=data.is_active,
        )
        db.add(client)
        await db.flush()
        await db.refresh(client)
        return _client_response(client)

    @staticmethod
    async def update_client(
        db: AsyncSession, client_id: int, data: InsuranceClientUpdate
    ) -> Optional[InsuranceClientResponse]:
        client = await db.get(InsuranceClient, client_id)
        if client is None:
            return None
        updates = data.model_dump(exclude_unset=True)
        if "structure_id" in updates:
            structure = await db.get(InsuranceStructure, updates["structure_id"])
            if structure is None:
                raise ValueError("Structure d'assurance introuvable")
        for field, value in updates.items():
            if field in ("phone", "policy_number") and isinstance(value, str):
                value = value.strip() or None
            if field == "name" and isinstance(value, str):
                value = value.strip()
            setattr(client, field, value)
        await db.flush()
        await db.refresh(client)
        return _client_response(client)

    @staticmethod
    async def delete_client(db: AsyncSession, client_id: int) -> bool:
        client = await db.get(InsuranceClient, client_id)
        if client is None:
            return False
        await db.delete(client)
        await db.flush()
        return True


    @staticmethod
    async def list_insured_customers(
        db: AsyncSession,
        *,
        search: Optional[str] = None,
        structure_id: Optional[int] = None,
        employer_id: Optional[int] = None,
        limit: int = 200,
    ) -> list[InsuredCustomerResponse]:
        query = select(Customer).where(Customer.is_insured.is_(True)).options(
            selectinload(Customer.covered_categories)
        )
        if structure_id is not None:
            query = query.where(Customer.insurance_structure_id == structure_id)
        if employer_id is not None:
            query = query.where(Customer.employer_id == employer_id)
        if search:
            like = "%{}%".format(search.strip())
            query = query.where(
                or_(
                    Customer.name.ilike(like),
                    Customer.phone.ilike(like),
                    Customer.policy_number.ilike(like),
                    Customer.member_number.ilike(like),
                )
            )
        query = query.order_by(Customer.name.asc()).limit(max(1, min(limit, 500)))
        rows = (await db.execute(query)).scalars().all()

        employer_ids = {r.employer_id for r in rows if r.employer_id}
        employers = {}
        if employer_ids:
            erows = (
                await db.execute(
                    select(EmployerModel).where(EmployerModel.id.in_(employer_ids))
                )
            ).scalars().all()
            employers = {e.id: e for e in erows}

        uncovered_ids = {
            category_id
            for row in rows
            for category_id in row.uncovered_category_ids
        }
        uncovered_categories = {}
        if uncovered_ids:
            uncovered_categories = {
                category.id: category
                for category in (
                    await db.execute(
                        select(Category).where(Category.id.in_(uncovered_ids))
                    )
                ).scalars().all()
            }

        result = []
        for row in rows:
            resp = InsuredCustomerResponse.model_validate(row)
            resp.structure_name = None
            if row.insurance_structure_id:
                from ...models.insurance import InsuranceStructure

                st = await db.get(InsuranceStructure, row.insurance_structure_id)
                resp.structure_name = st.name if st is not None else None
            emp = employers.get(row.employer_id) if row.employer_id else None
            resp.employer_name = emp.name if emp is not None else None
            resp.covered_category_ids = row.covered_category_ids
            resp.covered_category_names = [
                category.name for category in row.covered_categories
            ]
            resp.uncovered_category_ids = row.uncovered_category_ids
            resp.uncovered_category_names = [
                uncovered_categories[category_id].name
                for category_id in row.uncovered_category_ids
                if category_id in uncovered_categories
            ]
            resp.uncovered_categories_configured = (
                row.uncovered_categories_configured
            )
            result.append(resp)
        return result

    @staticmethod
    async def list_insurance_sales(
        db: AsyncSession,
        *,
        structure_id: Optional[int] = None,
        status: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        page: int = 1,
        page_size: int = 50,
    ) -> list[InsuranceSaleResponse]:
        from datetime import datetime
        from sqlalchemy.orm import selectinload

        query = select(Sale).options(
            selectinload(Sale.customer),
        ).where(Sale.is_insurance_sale.is_(True))
        if structure_id is not None:
            query = query.where(Sale.insurance_structure_id == structure_id)
        if status:
            query = query.where(Sale.status == status)
        if date_from:
            try:
                df = datetime.strptime(date_from, "%Y-%m-%d").date()
                query = query.where(Sale.created_at >= df)
            except ValueError:
                pass
        if date_to:
            try:
                from sqlalchemy import func as _func
                dt = datetime.strptime(date_to, "%Y-%m-%d").date()
                query = query.where(_func.date(Sale.created_at) <= dt)
            except ValueError:
                pass
        query = query.order_by(Sale.created_at.desc())
        page = max(1, page)
        page_size = max(1, min(page_size, 200))
        offset = (page - 1) * page_size
        rows = (
            await db.execute(query.offset(offset).limit(page_size))
        ).scalars().all()

        invoiced = set()
        try:
            from ...models.insurance_billing import InsuranceInvoiceLine

            invoiced = set(
                (await db.execute(select(InsuranceInvoiceLine.sale_id))).scalars().all()
            )
        except Exception:
            pass

        result = []
        for sale in rows:
            resp = InsuranceSaleResponse.model_validate(sale)
            resp.customer_name = sale.customer.name if sale.customer is not None else None
            resp.structure_name = None
            if sale.insurance_structure_id:
                from ...models.insurance import InsuranceStructure

                st = await db.get(InsuranceStructure, sale.insurance_structure_id)
                resp.structure_name = st.name if st is not None else None
            resp.is_invoiced = sale.id in invoiced
            result.append(resp)
        return result


class EmployerService:
    @staticmethod
    async def list(db, *, search=None, limit=100):
        q = select(EmployerModel)
        if search:
            q = q.where(EmployerModel.name.ilike(f"%{search.strip()}%"))
        q = q.order_by(EmployerModel.name.asc()).limit(max(1, min(limit, 500)))
        return (await db.execute(q)).scalars().all()

    @staticmethod
    async def get(db, employer_id):
        return await db.get(EmployerModel, employer_id)

    @staticmethod
    async def create(db, data):
        row = EmployerModel(
            name=data.name.strip(),
            address=data.address,
            phone=(data.phone or "").strip() or None,
            email=(data.email or "").strip() or None,
            notes=data.notes,
        )
        db.add(row)
        await db.flush()
        await db.refresh(row)
        return row

    @staticmethod
    async def update(db, employer_id, data):
        row = await db.get(EmployerModel, employer_id)
        if row is None:
            return None
        for field, value in data.model_dump(exclude_unset=True).items():
            if isinstance(value, str):
                value = value.strip() or (None if field in ("phone", "email", "address", "notes") else value)
            setattr(row, field, value)
        await db.flush()
        await db.refresh(row)
        return row

    @staticmethod
    async def delete(db, employer_id):
        row = await db.get(EmployerModel, employer_id)
        if row is None:
            return False
        await db.delete(row)
        await db.flush()
        return True
