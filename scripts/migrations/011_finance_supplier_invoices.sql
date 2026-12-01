-- =============================================================================
-- 011_finance_supplier_invoices.sql — Factures fournisseurs et paiements
-- =============================================================================
-- Reconnaissance d'une dette fournisseur, règlements partiels et annulation.
-- Migration idempotente : peut être rejouée sans effet de bord.
-- =============================================================================

CREATE TABLE IF NOT EXISTS fin_supplier_invoices (
    id SERIAL PRIMARY KEY,
    supplier_external_id INTEGER,
    supplier_name VARCHAR(200) NOT NULL,
    supplier_phone VARCHAR(50),
    reference VARCHAR(120),
    description TEXT,
    source_module VARCHAR(40),
    external_ref VARCHAR(120),
    original_amount NUMERIC(14, 2) NOT NULL,
    paid_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
    outstanding_amount NUMERIC(14, 2) NOT NULL,
    issue_date DATE NOT NULL,
    due_date DATE,
    status VARCHAR(20) NOT NULL DEFAULT 'OPEN',
    account_code VARCHAR(20),
    notes TEXT,
    recognition_transaction_id INTEGER NOT NULL UNIQUE
        REFERENCES fin_transactions(id) ON DELETE RESTRICT,
    cancelled_transaction_id INTEGER
        REFERENCES fin_transactions(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_fin_supplier_invoices_status
        CHECK (status IN ('OPEN', 'PARTIAL', 'PAID', 'CANCELLED')),
    CONSTRAINT ck_fin_supplier_invoices_original_positive
        CHECK (original_amount > 0),
    CONSTRAINT ck_fin_supplier_invoices_paid_positive
        CHECK (paid_amount >= 0),
    CONSTRAINT ck_fin_supplier_invoices_within_original
        CHECK (paid_amount <= original_amount),
    CONSTRAINT ck_fin_supplier_invoices_outstanding_formula
        CHECK (outstanding_amount = original_amount - paid_amount),
    CONSTRAINT uq_fin_supplier_invoices_external_ref
        UNIQUE (source_module, external_ref)
);

CREATE INDEX IF NOT EXISTS ix_fin_supplier_invoices_supplier_external
    ON fin_supplier_invoices (supplier_external_id);
CREATE INDEX IF NOT EXISTS ix_fin_supplier_invoices_supplier_name
    ON fin_supplier_invoices (supplier_name);
CREATE INDEX IF NOT EXISTS ix_fin_supplier_invoices_source_module
    ON fin_supplier_invoices (source_module);
CREATE INDEX IF NOT EXISTS ix_fin_supplier_invoices_issue_date
    ON fin_supplier_invoices (issue_date);
CREATE INDEX IF NOT EXISTS ix_fin_supplier_invoices_due_date
    ON fin_supplier_invoices (due_date);
CREATE INDEX IF NOT EXISTS ix_fin_supplier_invoices_status
    ON fin_supplier_invoices (status);

CREATE TABLE IF NOT EXISTS fin_supplier_payments (
    id SERIAL PRIMARY KEY,
    invoice_id INTEGER NOT NULL
        REFERENCES fin_supplier_invoices(id) ON DELETE CASCADE,
    wallet_id INTEGER NOT NULL
        REFERENCES fin_wallets(id) ON DELETE RESTRICT,
    amount NUMERIC(14, 2) NOT NULL,
    payment_date DATE NOT NULL,
    method VARCHAR(20) NOT NULL DEFAULT 'CASH',
    reference VARCHAR(120),
    notes TEXT,
    transaction_id INTEGER NOT NULL UNIQUE
        REFERENCES fin_transactions(id) ON DELETE RESTRICT,
    idempotency_key VARCHAR(160) UNIQUE,
    created_by_id INTEGER,
    created_by_name VARCHAR(120),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_fin_supplier_payments_amount_positive
        CHECK (amount > 0),
    CONSTRAINT ck_fin_supplier_payments_method
        CHECK (method IN ('CASH', 'BANK', 'MOBILE_MONEY', 'CARD', 'OTHER'))
);

CREATE INDEX IF NOT EXISTS ix_fin_supplier_payments_invoice
    ON fin_supplier_payments (invoice_id);
CREATE INDEX IF NOT EXISTS ix_fin_supplier_payments_wallet
    ON fin_supplier_payments (wallet_id);
CREATE INDEX IF NOT EXISTS ix_fin_supplier_payments_date
    ON fin_supplier_payments (payment_date);
