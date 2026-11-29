"""
Main Application Module for Pharmacie 360 Backend
FastAPI application entry point
"""

import logging
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from backend.core.config import settings
from backend.core.database import engine
from backend.core.logging import get_logger, setup_logging
from backend.core.security import add_security_headers

logging_service = setup_logging(
    {"logs_dir": "./logs", "console_level": logging.INFO, "file_level": logging.DEBUG}
)
logger = get_logger("main")

app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="Pharmacie 360 - Plateforme de Gestion de Pharmacie",
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
)


@app.on_event("startup")
async def startup_event():
    logger.info("Application starting up")
    # Création idempotente des tables d'audit (pour les déploiements existants).
    try:
        from sqlalchemy import text
        from backend.core.database import engine
        async with engine.begin() as conn:
            await conn.execute(text("""
                CREATE TABLE IF NOT EXISTS audit_logs (
                    id SERIAL PRIMARY KEY,
                    action VARCHAR(50) NOT NULL,
                    entity_type VARCHAR(50),
                    entity_id INTEGER,
                    user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
                    username VARCHAR(100),
                    method VARCHAR(10),
                    path VARCHAR(255),
                    details TEXT,
                    ip_address VARCHAR(45),
                    status_code INTEGER,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
            """))
            await conn.execute(text("""
                CREATE TABLE IF NOT EXISTS expired_products_log (
                    id SERIAL PRIMARY KEY,
                    product_id INTEGER REFERENCES products(id) ON DELETE SET NULL,
                    batch_id INTEGER REFERENCES batches(id) ON DELETE SET NULL,
                    batch_number VARCHAR(50),
                    quantity INTEGER NOT NULL DEFAULT 0,
                    expiry_date DATE,
                    user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
                    reason TEXT,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
            """))
            await conn.execute(text("CREATE INDEX IF NOT EXISTS ix_audit_logs_action ON audit_logs(action)"))
            await conn.execute(text("CREATE INDEX IF NOT EXISTS ix_audit_logs_created_at ON audit_logs(created_at)"))
            await conn.execute(text("CREATE INDEX IF NOT EXISTS ix_expired_products_log_created_at ON expired_products_log(created_at)"))
            # Migration douce : certifications e-MECeF (une seule par vente).
            try:
                async with conn.begin_nested():
                    await conn.execute(text("""
                        CREATE TABLE IF NOT EXISTS emecef_invoices (
                            id SERIAL PRIMARY KEY,
                            sale_id INTEGER NOT NULL UNIQUE REFERENCES sales(id) ON DELETE CASCADE,
                            uid VARCHAR(100) UNIQUE,
                            reference VARCHAR(120),
                            status VARCHAR(20) NOT NULL DEFAULT 'pending',
                            code_mecef_dgi VARCHAR(60),
                            nim VARCHAR(60),
                            counters VARCHAR(120),
                            qr_code TEXT,
                            date_time VARCHAR(60),
                            totals TEXT,
                            request_payload TEXT,
                            response_payload TEXT,
                            error_code VARCHAR(60),
                            error_desc TEXT,
                            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                            confirmed_at TIMESTAMPTZ
                        )
                    """))
                    await conn.execute(text(
                        "CREATE INDEX IF NOT EXISTS ix_emecef_invoices_uid ON emecef_invoices(uid)"
                    ))
                    await conn.execute(text(
                        "CREATE INDEX IF NOT EXISTS ix_emecef_invoices_reference ON emecef_invoices(reference)"
                    ))
            except Exception:
                pass
            # Migration douce : encaissements hors ligne idempotents.
            try:
                async with conn.begin_nested():
                    await conn.execute(text("""
                        CREATE TABLE IF NOT EXISTS offline_sale_payments (
                            id SERIAL PRIMARY KEY,
                            local_reference VARCHAR(120) NOT NULL UNIQUE,
                            sale_id INTEGER NOT NULL REFERENCES sales(id) ON DELETE CASCADE,
                            payment_method VARCHAR(50) NOT NULL,
                            status VARCHAR(20) NOT NULL DEFAULT 'reconciled',
                            local_payload TEXT,
                            response_payload TEXT,
                            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                            reconciled_at TIMESTAMPTZ
                        )
                    """))
                    await conn.execute(text(
                        "CREATE INDEX IF NOT EXISTS ix_offline_sale_payments_sale_id "
                        "ON offline_sale_payments(sale_id)"
                    ))
            except Exception:
                pass
            # Migration douce : prix du vrac précisé à la livraison.
            try:
                async with conn.begin_nested():
                    await conn.execute(text(
                        "ALTER TABLE delivery_items ADD COLUMN IF NOT EXISTS bulk_price NUMERIC(10, 2)"
                    ))
            except Exception:
                pass
            # Migration douce : statut "deleted" autorisé pour les lots
            # (suppression d'un lot périmé/vide sans casser l'historique).
            try:
                async with conn.begin_nested():
                    await conn.execute(text(
                        "ALTER TABLE batches DROP CONSTRAINT IF EXISTS batches_status_check"
                    ))
                    await conn.execute(text(
                        "ALTER TABLE batches ADD CONSTRAINT batches_status_check "
                        "CHECK (status IN ('active', 'expired', 'returned', 'damaged', 'deleted'))"
                    ))
            except Exception:
                pass
            # Migration douce : TVA par produit (18 % activée par défaut) et
            # code-barres unique par lot (code racine + numéro de lot).
            try:
                async with conn.begin_nested():
                    await conn.execute(text(
                        "ALTER TABLE products ADD COLUMN IF NOT EXISTS apply_tax "
                        "BOOLEAN NOT NULL DEFAULT TRUE"
                    ))
                    await conn.execute(text(
                        "ALTER TABLE products ADD COLUMN IF NOT EXISTS tax_rate "
                        "NUMERIC(5, 2) NOT NULL DEFAULT 18.00"
                    ))
                    await conn.execute(text(
                        "ALTER TABLE sale_items ADD COLUMN IF NOT EXISTS tax_rate "
                        "NUMERIC(5, 2) NOT NULL DEFAULT 0.00"
                    ))
                    await conn.execute(text(
                        "ALTER TABLE sale_items ADD COLUMN IF NOT EXISTS tax_amount "
                        "NUMERIC(12, 2) NOT NULL DEFAULT 0.00"
                    ))
                    await conn.execute(text(
                        "ALTER TABLE batches ADD COLUMN IF NOT EXISTS barcode VARCHAR(50)"
                    ))
                    await conn.execute(text(
                        "CREATE UNIQUE INDEX IF NOT EXISTS ix_batches_barcode "
                        "ON batches (barcode) WHERE barcode IS NOT NULL"
                    ))
            except Exception:
                pass
            # Backfill : tout produit possède un code racine de 8 chiffres…
            try:
                async with conn.begin_nested():
                    await conn.execute(text(
                        "UPDATE products "
                        "SET code = lpad((10000000 + id)::text, 8, '0') "
                        "WHERE code IS NULL OR btrim(code) = ''"
                    ))
            except Exception:
                pass
            # … et chaque lot existant reçoit son code-barres racine + lot.
            try:
                async with conn.begin_nested():
                    await conn.execute(text(
                        "UPDATE batches b "
                        "SET barcode = p.code || '-' || b.batch_number "
                        "FROM products p "
                        "WHERE b.product_id = p.id "
                        "AND (b.barcode IS NULL OR btrim(b.barcode) = '') "
                        "AND p.code IS NOT NULL AND btrim(p.code) <> ''"
                    ))
            except Exception:
                pass
            # Migration douce : colonne expiry_date en DATE (anciennes bases).
            try:
                async with conn.begin_nested():
                    await conn.execute(text("ALTER TABLE expired_products_log ALTER COLUMN expiry_date TYPE DATE USING expiry_date::date"))
            except Exception:
                pass
            # Migration douce : ordonnance, assurance et précommandes.
            try:
                async with conn.begin_nested():
                    await conn.execute(text(
                        "ALTER TABLE products ADD COLUMN IF NOT EXISTS "
                        "requires_prescription BOOLEAN NOT NULL DEFAULT FALSE"
                    ))
                    await conn.execute(text(
                        "ALTER TABLE products ADD COLUMN IF NOT EXISTS "
                        "is_reimbursable BOOLEAN NOT NULL DEFAULT TRUE"
                    ))
                    await conn.execute(text(
                        "ALTER TABLE batches ADD COLUMN IF NOT EXISTS "
                        "reserved_quantity INTEGER NOT NULL DEFAULT 0"
                    ))
                    await conn.execute(text(
                        "ALTER TABLE orders ADD COLUMN IF NOT EXISTS "
                        "lines_frozen BOOLEAN NOT NULL DEFAULT FALSE"
                    ))
                    # Une ligne de vente peut être une précommande sans lot.
                    await conn.execute(text(
                        "ALTER TABLE sale_items ALTER COLUMN batch_id DROP NOT NULL"
                    ))
                    for column, ddl in (
                        ("is_preorder", "BOOLEAN NOT NULL DEFAULT FALSE"),
                        ("is_reimbursable", "BOOLEAN NOT NULL DEFAULT TRUE"),
                        ("insurance_rate", "NUMERIC(5, 2) NOT NULL DEFAULT 0"),
                        ("insurance_amount", "NUMERIC(12, 2) NOT NULL DEFAULT 0"),
                        ("patient_amount", "NUMERIC(12, 2) NOT NULL DEFAULT 0"),
                    ):
                        await conn.execute(text(
                            f"ALTER TABLE sale_items ADD COLUMN IF NOT EXISTS "
                            f"{column} {ddl}"
                        ))
            except Exception:
                pass
            # Tables assurance / ordonnancier / précommandes (idempotent).
            await conn.execute(text("""
                CREATE TABLE IF NOT EXISTS insurance_structures (
                    id SERIAL PRIMARY KEY,
                    name VARCHAR(150) UNIQUE NOT NULL,
                    code VARCHAR(50) UNIQUE,
                    contact VARCHAR(150),
                    phone VARCHAR(30),
                    email VARCHAR(120),
                    address TEXT,
                    default_rate NUMERIC(5, 2) NOT NULL DEFAULT 0,
                    is_active BOOLEAN NOT NULL DEFAULT TRUE,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
            """))
            await conn.execute(text("""
                CREATE TABLE IF NOT EXISTS insurance_clients (
                    id SERIAL PRIMARY KEY,
                    structure_id INTEGER NOT NULL REFERENCES insurance_structures(id) ON DELETE CASCADE,
                    customer_id INTEGER REFERENCES customers(id) ON DELETE SET NULL,
                    name VARCHAR(150) NOT NULL,
                    phone VARCHAR(30),
                    policy_number VARCHAR(80),
                    coverage_rate NUMERIC(5, 2) NOT NULL DEFAULT 0,
                    is_active BOOLEAN NOT NULL DEFAULT TRUE,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    CONSTRAINT uq_insurance_client_policy UNIQUE (structure_id, policy_number)
                )
            """))
            await conn.execute(text("""
                CREATE TABLE IF NOT EXISTS prescriptions (
                    id SERIAL PRIMARY KEY,
                    prescription_number VARCHAR(50) UNIQUE NOT NULL,
                    sale_id INTEGER REFERENCES sales(id) ON DELETE SET NULL,
                    customer_id INTEGER REFERENCES customers(id) ON DELETE SET NULL,
                    prescription_type VARCHAR(20) NOT NULL DEFAULT 'SIMPLE',
                    patient_name VARCHAR(150) NOT NULL,
                    prescriber_name VARCHAR(150) NOT NULL,
                    prescriber_registration VARCHAR(100) NOT NULL,
                    health_structure VARCHAR(150) NOT NULL,
                    insurance_structure_id INTEGER REFERENCES insurance_structures(id) ON DELETE SET NULL,
                    insurance_client_id INTEGER REFERENCES insurance_clients(id) ON DELETE SET NULL,
                    notes TEXT,
                    scan_path VARCHAR(255),
                    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
            """))
            # Migration douce : scan de l'ordonnance joint depuis la vente.
            try:
                async with conn.begin_nested():
                    await conn.execute(text(
                        "ALTER TABLE prescriptions "
                        "ADD COLUMN IF NOT EXISTS scan_path VARCHAR(255)"
                    ))
            except Exception:
                pass
            await conn.execute(text("""
                CREATE TABLE IF NOT EXISTS preorders (
                    id SERIAL PRIMARY KEY,
                    reference VARCHAR(80) UNIQUE NOT NULL,
                    pickup_code VARCHAR(40) UNIQUE NOT NULL,
                    sale_id INTEGER REFERENCES sales(id) ON DELETE SET NULL,
                    sale_item_id INTEGER REFERENCES sale_items(id) ON DELETE SET NULL,
                    product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
                    customer_id INTEGER REFERENCES customers(id) ON DELETE SET NULL,
                    customer_name VARCHAR(150) NOT NULL,
                    customer_phone VARCHAR(30) NOT NULL,
                    quantity INTEGER NOT NULL DEFAULT 1,
                    unit_price NUMERIC(10, 2) NOT NULL DEFAULT 0,
                    status VARCHAR(20) NOT NULL DEFAULT 'EN_ATTENTE',
                    reserved_batch_id INTEGER REFERENCES batches(id) ON DELETE SET NULL,
                    notes TEXT,
                    available_at TIMESTAMPTZ,
                    delivered_at TIMESTAMPTZ,
                    called_at TIMESTAMPTZ,
                    called_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
                    cancelled_at TIMESTAMPTZ,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
            """))
            # Migration douce : trace de l'appel client sur les précommandes.
            for column, ddl in (
                ("called_at", "TIMESTAMPTZ"),
                ("called_by", "INTEGER REFERENCES users(id) ON DELETE SET NULL"),
            ):
                await conn.execute(text(
                    f"ALTER TABLE preorders ADD COLUMN IF NOT EXISTS {column} {ddl}"
                ))
            # Colonnes assurance de la vente (après création des tables liées).
            try:
                async with conn.begin_nested():
                    for column, ddl in (
                        ("insurance_structure_id", "INTEGER REFERENCES insurance_structures(id) ON DELETE SET NULL"),
                        ("insurance_client_id", "INTEGER REFERENCES insurance_clients(id) ON DELETE SET NULL"),
                        ("is_insurance_sale", "BOOLEAN NOT NULL DEFAULT FALSE"),
                        ("insurance_rate", "NUMERIC(5, 2) NOT NULL DEFAULT 0"),
                        ("insurance_amount", "NUMERIC(12, 2) NOT NULL DEFAULT 0"),
                        ("patient_amount", "NUMERIC(12, 2) NOT NULL DEFAULT 0"),
                        ("has_preorder", "BOOLEAN NOT NULL DEFAULT FALSE"),
                        ("insured_customer_id", "INTEGER"),
                        ("insured_customer_name", "VARCHAR(150)"),
                        ("insurer_snapshot", "VARCHAR(150)"),
                        ("employer_snapshot", "VARCHAR(150)"),
                        ("policy_number_snapshot", "VARCHAR(80)"),
                        ("member_number_snapshot", "VARCHAR(80)"),
                        ("covered_categories_snapshot", "TEXT"),
                        ("uncovered_categories_snapshot", "TEXT"),
                    ):
                        await conn.execute(text(
                            f"ALTER TABLE sales ADD COLUMN IF NOT EXISTS "
                            f"{column} {ddl}"
                        ))
            except Exception:
                pass
            for index_sql in (
                "CREATE INDEX IF NOT EXISTS ix_insurance_clients_name ON insurance_clients(name)",
                "CREATE INDEX IF NOT EXISTS ix_insurance_clients_phone ON insurance_clients(phone)",
                "CREATE INDEX IF NOT EXISTS ix_prescriptions_prescriber ON prescriptions(prescriber_name)",
                "CREATE INDEX IF NOT EXISTS ix_prescriptions_structure ON prescriptions(health_structure)",
                "CREATE INDEX IF NOT EXISTS ix_preorders_status ON preorders(status)",
            ):
                await conn.execute(text(index_sql))
            # Migration douce : Patient + Employer + Client assure.
            try:
                async with conn.begin_nested():
                    for column, ddl in (
                        ("is_insured", "BOOLEAN NOT NULL DEFAULT FALSE"),
                        ("insurance_structure_id", "INTEGER REFERENCES insurance_structures(id) ON DELETE SET NULL"),
                        ("employer_id", "INTEGER REFERENCES employers(id) ON DELETE SET NULL"),
                        ("policy_number", "VARCHAR(80)"),
                        ("member_number", "VARCHAR(80)"),
                        ("coverage_rate", "NUMERIC(5, 2) NOT NULL DEFAULT 0"),
                        ("uncovered_category_ids_csv", "TEXT"),
                    ):
                        await conn.execute(text(
                            f"ALTER TABLE customers ADD COLUMN IF NOT EXISTS "
                            f"{column} {ddl}"
                        ))
            except Exception:
                pass
            await conn.execute(text("""
                CREATE TABLE IF NOT EXISTS employers (
                    id SERIAL PRIMARY KEY,
                    name VARCHAR(150) UNIQUE NOT NULL,
                    address TEXT,
                    phone VARCHAR(30),
                    email VARCHAR(120),
                    notes TEXT,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
            """))
            await conn.execute(text("""
                CREATE TABLE IF NOT EXISTS patients (
                    id SERIAL PRIMARY KEY,
                    client_id INTEGER REFERENCES customers(id) ON DELETE SET NULL,
                    insured_client_id INTEGER REFERENCES customers(id) ON DELETE SET NULL,
                    relation_type VARCHAR(30),
                    name VARCHAR(150) NOT NULL,
                    phone VARCHAR(30),
                    address TEXT,
                    birth_date DATE,
                    notes TEXT,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
            """))
            for index_sql in (
                "CREATE INDEX IF NOT EXISTS ix_patients_name ON patients(name)",
                "CREATE INDEX IF NOT EXISTS ix_patients_client ON patients(client_id)",
            ):
                await conn.execute(text(index_sql))

            # Catégories couvertes par chaque client assuré (relation N-N).
            await conn.execute(text("""
                CREATE TABLE IF NOT EXISTS customer_insurance_categories (
                    customer_id INTEGER NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
                    category_id INTEGER NOT NULL REFERENCES categories(id) ON DELETE CASCADE,
                    PRIMARY KEY (customer_id, category_id)
                )
            """))
            # Patient identifié et traces de correction sur l'ordonnance.
            for column, ddl in (
                ("patient_id", "INTEGER REFERENCES patients(id) ON DELETE SET NULL"),
                ("corrected_by", "INTEGER REFERENCES users(id) ON DELETE SET NULL"),
                ("correction_count", "INTEGER NOT NULL DEFAULT 0"),
            ):
                await conn.execute(text(
                    f"ALTER TABLE prescriptions ADD COLUMN IF NOT EXISTS {column} {ddl}"
                ))


            await conn.execute(text("""
                CREATE TABLE IF NOT EXISTS insurance_invoices (
                    id SERIAL PRIMARY KEY,
                    invoice_number VARCHAR(50) UNIQUE NOT NULL,
                    insurance_structure_id INTEGER NOT NULL REFERENCES insurance_structures(id) ON DELETE CASCADE,
                    period_start DATE NOT NULL,
                    period_end DATE NOT NULL,
                    status VARCHAR(30) NOT NULL DEFAULT 'Brouillon',
                    issue_date TIMESTAMPTZ,
                    due_date DATE,
                    total_amount NUMERIC(12, 2) NOT NULL DEFAULT 0,
                    paid_amount NUMERIC(12, 2) NOT NULL DEFAULT 0,
                    notes TEXT,
                    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
            """))
            await conn.execute(text("""
                CREATE TABLE IF NOT EXISTS insurance_invoice_lines (
                    id SERIAL PRIMARY KEY,
                    invoice_id INTEGER NOT NULL REFERENCES insurance_invoices(id) ON DELETE CASCADE,
                    sale_id INTEGER NOT NULL REFERENCES sales(id) ON DELETE CASCADE,
                    sale_date TIMESTAMPTZ,
                    assured_name VARCHAR(150),
                    patient_name VARCHAR(150),
                    employer_name VARCHAR(150),
                    policy_number VARCHAR(80),
                    member_number VARCHAR(80),
                    prescriber_name VARCHAR(150),
                    total_amount NUMERIC(12, 2) NOT NULL DEFAULT 0,
                    insurance_amount NUMERIC(12, 2) NOT NULL DEFAULT 0,
                    patient_amount NUMERIC(12, 2) NOT NULL DEFAULT 0,
                    CONSTRAINT uq_invoice_sale UNIQUE (invoice_id, sale_id)
                )
            """))
            await conn.execute(text("""
                CREATE TABLE IF NOT EXISTS insurance_payments (
                    id SERIAL PRIMARY KEY,
                    insurance_structure_id INTEGER NOT NULL REFERENCES insurance_structures(id) ON DELETE CASCADE,
                    payment_date TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    amount NUMERIC(12, 2) NOT NULL,
                    method VARCHAR(50),
                    reference VARCHAR(100),
                    notes TEXT,
                    attachment_path VARCHAR(255),
                    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
            """))
            await conn.execute(text("""
                CREATE TABLE IF NOT EXISTS insurance_payment_allocations (
                    id SERIAL PRIMARY KEY,
                    payment_id INTEGER NOT NULL REFERENCES insurance_payments(id) ON DELETE CASCADE,
                    invoice_id INTEGER NOT NULL REFERENCES insurance_invoices(id) ON DELETE CASCADE,
                    amount NUMERIC(12, 2) NOT NULL,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
            """))


            await conn.execute(text("""
                CREATE TABLE IF NOT EXISTS notifications (
                    id SERIAL PRIMARY KEY,
                    recipient_role VARCHAR(30),
                    recipient_user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
                    title VARCHAR(200) NOT NULL,
                    message TEXT NOT NULL,
                    level VARCHAR(20) NOT NULL DEFAULT 'info',
                    link VARCHAR(255),
                    is_read BOOLEAN NOT NULL DEFAULT FALSE,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
            """))

            # Tables RBAC roles/permissions (création idempotente).
            await conn.execute(text("""
                CREATE TABLE IF NOT EXISTS roles (
                    id SERIAL PRIMARY KEY,
                    name VARCHAR(50) UNIQUE NOT NULL,
                    description TEXT,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
            """))
            await conn.execute(text("""
                CREATE TABLE IF NOT EXISTS permissions (
                    id SERIAL PRIMARY KEY,
                    name VARCHAR(80) UNIQUE NOT NULL,
                    description TEXT,
                    category VARCHAR(50),
                    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
            """))
            await conn.execute(text("""
                CREATE TABLE IF NOT EXISTS role_permissions (
                    id SERIAL PRIMARY KEY,
                    role_id INTEGER NOT NULL REFERENCES roles(id) ON DELETE CASCADE,
                    permission_id INTEGER NOT NULL REFERENCES permissions(id) ON DELETE CASCADE,
                    UNIQUE(role_id, permission_id)
                )
            """))
    except Exception as exc:
        logger.warning("Audit tables init failed: %s", exc)


@app.on_event("shutdown")
async def shutdown_event():
    logger.info("Application shutting down")
    await engine.dispose()


app.middleware("http")(add_security_headers)

cors_origins = [origin.strip() for origin in settings.cors_origins.split(",") if origin.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

Path("static").mkdir(exist_ok=True)
Path("uploads").mkdir(exist_ok=True)
app.mount("/static", StaticFiles(directory="static"), name="static")
app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")


@app.get("/api/health", tags=["health"])
async def health_check():
    return JSONResponse(
        content={
            "status": "healthy",
            "app": settings.app_name,
            "version": settings.app_version,
            "environment": settings.app_env,
        }
    )


@app.get("/metrics", tags=["metrics"])
async def metrics():
    """Endpoint Prometheus (format texte) pour la supervision et Grafana."""
    from sqlalchemy import select, func
    from backend.core.database import async_session_maker
    from backend.models.product import Product
    from backend.models.batch import Batch
    from backend.models.sale import Sale
    from backend.models.user import User
    from backend.models.category import Category
    from datetime import date, datetime, time, timedelta

    lines = []
    lines.append("# HELP pharma360_up Service Pharma-360 disponible")
    lines.append("# TYPE pharma360_up gauge")
    lines.append("pharma360_up 1")
    try:
        async with async_session_maker() as session:
            products_total = (await session.execute(select(func.count(Product.id)))).scalar() or 0
            stock_total = (await session.execute(select(func.coalesce(func.sum(Batch.quantity), 0)))).scalar() or 0
            expired = (await session.execute(
                select(func.count(Batch.id)).where(Batch.expiry_date < date.today(), Batch.status == "active")
            )).scalar() or 0
            users_total = (await session.execute(select(func.count(User.id)))).scalar() or 0
            today_start = datetime.combine(date.today(), time.min)
            sales_today = (await session.execute(
                select(func.count(Sale.id)).where(Sale.created_at >= today_start)
            )).scalar() or 0
            revenue_today = (await session.execute(
                select(func.coalesce(func.sum(Sale.total), 0)).where(Sale.created_at >= today_start)
            )).scalar() or 0
            sales_total = (await session.execute(select(func.count(Sale.id)))).scalar() or 0
            revenue_total = (await session.execute(select(func.coalesce(func.sum(Sale.total), 0)))).scalar() or 0
            low_stock = (await session.execute(
                select(func.count(Product.id)).where(Product.current_stock <= Product.stock_min)
            )).scalar() or 0
            expiring_soon = (await session.execute(
                select(func.count(Batch.id)).where(
                    Batch.expiry_date >= date.today(),
                    Batch.expiry_date <= date.today() + timedelta(days=30),
                    Batch.status == "active",
                )
            )).scalar() or 0

            cat_rows = (await session.execute(
                select(Category.name, func.coalesce(func.sum(Batch.quantity), 0))
                .select_from(Category)
                .join(Product, Product.category_id == Category.id, isouter=True)
                .join(Batch, Batch.product_id == Product.id, isouter=True)
                .group_by(Category.name)
            )).all()

            price_rows = (await session.execute(
                select(Product.id, Product.name, Product.price, Product.cost_price)
                .where(Product.is_active == True)
            )).all()

        lines.append("# HELP pharma360_products_total Nombre de produits")
        lines.append("# TYPE pharma360_products_total gauge")
        lines.append(f"pharma360_products_total {products_total}")
        lines.append("# HELP pharma360_stock_total Quantite totale en stock")
        lines.append("# TYPE pharma360_stock_total gauge")
        lines.append(f"pharma360_stock_total {stock_total}")
        lines.append("# HELP pharma360_expired_batches Nombre de lots perimes actifs")
        lines.append("# TYPE pharma360_expired_batches gauge")
        lines.append(f"pharma360_expired_batches {expired}")
        lines.append("# HELP pharma360_users_total Nombre d'utilisateurs")
        lines.append("# TYPE pharma360_users_total gauge")
        lines.append(f"pharma360_users_total {users_total}")
        lines.append("# HELP pharma360_sales_today_total Ventes aujourd'hui")
        lines.append("# TYPE pharma360_sales_today_total gauge")
        lines.append(f"pharma360_sales_today_total {sales_today}")
        lines.append("# HELP pharma360_revenue_today Chiffre d'affaires aujourd'hui")
        lines.append("# TYPE pharma360_revenue_today gauge")
        lines.append(f"pharma360_revenue_today {revenue_today}")
        lines.append("# HELP pharma360_sales_total Ventes cumulees (compteur)")
        lines.append("# TYPE pharma360_sales_total counter")
        lines.append(f"pharma360_sales_total {sales_total}")
        lines.append("# HELP pharma360_revenue_total Chiffre d'affaires cumule (compteur)")
        lines.append("# TYPE pharma360_revenue_total counter")
        lines.append(f"pharma360_revenue_total {revenue_total}")
        lines.append("# HELP pharma360_low_stock_total Nombre de produits en stock faible")
        lines.append("# TYPE pharma360_low_stock_total gauge")
        lines.append(f"pharma360_low_stock_total {low_stock}")
        lines.append("# HELP pharma360_expiring_soon_total Lots expirant sous 30 jours")
        lines.append("# TYPE pharma360_expiring_soon_total gauge")
        lines.append(f"pharma360_expiring_soon_total {expiring_soon}")

        lines.append("# HELP pharma360_stock_by_category Stock par categorie")
        lines.append("# TYPE pharma360_stock_by_category gauge")
        for name, qty in cat_rows:
            safe = (name or "Autres").replace('"', '\\"')
            lines.append(f'pharma360_stock_by_category{{category="{safe}"}} {qty or 0}')

        lines.append("# HELP pharma360_product_price Prix d'achat et de vente par produit")
        lines.append("# TYPE pharma360_product_price gauge")
        for pid, name, selling, cost in price_rows:
            safe = (name or f"Produit {pid}").replace('"', '\\"')
            lines.append(f'pharma360_product_price{{product="{safe}",type="purchase"}} {float(cost or 0)}')
            lines.append(f'pharma360_product_price{{product="{safe}",type="selling"}} {float(selling or 0)}')
    except Exception as exc:
        lines.append(f"# error: {exc}")
    return Response(content="\n".join(lines) + "\n", media_type="text/plain; version=0.0.4")


from backend.api.v1 import routers as v1_routers
from backend.api.websocket import router as websocket_router
from backend.modules import enabled_modules

for router in v1_routers:
    app.include_router(router, prefix="/api/v1")
for module in enabled_modules():
    app.include_router(module.router, prefix="/api/v1")
app.include_router(websocket_router, prefix="/api")
app.include_router(websocket_router)  # /ws/... : URL utilisée par le frontend


@app.middleware("http")
async def logging_middleware(request: Request, call_next):
    import time

    start_time = time.time()
    response = await call_next(request)
    process_time = (time.time() - start_time) * 1000
    if request.url.path.startswith("/api"):
        from backend.core.logging import log_api_request

        log_api_request(
            method=request.method,
            path=str(request.url),
            status_code=response.status_code,
            duration_ms=process_time,
            client=request.client.host if request.client else None,
        )

    # Audit trail pour toutes les actions modifiantes (POST/PUT/PATCH/DELETE).
    # Best-effort : ne doit jamais faire échouer la requête.
    if request.method in ("POST", "PUT", "PATCH", "DELETE") and request.url.path.startswith("/api"):
        try:
            import asyncio
            from backend.services.audit_service import AuditService
            from backend.core.database import async_session_maker
            from backend.core.security import JWTUtils

            token = None
            auth = request.headers.get("authorization", "")
            if auth.lower().startswith("bearer "):
                token = auth.split(" ", 1)[1].strip()
            user_id = None
            username = None
            if token:
                try:
                    payload = JWTUtils.decode_token(token)
                    if payload.get("sub"):
                        user_id = int(payload.get("sub"))
                        username = payload.get("username")
                except Exception:
                    pass
            # Jeton ancien sans nom d'utilisateur : on le récupère en base.
            if user_id and not username:
                try:
                    from backend.models.user import User as UserModel
                    from sqlalchemy import select

                    async with async_session_maker() as lookup_session:
                        user = (
                            await lookup_session.execute(
                                select(UserModel).where(UserModel.id == user_id)
                            )
                        ).scalar_one_or_none()
                        username = user.username if user else None
                except Exception:
                    pass

            # Déduit l'entité concernée depuis le chemin de la requête.
            entity_type = None
            entity_id = None
            parts = [p for p in request.url.path.split("/") if p]
            if len(parts) >= 3 and parts[0] == "api" and parts[1] == "v1":
                # On ignore les préfixes de rôle pour garder la ressource.
                resource_parts = [
                    part for part in parts[2:] if part not in ("manager", "admin")
                ]
                if resource_parts and not resource_parts[0].isdigit():
                    entity_type = resource_parts[0]
                    for part in resource_parts[1:]:
                        if part.isdigit():
                            entity_id = int(part)
                            break

            # Ignore les endpoints d'audit pour éviter la récursion.
            if not request.url.path.startswith("/api/v1/audit"):
                async with async_session_maker() as session:
                    await AuditService.log(
                        db=session,
                        action=f"{request.method} {request.url.path}",
                        user_id=user_id,
                        username=username,
                        entity_type=entity_type,
                        entity_id=entity_id,
                        method=request.method,
                        path=str(request.url.path),
                        ip_address=request.client.host if request.client else None,
                        status_code=response.status_code,
                    )
        except Exception:
            pass
    return response


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled application exception", exc_info=exc)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error"},
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "main:app",
        host=settings.backend_host,
        port=settings.backend_port,
        reload=settings.app_debug,
        log_level=settings.log_level.lower(),
    )
