import { api } from '@/lib/api'

const BASE = '/preorders'

/** API du cycle de vie des précommandes. */
export const preordersApi = {
  list(params) { return api.get(`${BASE}/`, { params }) },
  get(id) { return api.get(`${BASE}/${id}`) },
  lookup(pickupCode) { return api.get(`${BASE}/lookup/${encodeURIComponent(pickupCode)}`) },
  preparation() { return api.get(`${BASE}/preparation`) },
  markAvailable(id) { return api.post(`${BASE}/${id}/mark-available`) },
  markCalled(id) { return api.post(`${BASE}/${id}/called`) },
  deliver(id) { return api.post(`${BASE}/${id}/deliver`) },
  cancel(id, reason) { return api.post(`${BASE}/${id}/cancel`, reason ? { reason } : {}) },
  /** Second reçu imprimable : HTML authentifié ouvert dans un nouvel onglet. */
  async openReceipt(id) {
    const response = await api.get(`${BASE}/${id}/receipt`, { responseType: 'blob' })
    const html = await response.data.text()
    const win = window.open('', '_blank')
    if (!win) throw new Error('Autorisez les fenêtres pop-up pour imprimer le reçu')
    win.document.open()
    win.document.write(html)
    win.document.close()
    win.focus()
  },
  notifications(params) { return api.get(`${BASE}/notifications`, { params }) },
  markNotificationRead(id) { return api.post(`${BASE}/notifications/${id}/read`) },
}

export default preordersApi
