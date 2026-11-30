-- =============================================================================
-- 010_finance_expenses.sql — Catégories et dépenses courantes
-- =============================================================================
-- Catégories personnalisables (avec code comptable optionnel pour l'export) et
-- dépenses courantes rattachées à un portefeuille.
-- Migration idempotente : peut être rejouée sans effet de bord.
-- =============================================================================

CREATE TABLE IF NOT EXISTS fin_categories (
    id SERIAL PRIMARY KEY,
    name VARCHAR(120) NOT NULL,
    category_type VARCHAR(20) NOT NULL DEFAULT 'EXPENSE',
    account_code VARCHAR(20),
    description TEXT,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    is_system BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_fin_categories_type
        CHECK (category_type IN ('EXPENSE', 'INCOME')),
    CONSTRAINT uq_fin_categories_name_type UNIQUE (category_type, name)
);

CREATE INDEX IF NOT EXISTS ix_fin_categories_type
    ON fin_categories (category_type);
CREATE INDEX IF NOT EXISTS ix_fin_categories_active
    ON fin_categories (is_active);

CREATE TABLE IF NOT EXISTS fin_expenses (
    id SERIAL PRIMARY KEY,
    category_id INTEGER NOT NULL
        REFERENCES fin_categories(id) ON DELETE RESTRICT,
    wallet_id INTEGER NOT NULL
        REFERENCES fin_wallets(id) ON DELETE RESTRICT,
    amount NUMERIC(14, 2) NOT NULL,
    expense_date DATE NOT NULL,
    beneficiary VARCHAR(200),
    payment_method VARCHAR(20) NOT NULL DEFAULT 'CASH',
    reference VARCHAR(120),
    description TEXT,
    justification TEXT,
    attachment_url TEXT,
    account_code VARCHAR(20),
    status VARCHAR(20) NOT NULL DEFAULT 'POSTED',
    transaction_id INTEGER NOT NULL UNIQUE
        REFERENCES fin_transactions(id) ON DELETE RESTRICT,
    reversal_transaction_id INTEGER
        REFERENCES fin_transactions(id) ON DELETE SET NULL,
    idempotency_key VARCHAR(160) UNIQUE,
    created_by_id INTEGER,
    created_by_name VARCHAR(120),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_fin_expenses_amount_positive CHECK (amount > 0),
    CONSTRAINT ck_fin_expenses_status
        CHECK (status IN ('POSTED', 'REVERSED')),
    CONSTRAINT ck_fin_expenses_method
        CHECK (payment_method IN ('CASH', 'BANK', 'MOBILE_MONEY', 'CARD', 'OTHER'))
);

CREATE INDEX IF NOT EXISTS ix_fin_expenses_category
    ON fin_expenses (category_id);
CREATE INDEX IF NOT EXISTS ix_fin_expenses_wallet
    ON fin_expenses (wallet_id);
CREATE INDEX IF NOT EXISTS ix_fin_expenses_date
    ON fin_expenses (expense_date);
CREATE INDEX IF NOT EXISTS ix_fin_expenses_status
    ON fin_expenses (status);

-- Catégories proposées au démarrage. Les codes comptables restent vides : ils
-- seront renseignés par l'expert-comptable selon le plan officiel applicable.
INSERT INTO fin_categories (name, category_type, is_system)
VALUES
    ('Loyer', 'EXPENSE', TRUE),
    ('Électricité et eau', 'EXPENSE', TRUE),
    ('Transport et carburant', 'EXPENSE', TRUE),
    ('Fournitures de bureau', 'EXPENSE', TRUE),
    ('Entretien et réparation', 'EXPENSE', TRUE),
    ('Salaires et primes', 'EXPENSE', TRUE),
    ('Téléphone et internet', 'EXPENSE', TRUE),
    ('Publicité et communication', 'EXPENSE', TRUE),
    ('Frais bancaires', 'EXPENSE', TRUE),
    ('Impôts et taxes', 'EXPENSE', TRUE),
    ('Divers', 'EXPENSE', TRUE)
ON CONFLICT (category_type, name) DO NOTHING;
