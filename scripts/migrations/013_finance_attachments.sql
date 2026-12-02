-- Justificatifs (scan/photo/PDF) rattachés aux factures fournisseurs.
-- Les dépenses possèdent déjà la colonne attachment_url (migration 010).
ALTER TABLE fin_supplier_invoices
    ADD COLUMN IF NOT EXISTS attachment_url TEXT;
