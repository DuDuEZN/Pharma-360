-- =============================================================================
-- 008_finance.sql — Socle du module Gestion Financière & Trésorerie
-- =============================================================================
-- Tables préfixées ``fin_``, sans clé étrangère vers les tables du monolithe :
-- le module reste détachable et peut être activé par licence.
-- Migration idempotente : peut être rejouée sans effet de bord.
-- =============================================================================

-- ------------------------------------------------------------------ portefeuilles
CREATE TABLE IF NOT EXISTS fin_wallets (
    id SERIAL PRIMARY KEY,
    name VARCHAR(120) NOT NULL UNIQUE,
    wallet_type VARCHAR(20) NOT NULL,
    currency VARCHAR(3) NOT NULL DEFAULT 'XOF',
    opening_balance NUMERIC(14, 2) NOT NULL DEFAULT 0,
    current_balance NUMERIC(14, 2) NOT NULL DEFAULT 0,
    allow_negative BOOLEAN NOT NULL DEFAULT FALSE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    account_code VARCHAR(20),
    description TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_fin_wallets_type
        CHECK (wallet_type IN ('CASH', 'SAFE', 'BANK', 'MOBILE_MONEY', 'OTHER')),
    CONSTRAINT ck_fin_wallets_opening_positive CHECK (opening_balance >= 0),
    CONSTRAINT ck_fin_wallets_no_negative
        CHECK (allow_negative = TRUE OR current_balance >= 0)
);

CREATE INDEX IF NOT EXISTS ix_fin_wallets_type ON fin_wallets (wallet_type);
CREATE INDEX IF NOT EXISTS ix_fin_wallets_active ON fin_wallets (is_active);

-- ---------------------------------------------------------------------- journal
CREATE TABLE IF NOT EXISTS fin_transactions (
    id SERIAL PRIMARY KEY,
    transaction_type VARCHAR(40) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'POSTED',
    occurred_on DATE NOT NULL,
    description TEXT,
    total_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
    idempotency_key VARCHAR(160) UNIQUE,
    reversal_of_id INTEGER REFERENCES fin_transactions(id) ON DELETE SET NULL,
    metadata JSONB,
    created_by_id INTEGER,
    created_by_name VARCHAR(120),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_fin_transactions_status CHECK (status IN ('POSTED', 'REVERSED')),
    CONSTRAINT ck_fin_transactions_total_positive CHECK (total_amount >= 0)
);

CREATE INDEX IF NOT EXISTS ix_fin_transactions_type ON fin_transactions (transaction_type);
CREATE INDEX IF NOT EXISTS ix_fin_transactions_status ON fin_transactions (status);
CREATE INDEX IF NOT EXISTS ix_fin_transactions_date ON fin_transactions (occurred_on);

CREATE TABLE IF NOT EXISTS fin_transaction_lines (
    id SERIAL PRIMARY KEY,
    transaction_id INTEGER NOT NULL REFERENCES fin_transactions(id) ON DELETE CASCADE,
    account_kind VARCHAR(30) NOT NULL,
    direction VARCHAR(3) NOT NULL,
    amount NUMERIC(14, 2) NOT NULL,
    wallet_id INTEGER REFERENCES fin_wallets(id) ON DELETE RESTRICT,
    account_code VARCHAR(20),
    label VARCHAR(255),
    reference_type VARCHAR(40),
    reference_id INTEGER,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_fin_lines_amount_positive CHECK (amount > 0),
    CONSTRAINT ck_fin_lines_direction CHECK (direction IN ('IN', 'OUT'))
);

CREATE INDEX IF NOT EXISTS ix_fin_lines_transaction ON fin_transaction_lines (transaction_id);
CREATE INDEX IF NOT EXISTS ix_fin_lines_wallet ON fin_transaction_lines (wallet_id);

-- -------------------------------------------------------------------- transferts
CREATE TABLE IF NOT EXISTS fin_transfers (
    id SERIAL PRIMARY KEY,
    from_wallet_id INTEGER NOT NULL REFERENCES fin_wallets(id) ON DELETE RESTRICT,
    to_wallet_id INTEGER NOT NULL REFERENCES fin_wallets(id) ON DELETE RESTRICT,
    amount NUMERIC(14, 2) NOT NULL,
    fee_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
    fee_account_code VARCHAR(20),
    transfer_date DATE NOT NULL,
    reference VARCHAR(100),
    notes TEXT,
    status VARCHAR(20) NOT NULL DEFAULT 'POSTED',
    transaction_id INTEGER NOT NULL UNIQUE REFERENCES fin_transactions(id) ON DELETE RESTRICT,
    cancelled_transaction_id INTEGER REFERENCES fin_transactions(id) ON DELETE SET NULL,
    created_by_id INTEGER,
    created_by_name VARCHAR(120),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_fin_transfers_amount_positive CHECK (amount > 0),
    CONSTRAINT ck_fin_transfers_fee_positive CHECK (fee_amount >= 0),
    CONSTRAINT ck_fin_transfers_distinct_wallets CHECK (from_wallet_id <> to_wallet_id),
    CONSTRAINT ck_fin_transfers_status CHECK (status IN ('POSTED', 'CANCELLED'))
);

CREATE INDEX IF NOT EXISTS ix_fin_transfers_date ON fin_transfers (transfer_date);
CREATE INDEX IF NOT EXISTS ix_fin_transfers_status ON fin_transfers (status);
CREATE INDEX IF NOT EXISTS ix_fin_transfers_from ON fin_transfers (from_wallet_id);
CREATE INDEX IF NOT EXISTS ix_fin_transfers_to ON fin_transfers (to_wallet_id);

-- ---------------------------------------------------------------- idempotence
CREATE TABLE IF NOT EXISTS fin_integration_events (
    id SERIAL PRIMARY KEY,
    direction VARCHAR(20) NOT NULL DEFAULT 'INTERNAL',
    event_type VARCHAR(60) NOT NULL,
    idempotency_key VARCHAR(160) NOT NULL UNIQUE,
    payload_hash VARCHAR(64) NOT NULL,
    payload JSONB,
    status VARCHAR(20) NOT NULL DEFAULT 'PROCESSING',
    resource_type VARCHAR(40),
    resource_id INTEGER,
    error TEXT,
    received_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    processed_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS ix_fin_integration_events_type ON fin_integration_events (event_type);
CREATE INDEX IF NOT EXISTS ix_fin_integration_events_status ON fin_integration_events (status);

-- ---------------------------------------------------------------- configuration
CREATE TABLE IF NOT EXISTS fin_settings (
    key VARCHAR(80) PRIMARY KEY,
    value JSONB,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ---------------------------------------------------------------------- audit
CREATE TABLE IF NOT EXISTS fin_activity_log (
    id SERIAL PRIMARY KEY,
    actor_id INTEGER,
    actor_name VARCHAR(120),
    action VARCHAR(60) NOT NULL,
    entity VARCHAR(40) NOT NULL,
    entity_id INTEGER,
    metadata JSONB,
    transaction_id INTEGER,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_fin_activity_log_action ON fin_activity_log (action);
CREATE INDEX IF NOT EXISTS ix_fin_activity_log_entity ON fin_activity_log (entity, entity_id);

-- =============================================================================
-- Permissions RBAC (idempotent : ne réécrit jamais les personnalisations)
-- =============================================================================
INSERT INTO permissions (name, description, category) VALUES
    ('finance.read', 'Consulter la gestion financière', 'Finance'),
    ('finance.write', 'Enregistrer des opérations financières', 'Finance'),
    ('finance.admin', 'Administrer les paramètres financiers', 'Finance')
ON CONFLICT (name) DO NOTHING;

INSERT INTO role_permissions (role_id, permission_id)
SELECT r.id, p.id
FROM roles r
CROSS JOIN permissions p
WHERE r.name = 'admin'
  AND p.name IN ('finance.read', 'finance.write', 'finance.admin')
ON CONFLICT (role_id, permission_id) DO NOTHING;

INSERT INTO role_permissions (role_id, permission_id)
SELECT r.id, p.id
FROM roles r
CROSS JOIN permissions p
WHERE r.name = 'manager'
  AND p.name IN ('finance.read', 'finance.write')
ON CONFLICT (role_id, permission_id) DO NOTHING;
