-- =============================================================================
-- PHARMACIE 360° - Script d'Initialisation de la Base de Données
-- =============================================================================
-- Version: 1.0.0
-- Date: 2025-01-06
-- Auteur: Superviseur (Agent Architecte)
-- Tâche: ARCH-002 (Modèle de Données PostgreSQL)
-- =============================================================================

-- NOTE: la base de données est créée par l'image postgres via POSTGRES_DB.
-- Ce script s'exécute donc directement dedans (pas de CREATE DATABASE / \c ici :
-- avec ON_ERROR_STOP=1 de l'entrypoint, cela interromprait toute l'initialisation).

-- Ce script crée toutes les tables, index et triggers nécessaires pour
-- la plateforme Pharmacie 360°. Il est exécuté automatiquement au
-- premier démarrage de PostgreSQL via docker-compose.

-- =============================================================================
-- 1. EXTENSIONS
-- =============================================================================

-- Extension UUID : OPTIONNELLE. Pharma 360 n'utilise pas uuid_generate_v4()
-- (les cles sont des SERIAL), donc l'absence du paquet contrib ne doit pas
-- bloquer l'initialisation du schema.
DO $do$
BEGIN
    BEGIN
        CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
    EXCEPTION WHEN OTHERS THEN
        RAISE NOTICE 'Extension uuid-ossp indisponible : ignoree (non requise par Pharma 360).';
    END;
END
$do$;

-- =============================================================================
-- 2. FONCTIONS UTILITAIRES
-- =============================================================================

-- Fonction pour mettre à jour automatiquement le champ updated_at
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ language 'plpgsql';

-- =============================================================================
-- 3. CRÉATION DES TABLES (dans l'ordre des dépendances)
-- =============================================================================

-- 3.1. Table: categories (pas de dépendances)
-- Description: Catégories de produits (ex: Antipaludéens, Antibiotiques)
CREATE TABLE IF NOT EXISTS categories (
    id SERIAL PRIMARY KEY,
    name VARCHAR(50) UNIQUE NOT NULL,
    description TEXT,
    parent_id INTEGER REFERENCES categories(id) ON DELETE SET NULL,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 3.2. Table: suppliers (pas de dépendances)
-- Description: Fournisseurs de produits
CREATE TABLE IF NOT EXISTS suppliers (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    contact VARCHAR(100),
    email VARCHAR(100),
    phone VARCHAR(20),
    address TEXT,
    city VARCHAR(50),
    country VARCHAR(50) DEFAULT 'Bénin',
    tax_id VARCHAR(50),
    payment_terms TEXT,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 3.3. Table: customers (pas de dépendances)
-- Description: Clients (optionnel pour fidélisation)
CREATE TABLE IF NOT EXISTS customers (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    contact VARCHAR(100),
    email VARCHAR(100),
    phone VARCHAR(20),
    address TEXT,
    city VARCHAR(50),
    country VARCHAR(50) DEFAULT 'Bénin',
    tax_id VARCHAR(50),
    loyalty_points INTEGER DEFAULT 0,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 3.4. Table: users (pas de dépendances)
-- Description: Utilisateurs du système avec RBAC
CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    username VARCHAR(50) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    email VARCHAR(100) UNIQUE NOT NULL,
    full_name VARCHAR(100),
    role VARCHAR(20) NOT NULL 
        CHECK (role IN ('admin', 'seller', 'cashier', 'manager')),
    is_active BOOLEAN DEFAULT TRUE,
    last_login TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 3.5. Table: products (dépend de categories)
-- Description: Produits (médicaments, matériel médical)
CREATE TABLE IF NOT EXISTS products (
    id SERIAL PRIMARY KEY,
    name VARCHAR(200) NOT NULL,
    dci VARCHAR(100),  -- Denomination Commune Internationale
    code VARCHAR(50) UNIQUE,
    barcode VARCHAR(50) UNIQUE,
    category_id INTEGER REFERENCES categories(id) ON DELETE SET NULL,
    description TEXT,
    price DECIMAL(10, 2) NOT NULL DEFAULT 0,
    cost_price DECIMAL(10, 2) DEFAULT 0,
    stock_min INTEGER DEFAULT 0,
    stock_max INTEGER DEFAULT 100,
    unit VARCHAR(20) DEFAULT 'unité',
    manufacturer VARCHAR(100),
    is_active BOOLEAN DEFAULT TRUE,
    requires_prescription BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 3.6. Table: invoices (dépend de suppliers)
-- Description: Factures d'achat des fournisseurs
CREATE TABLE IF NOT EXISTS invoices (
    id SERIAL PRIMARY KEY,
    invoice_number VARCHAR(50) UNIQUE NOT NULL,
    supplier_id INTEGER NOT NULL REFERENCES suppliers(id) ON DELETE CASCADE,
    date DATE NOT NULL DEFAULT CURRENT_DATE,
    due_date DATE,
    subtotal DECIMAL(12, 2) NOT NULL DEFAULT 0,
    tax_amount DECIMAL(10, 2) NOT NULL DEFAULT 0,
    discount DECIMAL(10, 2) NOT NULL DEFAULT 0,
    total_final DECIMAL(12, 2) NOT NULL DEFAULT 0,
    status VARCHAR(20) NOT NULL DEFAULT 'draft' 
        CHECK (status IN ('draft', 'pending', 'paid', 'cancelled')),
    payment_method VARCHAR(50),
    payment_date DATE,
    file_path VARCHAR(255),  -- Chemin vers le fichier PDF/OCR
    ocr_processed BOOLEAN DEFAULT FALSE,
    ocr_data JSONB,  -- Données extraites par OCR
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 3.6b. Table: cash_sessions (dépend de users)
-- Description: Sessions de caisse (ouverture, clôture, rapport d'écart)
CREATE TABLE IF NOT EXISTS cash_sessions (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    status VARCHAR(20) NOT NULL DEFAULT 'open'
        CHECK (status IN ('open', 'closed')),
    opening_amount DECIMAL(12, 2) NOT NULL DEFAULT 0,
    closing_amount DECIMAL(12, 2),
    cash_sales DECIMAL(12, 2) NOT NULL DEFAULT 0,
    total_sales DECIMAL(12, 2) NOT NULL DEFAULT 0,
    sales_count INTEGER NOT NULL DEFAULT 0,
    cash_sales_count INTEGER NOT NULL DEFAULT 0,
    actual_revenue DECIMAL(12, 2),
    difference DECIMAL(12, 2),
    opening_at TIMESTAMPTZ NOT NULL,
    closing_at TIMESTAMPTZ,
    notes TEXT,
    closing_notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_cash_sessions_user ON cash_sessions(user_id);
CREATE INDEX IF NOT EXISTS idx_cash_sessions_status ON cash_sessions(status);
CREATE INDEX IF NOT EXISTS idx_cash_sessions_opening ON cash_sessions(opening_at);
CREATE UNIQUE INDEX IF NOT EXISTS uq_cash_sessions_one_open_per_user
    ON cash_sessions (user_id) WHERE status = 'open';

-- 3.7. Table: batches (dépend de products, suppliers, invoices)
-- Description: LOTS - CŒUR DU SYSTÈME FEFO/FIFO
CREATE TABLE IF NOT EXISTS batches (
    id SERIAL PRIMARY KEY,
    product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    batch_number VARCHAR(50) UNIQUE NOT NULL,
    expiry_date DATE NOT NULL,
    quantity INTEGER NOT NULL DEFAULT 0,
    initial_quantity INTEGER NOT NULL DEFAULT 0,
    location VARCHAR(50),
    received_date DATE NOT NULL DEFAULT CURRENT_DATE,
    supplier_id INTEGER REFERENCES suppliers(id) ON DELETE SET NULL,
    cost_price DECIMAL(10, 2) NOT NULL DEFAULT 0,
    selling_price DECIMAL(10, 2) NOT NULL DEFAULT 0,
    purchase_invoice_id INTEGER REFERENCES invoices(id) ON DELETE SET NULL,
    status VARCHAR(20) DEFAULT 'active' 
        CHECK (status IN ('active', 'expired', 'returned', 'damaged')),
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 3.8. Table: sales (dépend de users, customers)
-- Description: Ventes réalisées
CREATE TABLE IF NOT EXISTS sales (
    id SERIAL PRIMARY KEY,
    sale_number VARCHAR(50) UNIQUE NOT NULL,
    customer_id INTEGER REFERENCES customers(id) ON DELETE SET NULL,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    status VARCHAR(20) NOT NULL DEFAULT 'pending' 
        CHECK (status IN ('pending', 'paid', 'cancelled', 'refunded')),
    subtotal DECIMAL(12, 2) NOT NULL DEFAULT 0,
    tax_amount DECIMAL(10, 2) NOT NULL DEFAULT 0,
    discount DECIMAL(10, 2) NOT NULL DEFAULT 0,
    total DECIMAL(12, 2) NOT NULL DEFAULT 0,
    payment_method VARCHAR(50),
    payment_reference VARCHAR(100),  -- Référence de paiement
    payment_date TIMESTAMP,
    cash_session_id INTEGER REFERENCES cash_sessions(id) ON DELETE SET NULL,
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 3.9. Table: sale_items (dépend de sales, batches, products)
-- Description: Articles vendus (avec traçabilité FEFO)
CREATE TABLE IF NOT EXISTS sale_items (
    id SERIAL PRIMARY KEY,
    sale_id INTEGER NOT NULL REFERENCES sales(id) ON DELETE CASCADE,
    batch_id INTEGER NOT NULL REFERENCES batches(id) ON DELETE CASCADE,
    product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    quantity INTEGER NOT NULL,
    unit_price DECIMAL(10, 2) NOT NULL,
    total_price DECIMAL(12, 2) NOT NULL,
    expiry_date DATE,  -- Date de péremption au moment de la vente
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 3.10. Table: returns (dépend de batches, products, users)
-- Description: Retours (fournisseur, péremption, casse)
CREATE TABLE IF NOT EXISTS returns (
    id SERIAL PRIMARY KEY,
    return_number VARCHAR(50) UNIQUE NOT NULL,
    batch_id INTEGER NOT NULL REFERENCES batches(id) ON DELETE CASCADE,
    product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    quantity INTEGER NOT NULL,
    reason VARCHAR(50) NOT NULL 
        CHECK (reason IN ('supplier', 'expiry', 'damage', 'other')),
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 3.11. Table: movements (dépend de products, batches, users)
-- Description: TABLE D'AUDIT - Traçabilité complète des mouvements de stock
CREATE TABLE IF NOT EXISTS movements (
    id SERIAL PRIMARY KEY,
    type VARCHAR(20) NOT NULL 
        CHECK (type IN ('purchase', 'sale', 'return', 'adjustment', 'expiry')),
    reference_id INTEGER NOT NULL,  -- ID de la table de référence
    reference_type VARCHAR(20) NOT NULL 
        CHECK (reference_type IN ('batch', 'sale', 'return', 'invoice')),
    product_id INTEGER REFERENCES products(id) ON DELETE CASCADE,
    batch_id INTEGER REFERENCES batches(id) ON DELETE SET NULL,
    old_quantity INTEGER NOT NULL,
    new_quantity INTEGER NOT NULL,
    quantity_change INTEGER NOT NULL,  -- = new_quantity - old_quantity
    user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- -----------------------------------------------------------------------------
-- Compléments de schéma : éléments attendus par les modèles SQLAlchemy
-- -----------------------------------------------------------------------------

-- Fournisseur principal d'un produit (Product.supplier_id)
ALTER TABLE products
    ADD COLUMN IF NOT EXISTS supplier_id INTEGER REFERENCES suppliers(id) ON DELETE SET NULL;
CREATE INDEX IF NOT EXISTS ix_products_supplier_id ON products(supplier_id);

-- Historique des ventes (modèle SaleHistory)
CREATE TABLE IF NOT EXISTS sale_history (
    id SERIAL PRIMARY KEY,
    sale_id INTEGER NOT NULL REFERENCES sales(id) ON DELETE CASCADE,
    sale_number VARCHAR(50) NOT NULL,
    product_id INTEGER REFERENCES products(id) ON DELETE SET NULL,
    product_name VARCHAR(200) NOT NULL,
    batch_id INTEGER REFERENCES batches(id) ON DELETE SET NULL,
    batch_number VARCHAR(50),
    quantity INTEGER NOT NULL,
    unit_price NUMERIC(10, 2) NOT NULL,
    total_price NUMERIC(12, 2) NOT NULL,
    sale_date TIMESTAMP WITH TIME ZONE NOT NULL,
    sale_day DATE NOT NULL,
    cashier_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    cashier_name VARCHAR(100),
    customer_id INTEGER REFERENCES customers(id) ON DELETE SET NULL,
    customer_name VARCHAR(200),
    payment_method VARCHAR(50),
    notes TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_sale_history_batch_id ON sale_history(batch_id);
CREATE INDEX IF NOT EXISTS ix_sale_history_product_id ON sale_history(product_id);
CREATE INDEX IF NOT EXISTS ix_sale_history_sale_date ON sale_history(sale_date);
CREATE INDEX IF NOT EXISTS ix_sale_history_sale_day ON sale_history(sale_day);
CREATE INDEX IF NOT EXISTS ix_sale_history_sale_id ON sale_history(sale_id);
CREATE INDEX IF NOT EXISTS ix_sale_history_sale_number ON sale_history(sale_number);

-- Rapports générés (modèle Report)
CREATE TABLE IF NOT EXISTS reports (
    id SERIAL PRIMARY KEY,
    report_type VARCHAR(50) NOT NULL,
    title VARCHAR(200) NOT NULL,
    description TEXT,
    generated_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    parameters TEXT NOT NULL,
    file_path VARCHAR(500),
    file_format VARCHAR(10),
    data_range_start DATE,
    data_range_end DATE,
    total_records INTEGER NOT NULL,
    total_amount NUMERIC(12, 2) NOT NULL,
    status VARCHAR(20) NOT NULL,
    generated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_reports_data_range_end ON reports(data_range_end);
CREATE INDEX IF NOT EXISTS ix_reports_data_range_start ON reports(data_range_start);
CREATE INDEX IF NOT EXISTS ix_reports_generated_at ON reports(generated_at);
CREATE INDEX IF NOT EXISTS ix_reports_generated_by ON reports(generated_by);
CREATE INDEX IF NOT EXISTS ix_reports_report_type ON reports(report_type);
CREATE INDEX IF NOT EXISTS ix_reports_status ON reports(status);

-- =============================================================================
-- 4. CRÉATION DES INDEX (Optimisation des requêtes)
-- =============================================================================

-- Index pour users
CREATE INDEX IF NOT EXISTS idx_users_username ON users(username);
CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);
CREATE INDEX IF NOT EXISTS idx_users_role ON users(role);

-- Index pour categories
CREATE INDEX IF NOT EXISTS idx_categories_name ON categories(name);
CREATE INDEX IF NOT EXISTS idx_categories_parent ON categories(parent_id);

-- Index pour products
CREATE INDEX IF NOT EXISTS idx_products_name ON products(name);
CREATE INDEX IF NOT EXISTS idx_products_barcode ON products(barcode);
CREATE INDEX IF NOT EXISTS idx_products_category ON products(category_id);
CREATE INDEX IF NOT EXISTS idx_products_dci ON products(dci);
CREATE INDEX IF NOT EXISTS idx_products_manufacturer ON products(manufacturer);

-- Index pour suppliers
CREATE INDEX IF NOT EXISTS idx_suppliers_name ON suppliers(name);
CREATE INDEX IF NOT EXISTS idx_suppliers_email ON suppliers(email);
CREATE INDEX IF NOT EXISTS idx_suppliers_phone ON suppliers(phone);

-- ⭐ INDEX CRITIQUES POUR FEFO/FIFO ⭐
CREATE INDEX IF NOT EXISTS idx_batches_product_id ON batches(product_id);
CREATE INDEX IF NOT EXISTS idx_batches_expiry_date ON batches(expiry_date);
CREATE INDEX IF NOT EXISTS idx_batches_quantity ON batches(quantity) WHERE quantity > 0;
CREATE INDEX IF NOT EXISTS idx_batches_status ON batches(status);
CREATE INDEX IF NOT EXISTS idx_batches_product_expiry ON batches(product_id, expiry_date);
CREATE INDEX IF NOT EXISTS idx_batches_active_quantity ON batches(product_id, quantity, expiry_date) 
    WHERE quantity > 0 AND status = 'active';

-- Index pour invoices
CREATE INDEX IF NOT EXISTS idx_invoices_number ON invoices(invoice_number);
CREATE INDEX IF NOT EXISTS idx_invoices_supplier ON invoices(supplier_id);
CREATE INDEX IF NOT EXISTS idx_invoices_date ON invoices(date);
CREATE INDEX IF NOT EXISTS idx_invoices_status ON invoices(status);
CREATE INDEX IF NOT EXISTS idx_invoices_due_date ON invoices(due_date);

-- Index pour sales
CREATE INDEX IF NOT EXISTS idx_sales_number ON sales(sale_number);
CREATE INDEX IF NOT EXISTS idx_sales_user ON sales(user_id);
CREATE INDEX IF NOT EXISTS idx_sales_customer ON sales(customer_id);
CREATE INDEX IF NOT EXISTS idx_sales_status ON sales(status);
CREATE INDEX IF NOT EXISTS idx_sales_date ON sales(created_at);
CREATE INDEX IF NOT EXISTS idx_sales_cash_session ON sales(cash_session_id);

-- Index pour sale_items
CREATE INDEX IF NOT EXISTS idx_sale_items_sale ON sale_items(sale_id);
CREATE INDEX IF NOT EXISTS idx_sale_items_batch ON sale_items(batch_id);
CREATE INDEX IF NOT EXISTS idx_sale_items_product ON sale_items(product_id);

-- Index pour returns
CREATE INDEX IF NOT EXISTS idx_returns_batch ON returns(batch_id);
CREATE INDEX IF NOT EXISTS idx_returns_product ON returns(product_id);
CREATE INDEX IF NOT EXISTS idx_returns_user ON returns(user_id);
CREATE INDEX IF NOT EXISTS idx_returns_date ON returns(created_at);
CREATE INDEX IF NOT EXISTS idx_returns_reason ON returns(reason);

-- Index pour movements
CREATE INDEX IF NOT EXISTS idx_movements_reference ON movements(reference_id, reference_type);
CREATE INDEX IF NOT EXISTS idx_movements_product ON movements(product_id);
CREATE INDEX IF NOT EXISTS idx_movements_batch ON movements(batch_id);
CREATE INDEX IF NOT EXISTS idx_movements_user ON movements(user_id);
CREATE INDEX IF NOT EXISTS idx_movements_date ON movements(created_at);
CREATE INDEX IF NOT EXISTS idx_movements_type ON movements(type);

-- =============================================================================
-- 5. CRÉATION DES TRIGGERS
-- =============================================================================

-- Trigger pour updated_at sur users
DROP TRIGGER IF EXISTS update_users_updated_at ON users;
CREATE TRIGGER update_users_updated_at
    BEFORE UPDATE ON users
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

-- Trigger pour updated_at sur categories
DROP TRIGGER IF EXISTS update_categories_updated_at ON categories;
CREATE TRIGGER update_categories_updated_at
    BEFORE UPDATE ON categories
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

-- Trigger pour updated_at sur suppliers
DROP TRIGGER IF EXISTS update_suppliers_updated_at ON suppliers;
CREATE TRIGGER update_suppliers_updated_at
    BEFORE UPDATE ON suppliers
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

-- Trigger pour updated_at sur customers
DROP TRIGGER IF EXISTS update_customers_updated_at ON customers;
CREATE TRIGGER update_customers_updated_at
    BEFORE UPDATE ON customers
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

-- Trigger pour updated_at sur products
DROP TRIGGER IF EXISTS update_products_updated_at ON products;
CREATE TRIGGER update_products_updated_at
    BEFORE UPDATE ON products
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

-- Trigger pour updated_at sur invoices
DROP TRIGGER IF EXISTS update_invoices_updated_at ON invoices;
CREATE TRIGGER update_invoices_updated_at
    BEFORE UPDATE ON invoices
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

-- Trigger pour updated_at sur batches
DROP TRIGGER IF EXISTS update_batches_updated_at ON batches;
CREATE TRIGGER update_batches_updated_at
    BEFORE UPDATE ON batches
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

-- Trigger pour updated_at sur sales
DROP TRIGGER IF EXISTS update_sales_updated_at ON sales;
CREATE TRIGGER update_sales_updated_at
    BEFORE UPDATE ON sales
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

-- Trigger pour updated_at sur returns
DROP TRIGGER IF EXISTS update_returns_updated_at ON returns;
CREATE TRIGGER update_returns_updated_at
    BEFORE UPDATE ON returns
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at_column();

-- Trigger pour copier expiry_date depuis batches vers sale_items
CREATE OR REPLACE FUNCTION set_sale_item_expiry_date()
RETURNS TRIGGER AS $$
BEGIN
    NEW.expiry_date := (
        SELECT expiry_date FROM batches WHERE id = NEW.batch_id
    );
    RETURN NEW;
END;
$$ language 'plpgsql';

DROP TRIGGER IF EXISTS update_sale_item_expiry_date ON sale_items;
CREATE TRIGGER update_sale_item_expiry_date
    BEFORE INSERT ON sale_items
    FOR EACH ROW
    EXECUTE FUNCTION set_sale_item_expiry_date();

-- REC-002: Ajouter trigger pour sale_items.expiry_date sur UPDATE
CREATE OR REPLACE FUNCTION update_sale_item_expiry_date()
RETURNS TRIGGER AS $$
BEGIN
    -- Si batch_id a changé, recalculer expiry_date
    IF NEW.batch_id IS DISTINCT FROM OLD.batch_id THEN
        NEW.expiry_date := (
            SELECT expiry_date 
            FROM batches 
            WHERE id = NEW.batch_id
        );
    END IF;
    RETURN NEW;
END;
$$ language 'plpgsql';

DROP TRIGGER IF EXISTS update_sale_item_expiry_date_on_update ON sale_items;
CREATE TRIGGER update_sale_item_expiry_date_on_update
    BEFORE UPDATE ON sale_items
    FOR EACH ROW
    EXECUTE FUNCTION update_sale_item_expiry_date();

-- Trigger pour valider que quantity <= initial_quantity dans batches
CREATE OR REPLACE FUNCTION check_batch_quantity()
RETURNS TRIGGER AS $$
BEGIN
    IF NEW.quantity > NEW.initial_quantity THEN
        RAISE EXCEPTION 'Quantity cannot exceed initial_quantity';
    END IF;
    RETURN NEW;
END;
$$ language 'plpgsql';

DROP TRIGGER IF EXISTS validate_batch_quantity ON batches;
CREATE TRIGGER validate_batch_quantity
    BEFORE UPDATE ON batches
    FOR EACH ROW
    EXECUTE FUNCTION check_batch_quantity();

-- Trigger pour enregistrer automatiquement les mouvements de stock
-- Note: Ce trigger nécessite que app.current_user_id soit défini dans la session
CREATE OR REPLACE FUNCTION log_batch_quantity_change()
RETURNS TRIGGER AS $$
DECLARE
    current_user_id_val INTEGER;
BEGIN
    -- Récupérer l'ID de l'utilisateur courant depuis la variable de session
    -- En pratique, cela sera défini par l'application
    -- missing_ok = true : renvoie NULL (au lieu de lever une erreur) si la variable n'est pas définie
    current_user_id_val := NULLIF(current_setting('app.current_user_id', true), '')::INTEGER;
    
    IF current_user_id_val IS NULL THEN
        -- Utilisateur système par défaut : le plus ancien utilisateur existant
        -- (évite une violation de la clé étrangère movements.user_id -> users.id)
        SELECT MIN(id) INTO current_user_id_val FROM users;
    END IF;
    
    IF NEW.quantity != OLD.quantity THEN
        INSERT INTO movements (
            type, reference_id, reference_type, product_id, batch_id,
            old_quantity, new_quantity, quantity_change, user_id, notes
        ) VALUES (
            CASE 
                WHEN NEW.quantity > OLD.quantity THEN 'purchase'
                WHEN NEW.quantity < OLD.quantity THEN 'sale'
                ELSE 'adjustment'
            END,
            NEW.id, 'batch', NEW.product_id, NEW.id,
            OLD.quantity, NEW.quantity, NEW.quantity - OLD.quantity,
            current_user_id_val,
            'Automatic quantity update'
        );
    END IF;
    RETURN NEW;
END;
$$ language 'plpgsql';
-- Trigger principal pour enregistrer automatiquement les mouvements de stock
-- Utilise current_setting('app.current_user_id') pour obtenir l'ID de l'utilisateur
DROP TRIGGER IF EXISTS log_batch_quantity_change_trigger ON batches;
CREATE TRIGGER log_batch_quantity_change_trigger
    AFTER UPDATE ON batches
    FOR EACH ROW
    WHEN (OLD.quantity IS DISTINCT FROM NEW.quantity)
    EXECUTE FUNCTION log_batch_quantity_change();

-- =============================================================================
-- 6. DONNÉES INITIALES (Optionnel - pour démonstration)
-- =============================================================================

-- Catégories par défaut
INSERT INTO categories (name, description) VALUES 
    ('Antipaludéens', 'Médicaments contre le paludisme'),
    ('Antibiotiques', 'Médicaments antibactériens'),
    ('Antidouleurs', 'Analgésiques et anti-inflammatoires'),
    ('Cardiovasculaires', 'Médicaments pour le cœur et la circulation'),
    ('Diabète', 'Médicaments pour le diabète'),
    ('Vitamines', 'Compléments vitaminés'),
    ('Matériel Médical', 'Matériel et dispositifs médicaux'),
    ('Autres', 'Autres produits')
ON CONFLICT (name) DO NOTHING;

-- Fournisseur par défaut (pour tests)
INSERT INTO suppliers (name, contact, email, phone, address, city, country) VALUES 
    ('Fournisseur Générique', 'Jean Dupont', 'contact@fournisseur.com', '+229 12 34 56 78', 
     '123 Rue de la Santé', 'Cotonou', 'Bénin')
ON CONFLICT DO NOTHING;

-- Utilisateur admin par défaut (à utiliser pour la première connexion)
-- NOTE: Le mot de passe doit être hashé avant insertion
-- Exemple: password_hash = '$2b$12$...' (généré avec bcrypt)
-- Pour l'instant, nous laissons vide, l'application devra créer le premier utilisateur

-- =============================================================================
-- 6bis. ORDONNANCE, ASSURANCE ET PRECOMMANDES
-- =============================================================================

-- Règles produit (création/mise à jour via le catalogue)
ALTER TABLE products ADD COLUMN IF NOT EXISTS is_reimbursable BOOLEAN NOT NULL DEFAULT TRUE;
ALTER TABLE products ADD COLUMN IF NOT EXISTS apply_tax BOOLEAN NOT NULL DEFAULT TRUE;
ALTER TABLE products ADD COLUMN IF NOT EXISTS tax_rate NUMERIC(5, 2) NOT NULL DEFAULT 18.00;

-- Stock : physique (quantity) vs réservé (reserved_quantity)
ALTER TABLE batches ADD COLUMN IF NOT EXISTS bulk_quantity INTEGER NOT NULL DEFAULT 0;
ALTER TABLE batches ADD COLUMN IF NOT EXISTS reserved_quantity INTEGER NOT NULL DEFAULT 0;
ALTER TABLE batches ADD COLUMN IF NOT EXISTS barcode VARCHAR(50);

-- Commande : brouillon vs validée (lignes figées)
ALTER TABLE orders ADD COLUMN IF NOT EXISTS lines_frozen BOOLEAN NOT NULL DEFAULT FALSE;

-- Vente : une ligne de précommande n'a pas de lot
ALTER TABLE sale_items ALTER COLUMN batch_id DROP NOT NULL;
ALTER TABLE sale_items ADD COLUMN IF NOT EXISTS is_preorder BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE sale_items ADD COLUMN IF NOT EXISTS is_reimbursable BOOLEAN NOT NULL DEFAULT TRUE;
ALTER TABLE sale_items ADD COLUMN IF NOT EXISTS insurance_rate NUMERIC(5, 2) NOT NULL DEFAULT 0;
ALTER TABLE sale_items ADD COLUMN IF NOT EXISTS insurance_amount NUMERIC(12, 2) NOT NULL DEFAULT 0;
ALTER TABLE sale_items ADD COLUMN IF NOT EXISTS patient_amount NUMERIC(12, 2) NOT NULL DEFAULT 0;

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
);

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
);

ALTER TABLE sales ADD COLUMN IF NOT EXISTS insurance_structure_id INTEGER REFERENCES insurance_structures(id) ON DELETE SET NULL;
ALTER TABLE sales ADD COLUMN IF NOT EXISTS insurance_client_id INTEGER REFERENCES insurance_clients(id) ON DELETE SET NULL;
ALTER TABLE sales ADD COLUMN IF NOT EXISTS is_insurance_sale BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE sales ADD COLUMN IF NOT EXISTS insurance_rate NUMERIC(5, 2) NOT NULL DEFAULT 0;
ALTER TABLE sales ADD COLUMN IF NOT EXISTS insurance_amount NUMERIC(12, 2) NOT NULL DEFAULT 0;
ALTER TABLE sales ADD COLUMN IF NOT EXISTS patient_amount NUMERIC(12, 2) NOT NULL DEFAULT 0;
ALTER TABLE sales ADD COLUMN IF NOT EXISTS has_preorder BOOLEAN NOT NULL DEFAULT FALSE;
-- Snapshot d'assurance figé à la validation caisse (aucune modification
-- ultérieure de la fiche client ne doit affecter ces ventes).
ALTER TABLE sales ADD COLUMN IF NOT EXISTS insured_customer_id INTEGER;
ALTER TABLE sales ADD COLUMN IF NOT EXISTS insured_customer_name VARCHAR(150);
ALTER TABLE sales ADD COLUMN IF NOT EXISTS insurer_snapshot VARCHAR(150);
ALTER TABLE sales ADD COLUMN IF NOT EXISTS employer_snapshot VARCHAR(150);
ALTER TABLE sales ADD COLUMN IF NOT EXISTS policy_number_snapshot VARCHAR(80);
ALTER TABLE sales ADD COLUMN IF NOT EXISTS member_number_snapshot VARCHAR(80);
ALTER TABLE sales ADD COLUMN IF NOT EXISTS covered_categories_snapshot TEXT;
ALTER TABLE sales ADD COLUMN IF NOT EXISTS uncovered_categories_snapshot TEXT;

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
);

ALTER TABLE prescriptions ADD COLUMN IF NOT EXISTS scan_path VARCHAR(255);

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
);

CREATE INDEX IF NOT EXISTS idx_insurance_clients_name ON insurance_clients(name);
CREATE INDEX IF NOT EXISTS idx_insurance_clients_phone ON insurance_clients(phone);
CREATE INDEX IF NOT EXISTS idx_prescriptions_number ON prescriptions(prescription_number);
CREATE INDEX IF NOT EXISTS idx_prescriptions_prescriber ON prescriptions(prescriber_name);
CREATE INDEX IF NOT EXISTS idx_preorders_pickup_code ON preorders(pickup_code);
CREATE INDEX IF NOT EXISTS idx_preorders_status ON preorders(status);


-- =============================================================================
-- 6ter. PATIENT + EMPLOYEUR + CLIENT ASSURE
-- =============================================================================
CREATE TABLE IF NOT EXISTS employers (
    id SERIAL PRIMARY KEY,
    name VARCHAR(150) UNIQUE NOT NULL,
    address TEXT,
    phone VARCHAR(30),
    email VARCHAR(120),
    notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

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
);
CREATE INDEX IF NOT EXISTS idx_patients_name ON patients(name);
CREATE INDEX IF NOT EXISTS idx_patients_client ON patients(client_id);
CREATE INDEX IF NOT EXISTS idx_patients_insured_client ON patients(insured_client_id);

-- Catégories de produits couvertes par un client assuré.
CREATE TABLE IF NOT EXISTS customer_insurance_categories (
    customer_id INTEGER NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
    category_id INTEGER NOT NULL REFERENCES categories(id) ON DELETE CASCADE,
    PRIMARY KEY (customer_id, category_id)
);

ALTER TABLE customers ADD COLUMN IF NOT EXISTS is_insured BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE customers ADD COLUMN IF NOT EXISTS insurance_structure_id INTEGER REFERENCES insurance_structures(id) ON DELETE SET NULL;
ALTER TABLE customers ADD COLUMN IF NOT EXISTS employer_id INTEGER REFERENCES employers(id) ON DELETE SET NULL;
ALTER TABLE customers ADD COLUMN IF NOT EXISTS policy_number VARCHAR(80);
ALTER TABLE customers ADD COLUMN IF NOT EXISTS member_number VARCHAR(80);
ALTER TABLE customers ADD COLUMN IF NOT EXISTS coverage_rate NUMERIC(5, 2) NOT NULL DEFAULT 0;
ALTER TABLE customers ADD COLUMN IF NOT EXISTS uncovered_category_ids_csv TEXT;

-- Patient identifié et traces de correction sur les ordonnances.
ALTER TABLE prescriptions ADD COLUMN IF NOT EXISTS patient_id INTEGER REFERENCES patients(id) ON DELETE SET NULL;
ALTER TABLE prescriptions ADD COLUMN IF NOT EXISTS corrected_by INTEGER REFERENCES users(id) ON DELETE SET NULL;
ALTER TABLE prescriptions ADD COLUMN IF NOT EXISTS correction_count INTEGER NOT NULL DEFAULT 0;
CREATE INDEX IF NOT EXISTS idx_prescriptions_patient ON prescriptions(patient_id);

-- =============================================================================
-- 7. MESSAGE DE CONFIRMATION
-- =============================================================================

DO $$
BEGIN
    RAISE NOTICE '==========================================';
    RAISE NOTICE 'PHARMACIE 360° - Base de données initialisée';
    RAISE NOTICE '==========================================';
    RAISE NOTICE '';
    RAISE NOTICE 'Tables créées:';
    RAISE NOTICE '  ✓ categories';
    RAISE NOTICE '  ✓ suppliers';
    RAISE NOTICE '  ✓ customers';
    RAISE NOTICE '  ✓ users';
    RAISE NOTICE '  ✓ products';
    RAISE NOTICE '  ✓ invoices';
    RAISE NOTICE '  ✓ cash_sessions (caisse)';
    RAISE NOTICE '  ✓ batches (CŒUR FEFO/FIFO)';
    RAISE NOTICE '  ✓ sales';
    RAISE NOTICE '  ✓ sale_items';
    RAISE NOTICE '  ✓ returns';
    RAISE NOTICE '  ✓ movements (AUDIT)';
    RAISE NOTICE '';
    RAISE NOTICE 'Index créés:';
    RAISE NOTICE '  ✓ Index standards pour toutes les tables';
    RAISE NOTICE '  ✓ Index FEFO/FIFO optimisés pour batches';
    RAISE NOTICE '  ✓ Index composites pour requêtes fréquentes';
    RAISE NOTICE '';
    RAISE NOTICE 'Triggers configurés:';
    RAISE NOTICE '  ✓ updated_at pour toutes les tables';
    RAISE NOTICE '  ✓ expiry_date automatique pour sale_items';
    RAISE NOTICE '  ✓ Validation quantity <= initial_quantity';
    RAISE NOTICE '  ✓ Audit des mouvements de stock';
    RAISE NOTICE '';
    RAISE NOTICE '==========================================';
END $$;
