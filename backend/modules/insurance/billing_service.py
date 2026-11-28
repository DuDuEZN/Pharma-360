import uuid
from datetime import datetime, date
from typing import Optional

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ...models.insurance_billing import (
    InsuranceInvoice, InsuranceInvoiceLine, InsurancePayment, InsurancePaymentAllocation,
)
from ...models.sale import Sale


async def _next_invoice_number(db: AsyncSession) -> str:
    base = f"FAC-{datetime.now().strftime('%Y%m%d')}"
    candidate = base
    suffix = 1
    while (await db.execute(
        select(InsuranceInvoice.id).where(InsuranceInvoice.invoice_number == candidate)
    )).scalar_one_or_none() is not None:
        suffix += 1
        candidate = f"{base}-{suffix}"
    return candidate


class BillingService:
    @staticmethod
    async def list_invoices(db, *, structure_id=None, status=None):
        q = select(InsuranceInvoice).options(selectinload(InsuranceInvoice.lines), selectinload(InsuranceInvoice.structure))
        if structure_id:
            q = q.where(InsuranceInvoice.insurance_structure_id == structure_id)
        if status:
            q = q.where(InsuranceInvoice.status == status)
        q = q.order_by(InsuranceInvoice.created_at.desc())
        rows = (await db.execute(q)).scalars().all()
        return rows

    @staticmethod
    async def get_invoice(db, invoice_id):
        q = select(InsuranceInvoice).options(
            selectinload(InsuranceInvoice.lines),
            selectinload(InsuranceInvoice.structure),
        ).where(InsuranceInvoice.id == invoice_id)
        return (await db.execute(q)).scalar_one_or_none()

    @staticmethod
    async def generate_invoice(db, *, structure_id, period_start, period_end, due_date=None, notes=None, user_id=None):
        # Find sales under insurance for this structure & period, not yet invoiced
        invoiced_sale_ids = set((await db.execute(
            select(InsuranceInvoiceLine.sale_id)
        )).scalars().all())
        q = select(Sale).where(
            Sale.is_insurance_sale == True,
            Sale.insurance_structure_id == structure_id,
            Sale.created_at >= period_start,
            Sale.created_at <= period_end,
            Sale.status != "cancelled",
        )
        sales = (await db.execute(q)).scalars().all()
        sales = [s for s in sales if s.id not in invoiced_sale_ids]
        if not sales:
            raise ValueError("Aucune vente non facturée pour cette période")

        invoice = InsuranceInvoice(
            invoice_number=await _next_invoice_number(db),
            insurance_structure_id=structure_id,
            period_start=period_start,
            period_end=period_end,
            status="Brouillon",
            due_date=due_date,
            notes=notes,
            created_by=user_id,
        )
        db.add(invoice)
        await db.flush()

        total = 0.0
        for sale in sales:
            # snapshot assurance data from client if available
            assured_name = sale.customer.name if sale.customer else None
            employer_name = None
            policy_number = sale.insurance_client.policy_number if sale.insurance_client else None
            member_number = None
            if sale.insurance_client:
                member_number = sale.insurance_client.policy_number
            prescriber_name = None
            # prescription link
            if sale.prescription:
                prescriber_name = sale.prescription.prescriber_name
                patient_name = sale.prescription.patient_name
            else:
                patient_name = assured_name
            line = InsuranceInvoiceLine(
                invoice_id=invoice.id,
                sale_id=sale.id,
                sale_date=sale.created_at,
                assured_name=assured_name,
                patient_name=patient_name,
                employer_name=employer_name,
                policy_number=policy_number,
                member_number=member_number,
                prescriber_name=prescriber_name,
                total_amount=float(sale.total or 0),
                insurance_amount=float(sale.insurance_amount or 0),
                patient_amount=float(sale.patient_amount or 0),
            )
            db.add(line)
            total += float(sale.insurance_amount or 0)
        invoice.total_amount = total
        await db.flush()
        await db.refresh(invoice)
        return invoice

    @staticmethod
    async def update_status(db, invoice_id, status):
        inv = await BillingService.get_invoice(db, invoice_id)
        if inv is None:
            return None
        allowed = {"Brouillon", "Emise", "Envoyee", "Partiellement payee", "Payee", "Annulee", "En litige"}
        if status not in allowed:
            raise ValueError("Statut invalide")
        if inv.status in ("Emise", "Envoyee", "Payee") and status not in ("Annulee", "En litige"):
            # lock issued invoices
            if status != inv.status:
                raise ValueError("Facture verrouillée : correction par annulation ou avoir")
        inv.status = status
        if status == "Emise" and not inv.issue_date:
            inv.issue_date = datetime.utcnow()
        await db.flush()
        await db.refresh(inv)
        return inv

    @staticmethod
    async def record_payment(db, *, structure_id, amount, method=None, reference=None, notes=None, allocations=None, user_id=None):
        payment = InsurancePayment(
            insurance_structure_id=structure_id,
            amount=amount,
            method=method,
            reference=reference,
            notes=notes,
            created_by=user_id,
        )
        db.add(payment)
        await db.flush()
        for alloc in (allocations or []):
            inv_id = alloc.get("invoice_id")
            amt = float(alloc.get("amount") or 0)
            if not inv_id or amt <= 0:
                continue
            inv = await BillingService.get_invoice(db, inv_id)
            if inv is None:
                continue
            db.add(InsurancePaymentAllocation(payment_id=payment.id, invoice_id=inv_id, amount=amt))
            inv.paid_amount = float(inv.paid_amount or 0) + amt
            if inv.paid_amount >= float(inv.total_amount or 0) - 0.001:
                inv.status = "Payee"
            elif inv.paid_amount > 0:
                inv.status = "Partiellement payee"
        await db.flush()
        await db.refresh(payment)
        return payment
