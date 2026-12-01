-- =============================================================================
-- 012_finance_sales.sql — Suivi des ventes dans la gestion financière
-- =============================================================================
-- Une ligne par vente payée du monolithe. Le module finance ne stocke que les
-- montants finaux validés par la caisse :
--   paid_amount           part encaissée (portefeuille)
--   client_credit_amount  part laissée à crédit au client
--   insurance_amount      part due par l'assureur
-- Aucune clé étrangère vers ``sales`` : l'identifiant externe suffit.
-- Migration idempotente : peut être rejouée sans effet de bord.
-- =============================================================================

CREATE TABLE IF NOT EXISTS fin_sales (
    id SERIAL PRIMARY KEY,
    sale_external_id INTEGER NOT NULL,
    sale_number VARCHAR(50) NOT NULL,
    customer_external_id INTEGER,
    customer_name VARCHAR(200),
    insurer_external_id INTEGER,
    insurer_name VARCHAR(200),
    payment_method VARCHAR(20) NOT NULL,
    payment_reference VARCHAR(120),
    sale_date DATE NOT NULL,
    total_amount NUMERIC(14, 2) NOT NULL,
    paid_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
    client_credit_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
    insurance_amount NUMERIC(14, 2) NOT NULL DEFAULT 0,
    wallet_id INTEGER
        REFERENCES fin_wallets(id) ON DELETE SET NULL,
    receipt_transaction_id INTEGER
        REFERENCES fin_transactions(id) ON DELETE SET NULL,
    client_receivable_id INTEGER
        REFERENCES fin_receivables(id) ON DELETE SET NULL,
    insurer_receivable_id INTEGER
        REFERENCES fin_receivables(id) ON DELETE SET NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'POSTED',
    source VARCHAR(20) NOT NULL DEFAULT 'LIVE',
    created_by_id INTEGER,
    created_by_name VARCHAR(120),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_fin_sales_status
        CHECK (status IN ('POSTED', 'REVERSED')),
    CONSTRAINT ck_fin_sales_source
        CHECK (source IN ('LIVE', 'BACKFILL')),
    CONSTRAINT ck_fin_sales_payment_method
        CHECK (payment_method IN ('CASH', 'BANK', 'MOBILE_MONEY', 'CARD', 'OTHER', 'CREDIT')),
    CONSTRAINT ck_fin_sales_total_positive
        CHECK (total_amount > 0),
    CONSTRAINT ck_fin_sales_paid_positive
        CHECK (paid_amount >= 0),
    CONSTRAINT ck_fin_sales_credit_positive
        CHECK (client_credit_amount >= 0),
    CONSTRAINT ck_fin_sales_insurance_positive
        CHECK (insurance_amount >= 0),
    CONSTRAINT ck_fin_sales_amounts_formula
        CHECK (paid_amount + client_credit_amount + insurance_amount = total_amount),
    CONSTRAINT uq_fin_sales_external_id
        UNIQUE (sale_external_id)
);

CREATE INDEX IF NOT EXISTS ix_fin_sales_sale_external_id
    ON fin_sales (sale_external_id);
CREATE INDEX IF NOT EXISTS ix_fin_sales_sale_number
    ON fin_sales (sale_number);
CREATE INDEX IF NOT EXISTS ix_fin_sales_customer_external
    ON fin_sales (customer_external_id);
CREATE INDEX IF NOT EXISTS ix_fin_sales_insurer_external
    ON fin_sales (insurer_external_id);
CREATE INDEX IF NOT EXISTS ix_fin_sales_payment_method
    ON fin_sales (payment_method);
CREATE INDEX IF NOT EXISTS ix_fin_sales_sale_date
    ON fin_sales (sale_date);
CREATE INDEX IF NOT EXISTS ix_fin_sales_status
    ON fin_sales (status);
CREATE INDEX IF NOT EXISTS ix_fin_sales_source
    ON fin_sales (source);
