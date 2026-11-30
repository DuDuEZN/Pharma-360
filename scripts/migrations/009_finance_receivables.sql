-- =============================================================================
-- 009_finance_receivables.sql — Créances et encaissements
-- =============================================================================
-- Créances clients / assureurs / autres, encaissements partiels et retenues.
-- Migration idempotente : peut être rejouée sans effet de bord.
-- =============================================================================

CREATE TABLE IF NOT EXISTS fin_receivables (
    id SERIAL PRIMARY KEY,
    receivable_type VARCHAR(20) NOT NULL,
    debtor_kind VARCHAR(20) NOT NULL,
    debtor_external_id INTEGER,
    debtor_name VARCHAR(200) NOT NULL,
    debtor_phone VARCHAR(50),
    reference VARCHAR(120),
    description TEXT,
    source_module VARCHAR(40),
    external_ref VARCHAR(120),
    original_amount NUMERIC(14, 2) NOT NULL,
    collected_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
    written_off_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
    outstanding_amount NUMERIC(14, 2) NOT NULL,
    issue_date DATE NOT NULL,
    due_date DATE,
    status VARCHAR(20) NOT NULL DEFAULT 'OPEN',
    account_code VARCHAR(20),
    notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_fin_receivables_type
        CHECK (receivable_type IN ('CLIENT', 'INSURER', 'OTHER')),
    CONSTRAINT ck_fin_receivables_status
        CHECK (status IN ('OPEN', 'PARTIAL', 'PAID', 'CANCELLED')),
    CONSTRAINT ck_fin_receivables_original_positive CHECK (original_amount > 0),
    CONSTRAINT ck_fin_receivables_collected_positive CHECK (collected_amount >= 0),
    CONSTRAINT ck_fin_receivables_written_off_positive CHECK (written_off_amount >= 0),
    CONSTRAINT ck_fin_receivables_within_original
        CHECK (collected_amount + written_off_amount <= original_amount),
    CONSTRAINT ck_fin_receivables_outstanding_formula
        CHECK (outstanding_amount = original_amount - collected_amount - written_off_amount),
    CONSTRAINT uq_fin_receivables_external_ref UNIQUE (source_module, external_ref)
);

CREATE INDEX IF NOT EXISTS ix_fin_receivables_type ON fin_receivables (receivable_type);
CREATE INDEX IF NOT EXISTS ix_fin_receivables_status ON fin_receivables (status);
CREATE INDEX IF NOT EXISTS ix_fin_receivables_due_date ON fin_receivables (due_date);
CREATE INDEX IF NOT EXISTS ix_fin_receivables_issue_date ON fin_receivables (issue_date);
CREATE INDEX IF NOT EXISTS ix_fin_receivables_debtor
    ON fin_receivables (debtor_external_id);
CREATE INDEX IF NOT EXISTS ix_fin_receivables_source
    ON fin_receivables (source_module);

CREATE TABLE IF NOT EXISTS fin_receivable_collections (
    id SERIAL PRIMARY KEY,
    receivable_id INTEGER NOT NULL
        REFERENCES fin_receivables(id) ON DELETE CASCADE,
    wallet_id INTEGER REFERENCES fin_wallets(id) ON DELETE RESTRICT,
    amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
    write_off_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
    collection_date DATE NOT NULL,
    method VARCHAR(20) NOT NULL DEFAULT 'CASH',
    reference VARCHAR(120),
    notes TEXT,
    transaction_id INTEGER NOT NULL UNIQUE
        REFERENCES fin_transactions(id) ON DELETE RESTRICT,
    idempotency_key VARCHAR(160) UNIQUE,
    created_by_id INTEGER,
    created_by_name VARCHAR(120),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_fin_collections_amount_positive CHECK (amount >= 0),
    CONSTRAINT ck_fin_collections_write_off_positive CHECK (write_off_amount >= 0),
    CONSTRAINT ck_fin_collections_not_empty CHECK (amount + write_off_amount > 0),
    CONSTRAINT ck_fin_collections_method
        CHECK (method IN ('CASH', 'BANK', 'MOBILE_MONEY', 'CARD', 'OTHER', 'WRITE_OFF'))
);

CREATE INDEX IF NOT EXISTS ix_fin_collections_receivable
    ON fin_receivable_collections (receivable_id);
CREATE INDEX IF NOT EXISTS ix_fin_collections_wallet
    ON fin_receivable_collections (wallet_id);
CREATE INDEX IF NOT EXISTS ix_fin_collections_date
    ON fin_receivable_collections (collection_date);
