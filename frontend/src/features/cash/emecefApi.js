/**
 * Accès aux endpoints e-MECeF / SyGMEF (DGI Bénin).
 *
 * Le jeton API reste côté backend : le frontend ne fait que configurer et
 * demander l'émission de la facture normalisée.
 */

import api from '@/lib/api'

const BASE = '/emecef'

export const emecefApi = {
  getConfig() {
    return api.get(`${BASE}/config`)
  },

  saveConfig(payload) {
    return api.put(`${BASE}/config`, payload)
  },

  testConnection() {
    return api.post(`${BASE}/test`)
  },

  issueSale(saleId, idempotencyKey) {
    return api.post(`${BASE}/sales/${saleId}/issue`, {
      idempotency_key: idempotencyKey || undefined,
    })
  },

  getSaleInvoice(saleId) {
    return api.get(`${BASE}/sales/${saleId}/invoice`)
  },
}

export default emecefApi
