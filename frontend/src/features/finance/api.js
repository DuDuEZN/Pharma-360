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
}

export default financeApi
