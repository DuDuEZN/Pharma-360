import api from '@/lib/api'
const BASE = '/prescriptions'
export const prescriptionsApi = {
  list(params) { return api.get(`${BASE}/`, { params }) },
  get(id) { return api.get(`${BASE}/${id}`) },
  update(id, payload) { return api.put(`${BASE}/${id}`, payload) },
  export(params) { return api.get(`${BASE}/export`, { params }) },
  autocomplete(params) { return api.get(`${BASE}/autocomplete`, { params }) },
  patients: {
    list(params) { return api.get(`${BASE}/patients`, { params }) },
    create(payload) { return api.post(`${BASE}/patients`, payload) },
    update(id, payload) { return api.put(`${BASE}/patients/${id}`, payload) },
    delete(id) { return api.delete(`${BASE}/patients/${id}`) },
  },
}
export default prescriptionsApi