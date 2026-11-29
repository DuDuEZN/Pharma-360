import api from '@/lib/api'

const BASE = '/prescriptions'

/**
 * API du registre des ordonnances.
 * Les ordonnances sont créées uniquement par la page Vente ; ce module ne
 * permet que la consultation, l'export et la correction tracée.
 */
export const prescriptionsApi = {
  list(params) { return api.get(`${BASE}/`, { params }) },
  get(id) { return api.get(`${BASE}/${id}`) },
  update(id, payload) { return api.put(`${BASE}/${id}`, payload) },
  export(params) {
    return api.get(`${BASE}/export`, { params, responseType: 'blob' })
  },
  autocomplete(field, q = '', limit = 10) {
    return api.get(`${BASE}/autocomplete`, { params: { field, q, limit } })
  },

  // Patients (entité distincte du client)
  listPatients(params) { return api.get(`${BASE}/patients`, { params }) },
  createPatient(payload) { return api.post(`${BASE}/patients`, payload) },
  updatePatient(id, payload) { return api.put(`${BASE}/patients/${id}`, payload) },
  deletePatient(id) { return api.delete(`${BASE}/patients/${id}`) },
}

export default prescriptionsApi
