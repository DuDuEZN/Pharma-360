import api from '@/lib/api'
const BASE = '/insurance'
export const insuranceApi = {
  listStructures(params) { return api.get(`${BASE}/structures`, { params }) },
  createStructure(payload) { return api.post(`${BASE}/structures`, payload) },
  updateStructure(id, payload) { return api.put(`${BASE}/structures/${id}`, payload) },
  deleteStructure(id) { return api.delete(`${BASE}/structures/${id}`) },
  listInsuredClients(params) { return api.get(`${BASE}/clients`, { params }) },
  listEmployers(params) { return api.get(`${BASE}/employers`, { params }) },
  createEmployer(payload) { return api.post(`${BASE}/employers`, payload) },
  updateEmployer(id, payload) { return api.put(`${BASE}/employers/${id}`, payload) },
  deleteEmployer(id) { return api.delete(`${BASE}/employers/${id}`) },
  listInsuranceSales(params) { return api.get(`${BASE}/sales`, { params }) },
  listInvoices(params) { return api.get(`${BASE}/invoices`, { params }) },
  generateInvoice(payload) { return api.post(`${BASE}/invoices/generate`, payload) },
  getInvoice(id) { return api.get(`${BASE}/invoices/${id}`) },
  updateInvoiceStatus(id, status) { return api.put(`${BASE}/invoices/${id}/status`, { status }) },
  recordPayment(payload) { return api.post(`${BASE}/payments`, payload) },
}
export default insuranceApi