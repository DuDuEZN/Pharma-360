/**
 * API du module Gestion Financière & Trésorerie.
 *
 * Toutes les pages du module passent par ce point d'entrée ; aucun composant
 * extérieur ne doit appeler `/finance` directement.
 */

import api from '@/lib/api'

export const financeApi = {
  health() {
    return api.get('/finance/health')
  },

  /** Téléverse un justificatif (dépense ou facture fournisseur). */
  uploadAttachment(file) {
    const formData = new FormData()
    formData.append('file', file)
    return api.post('/finance/attachments', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
  },

  // --- Portefeuilles ---
  listWallets(params) {
    return api.get('/finance/wallets', { params })
  },
  getWallet(id) {
    return api.get(`/finance/wallets/${id}`)
  },
  createWallet(payload) {
    return api.post('/finance/wallets', payload)
  },
  updateWallet(id, payload) {
    return api.patch(`/finance/wallets/${id}`, payload)
  },
  walletMovements(id, params) {
    return api.get(`/finance/wallets/${id}/movements`, { params })
  },
  adjustWallet(id, payload) {
    return api.post(`/finance/wallets/${id}/adjustment`, payload)
  },

  // --- Transferts internes ---
  listTransfers(params) {
    return api.get('/finance/transfers', { params })
  },
  createTransfer(payload) {
    return api.post('/finance/transfers', payload)
  },
  cancelTransfer(id, payload = {}) {
    return api.post(`/finance/transfers/${id}/cancel`, payload)
  },

  // --- Créances ---
  listReceivables(params) {
    return api.get('/finance/receivables', { params })
  },
  getReceivable(id) {
    return api.get(`/finance/receivables/${id}`)
  },
  createReceivable(payload) {
    return api.post('/finance/receivables', payload)
  },
  updateReceivable(id, payload) {
    return api.patch(`/finance/receivables/${id}`, payload)
  },
  collectReceivable(id, payload) {
    return api.post(`/finance/receivables/${id}/collections`, payload)
  },
  listReceivableCollections(id, params) {
    return api.get(`/finance/receivables/${id}/collections`, { params })
  },
  writeOffReceivable(id, payload) {
    return api.post(`/finance/receivables/${id}/write-off`, payload)
  },
  cancelReceivable(id, payload = {}) {
    return api.post(`/finance/receivables/${id}/cancel`, payload)
  },

  // --- Ventes ---
  listSales(params) {
    return api.get('/finance/sales', { params })
  },
  syncSales() {
    // Reprise des ventes payées : le point d'entrée vit dans le module ventes,
    // qui connaît le modèle du monolithe. L'écran reste dans la gestion financière.
    return api.post('/sales/finance-sync')
  },

  // --- Catégories ---
  listCategories(params) {
    return api.get('/finance/categories', { params })
  },
  createCategory(payload) {
    return api.post('/finance/categories', payload)
  },
  updateCategory(id, payload) {
    return api.patch(`/finance/categories/${id}`, payload)
  },
  deleteCategory(id) {
    return api.delete(`/finance/categories/${id}`)
  },

  // --- Dépenses courantes ---
  listExpenses(params) {
    return api.get('/finance/expenses', { params })
  },
  getExpense(id) {
    return api.get(`/finance/expenses/${id}`)
  },
  createExpense(payload) {
    return api.post('/finance/expenses', payload)
  },
  reverseExpense(id, payload = {}) {
    return api.post(`/finance/expenses/${id}/reverse`, payload)
  },

  // --- Factures fournisseurs ---
  listSupplierInvoices(params) {
    return api.get('/finance/supplier-invoices', { params })
  },
  getSupplierInvoice(id) {
    return api.get(`/finance/supplier-invoices/${id}`)
  },
  createSupplierInvoice(payload) {
    return api.post('/finance/supplier-invoices', payload)
  },
  updateSupplierInvoice(id, payload) {
    return api.patch(`/finance/supplier-invoices/${id}`, payload)
  },
  listSupplierPayments(id, params) {
    return api.get(`/finance/supplier-invoices/${id}/payments`, { params })
  },
  paySupplierInvoice(id, payload) {
    return api.post(`/finance/supplier-invoices/${id}/payments`, payload)
  },
  cancelSupplierInvoice(id, payload = {}) {
    return api.post(`/finance/supplier-invoices/${id}/cancel`, payload)
  },
}

export default financeApi
