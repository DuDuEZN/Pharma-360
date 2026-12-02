import api from '@/lib/api'

const BASE = '/insurance'

/**
 * API du module Assurance.
 * Les clients assurés sont des Clients (is_insured=true) gérés dans le
 * module Clients ; ici on consulte/édite uniquement leurs données assurance.
 */
export const insuranceApi = {
  // Structures d'assurance
  listStructures(params) { return api.get(`${BASE}/structures`, { params }) },
  createStructure(payload) { return api.post(`${BASE}/structures`, payload) },
  updateStructure(id, payload) { return api.put(`${BASE}/structures/${id}`, payload) },
  deleteStructure(id) { return api.delete(`${BASE}/structures/${id}`) },

  // Employeurs
  listEmployers(params) { return api.get(`${BASE}/employers`, { params }) },
  createEmployer(payload) { return api.post(`${BASE}/employers`, payload) },
  updateEmployer(id, payload) { return api.put(`${BASE}/employers/${id}`, payload) },
  deleteEmployer(id) { return api.delete(`${BASE}/employers/${id}`) },

  // Clients assurés (entité Client)
  listClients(params) { return api.get(`${BASE}/clients`, { params }) },

  // Ventes sous assurance, facturation et recouvrement
  listSales(params) { return api.get(`${BASE}/sales`, { params }) },
  listInvoices(params) { return api.get(`${BASE}/invoices`, { params }) },
  generateInvoice(payload) { return api.post(`${BASE}/invoices/generate`, payload) },
  getInvoice(id) { return api.get(`${BASE}/invoices/${id}`) },
  updateInvoice(id, payload) { return api.put(`${BASE}/invoices/${id}`, payload) },
  updateInvoiceStatus(id, status) { return api.put(`${BASE}/invoices/${id}/status`, { status }) },
  listPayments(params) { return api.get(`${BASE}/payments`, { params }) },
  recordPayment(payload) { return api.post(`${BASE}/payments`, payload) },
}

export default insuranceApi
