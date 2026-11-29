import React, { useCallback, useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import insuranceApi from '../api'
import { useToast } from '@/components/common/Toast'
import { Button } from '@/components/ui/button.jsx'
import { Input } from '@/components/ui/input.jsx'
import { Label } from '@/components/ui/label.jsx'
import { Card, CardHeader, CardTitle, CardContent } from '@/components/ui/card.jsx'
import { Badge } from '@/components/ui/badge.jsx'
import { Tabs, TabsList, TabsTrigger, TabsContent } from '@/components/ui/Tabs/Tabs.jsx'
import { Shield, Building2, Users, Receipt, Wallet, Plus, Trash2, FileDown } from 'lucide-react'

export default function InsurancePage({ section = 'overview' }) {
  const { addToast } = useToast()
  const [searchParams, setSearchParams] = useSearchParams()
  const [tab, setTab] = useState(searchParams.get('tab') || section)

  const setTabAndUrl = (value) => {
    setTab(value)
    const next = new URLSearchParams(searchParams)
    next.set('tab', value)
    setSearchParams(next, { replace: true })
  }

  const [structures, setStructures] = useState([])
  const [insured, setInsured] = useState([])
  const [employers, setEmployers] = useState([])
  const [insuranceSales, setInsuranceSales] = useState([])
  const [invoices, setInvoices] = useState([])
  const [loading, setLoading] = useState(false)

  const [newStructure, setNewStructure] = useState({ name: '', code: '', default_rate: 0 })
  const [newEmployer, setNewEmployer] = useState({ name: '', address: '', phone: '', email: '' })
  const [invoiceForm, setInvoiceForm] = useState({
    insurance_structure_id: '',
    period_start: '',
    period_end: '',
    due_date: '',
    notes: '',
  })
  const [paymentForm, setPaymentForm] = useState({
    insurance_structure_id: '',
    amount: '',
    method: 'Virement',
    reference: '',
    notes: '',
    invoice_id: '',
  })

  const loadAll = useCallback(async () => {
    setLoading(true)
    try {
      const [s, c, e, sales, inv] = await Promise.all([
        insuranceApi.listStructures({}),
        insuranceApi.listInsuredClients({}),
        insuranceApi.listEmployers({}),
        insuranceApi.listInsuranceSales({}),
        insuranceApi.listInvoices({}),
      ])
      setStructures(s.data || [])
      setInsured(c.data || [])
      setEmployers(e.data || [])
      setInsuranceSales(sales.data || [])
      setInvoices(inv.data || [])
    } catch (e) {
      addToast({ type: 'error', title: 'Erreur', message: 'Chargement impossible' })
    } finally {
      setLoading(false)
    }
  }, [addToast])

  useEffect(() => { loadAll() }, [loadAll])

  const createStructure = async (e) => {
    e.preventDefault()
    try {
      await insuranceApi.createStructure({
        ...newStructure,
        default_rate: Number(newStructure.default_rate) || 0,
      })
      addToast({ type: 'success', title: 'OK', message: 'Assureur créé' })
      setNewStructure({ name: '', code: '', default_rate: 0 })
      loadAll()
    } catch (e) {
      addToast({ type: 'error', title: 'Erreur', message: e.response?.data?.detail || 'Échec' })
    }
  }

  const deleteStructure = async (id) => {
    try {
      await insuranceApi.deleteStructure(id)
      addToast({ type: 'success', title: 'OK', message: 'Assureur supprimé' })
      loadAll()
    } catch (e) {
      addToast({ type: 'error', title: 'Erreur', message: e.response?.data?.detail || 'Échec' })
    }
  }

  const createEmployer = async (e) => {
    e.preventDefault()
    try {
      await insuranceApi.createEmployer(newEmployer)
      addToast({ type: 'success', title: 'OK', message: 'Employeur créé' })
      setNewEmployer({ name: '', address: '', phone: '', email: '' })
      loadAll()
    } catch (e) {
      addToast({ type: 'error', title: 'Erreur', message: e.response?.data?.detail || 'Échec' })
    }
  }

  const deleteEmployer = async (id) => {
    try {
      await insuranceApi.deleteEmployer(id)
      addToast({ type: 'success', title: 'OK', message: 'Employeur supprimé' })
      loadAll()
    } catch (e) {
      addToast({ type: 'error', title: 'Erreur', message: e.response?.data?.detail || 'Échec' })
    }
  }

  const generateInvoice = async (e) => {
    e.preventDefault()
    try {
      const invoice = await insuranceApi.generateInvoice({
        insurance_structure_id: Number(invoiceForm.insurance_structure_id),
        period_start: invoiceForm.period_start,
        period_end: invoiceForm.period_end,
        due_date: invoiceForm.due_date || null,
        notes: invoiceForm.notes || null,
      })
      addToast({ type: 'success', title: 'OK', message: 'Facture générée' })
      loadAll()
      // open invoice
      window.open(`/api/v1/insurance/invoices/${invoice.data.id}`, '_blank')
    } catch (e) {
      addToast({ type: 'error', title: 'Erreur', message: e.response?.data?.detail || 'Échec' })
    }
  }

  const recordPayment = async (e) => {
    e.preventDefault()
    try {
      const allocations = paymentForm.invoice_id
        ? [{ invoice_id: Number(paymentForm.invoice_id), amount: Number(paymentForm.amount) }]
        : []
      await insuranceApi.recordPayment({
        insurance_structure_id: Number(paymentForm.insurance_structure_id),
        amount: Number(paymentForm.amount),
        method: paymentForm.method,
        reference: paymentForm.reference || null,
        notes: paymentForm.notes || null,
        allocations,
      })
      addToast({ type: 'success', title: 'OK', message: 'Paiement enregistré' })
      setPaymentForm({ ...paymentForm, amount: '', reference: '', notes: '', invoice_id: '' })
      loadAll()
    } catch (e) {
      addToast({ type: 'error', title: 'Erreur', message: e.response?.data?.detail || 'Échec' })
    }
  }

  const updateInvoiceStatus = async (id, status) => {
    try {
      await insuranceApi.updateInvoiceStatus(id, status)
      addToast({ type: 'success', title: 'OK', message: 'Statut mis à jour' })
      loadAll()
    } catch (e) {
      addToast({ type: 'error', title: 'Erreur', message: e.response?.data?.detail || 'Échec' })
    }
  }

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Shield className="h-5 w-5 text-primary-600" /> Assurance
          </CardTitle>
          <p className="text-sm text-secondary-500 dark:text-secondary-400">
            Assureurs, assurés, employeurs, ventes sous assurance, facturation et recouvrement.
          </p>
        </CardHeader>
        <CardContent>
          <Tabs value={tab} onValueChange={setTabAndUrl}>
            <TabsList className="flex-wrap">
              <TabsTrigger value="overview">Vue d'ensemble</TabsTrigger>
              <TabsTrigger value="insurers">Assureurs</TabsTrigger>
              <TabsTrigger value="insured">Assurés</TabsTrigger>
              <TabsTrigger value="employers">Employeurs</TabsTrigger>
              <TabsTrigger value="sales">Ventes</TabsTrigger>
              <TabsTrigger value="invoices">Facturation</TabsTrigger>
              <TabsTrigger value="payments">Recouvrement</TabsTrigger>
            </TabsList>

            <TabsContent value="overview">
              <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
                <Card>
                  <CardHeader><CardTitle className="text-base">Assureurs</CardTitle></CardHeader>
                  <CardContent>
                    <div className="text-2xl font-bold">{structures.length}</div>
                    <p className="text-xs text-secondary-500">structures actives</p>
                  </CardContent>
                </Card>
                <Card>
                  <CardHeader><CardTitle className="text-base">Assurés</CardTitle></CardHeader>
                  <CardContent>
                    <div className="text-2xl font-bold">{insured.length}</div>
                    <p className="text-xs text-secondary-500">clients assurés</p>
                  </CardContent>
                </Card>
                <Card>
                  <CardHeader><CardTitle className="text-base">Ventes assurance</CardTitle></CardHeader>
                  <CardContent>
                    <div className="text-2xl font-bold">{insuranceSales.length}</div>
                    <p className="text-xs text-secondary-500">ventes sous assurance</p>
                  </CardContent>
                </Card>
                <Card>
                  <CardHeader><CardTitle className="text-base">Factures</CardTitle></CardHeader>
                  <CardContent>
                    <div className="text-2xl font-bold">{invoices.length}</div>
                    <p className="text-xs text-secondary-500">bordereaux émis</p>
                  </CardContent>
                </Card>
              </div>
              <p className="mt-4 text-sm text-secondary-500">
                Les assurés se créent depuis la fiche Client (case « Assuré » cochée).
              </p>
            </TabsContent>

            <TabsContent value="insurers">
              <div className="space-y-4">
                <form onSubmit={createStructure} className="grid grid-cols-1 gap-2 md:grid-cols-4">
                  <Input placeholder="Nom" value={newStructure.name} onChange={(e) => setNewStructure({ ...newStructure, name: e.target.value })} required />
                  <Input placeholder="Code" value={newStructure.code} onChange={(e) => setNewStructure({ ...newStructure, code: e.target.value })} />
                  <Input type="number" placeholder="Taux défaut %" value={newStructure.default_rate} onChange={(e) => setNewStructure({ ...newStructure, default_rate: e.target.value })} />
                  <Button type="submit"><Plus className="h-4 w-4" /> Ajouter</Button>
                </form>
                <div className="space-y-2">
                  {structures.map((structure) => (
                    <div key={structure.id} className="flex items-center justify-between rounded-xl border p-3 text-sm">
                      <div>
                        <div className="font-medium">{structure.name}</div>
                        <div className="text-xs text-secondary-500">
                          {structure.code || '-'} · taux défaut {structure.default_rate}%
                        </div>
                      </div>
                      <Button size="sm" variant="ghost" onClick={() => deleteStructure(structure.id)}>
                        <Trash2 className="h-3.5 w-3.5" />
                      </Button>
                    </div>
                  ))}
                  {structures.length === 0 && <p className="text-gray-500">Aucun assureur.</p>}
                </div>
              </div>
            </TabsContent>

            <TabsContent value="insured">
              <div className="max-h-[60vh] space-y-2 overflow-auto">
                {insured.map((client) => (
                  <div key={client.id} className="rounded-xl border p-3 text-sm">
                    <div className="flex items-center justify-between">
                      <div className="font-medium">{client.name}</div>
                      <Badge variant="secondary">{client.coverage_rate}%</Badge>
                    </div>
                    <div className="text-xs text-secondary-500">
                      {client.structure_name || '-'} · {client.employer_name || 'sans employeur'} · police {client.policy_number || '-'} · adhérent {client.member_number || '-'}
                    </div>
                    <div className="text-xs text-gray-400">{client.phone || '-'}</div>
                  </div>
                ))}
                {insured.length === 0 && <p className="text-gray-500">Aucun client assuré.</p>}
              </div>
            </TabsContent>

            <TabsContent value="employers">
              <div className="space-y-4">
                <form onSubmit={createEmployer} className="grid grid-cols-1 gap-2 md:grid-cols-4">
                  <Input placeholder="Nom" value={newEmployer.name} onChange={(e) => setNewEmployer({ ...newEmployer, name: e.target.value })} required />
                  <Input placeholder="Adresse" value={newEmployer.address} onChange={(e) => setNewEmployer({ ...newEmployer, address: e.target.value })} />
                  <Input placeholder="Téléphone" value={newEmployer.phone} onChange={(e) => setNewEmployer({ ...newEmployer, phone: e.target.value })} />
                  <Button type="submit"><Plus className="h-4 w-4" /> Ajouter</Button>
                </form>
                <div className="space-y-2">
                  {employers.map((employer) => (
                    <div key={employer.id} className="flex items-center justify-between rounded-xl border p-3 text-sm">
                      <div>
                        <div className="font-medium">{employer.name}</div>
                        <div className="text-xs text-secondary-500">
                          {employer.address || '-'} · {employer.phone || '-'} · {employer.email || '-'}
                        </div>
                      </div>
                      <Button size="sm" variant="ghost" onClick={() => deleteEmployer(employer.id)}>
                        <Trash2 className="h-3.5 w-3.5" />
                      </Button>
                    </div>
                  ))}
                  {employers.length === 0 && <p className="text-gray-500">Aucun employeur.</p>}
                </div>
              </div>
            </TabsContent>

            <TabsContent value="sales">
              <div className="max-h-[60vh] space-y-2 overflow-auto">
                {insuranceSales.map((sale) => (
                  <div key={sale.id} className="rounded-xl border p-3 text-sm">
                    <div className="flex items-center justify-between">
                      <span className="font-mono text-xs">{sale.sale_number}</span>
                      <Badge variant={sale.is_invoiced ? 'secondary' : 'warning'}>
                        {sale.is_invoiced ? 'Facturée' : 'Non facturée'}
                      </Badge>
                    </div>
                    <div className="mt-1 font-medium">{sale.customer_name || 'Anonyme'}</div>
                    <div className="text-xs text-secondary-500">
                      {sale.structure_name || '-'} · taux {sale.insurance_rate}% · total {sale.total} · part assurance {sale.insurance_amount}
                    </div>
                    <div className="text-xs text-gray-400">
                      {sale.created_at ? new Date(sale.created_at).toLocaleDateString('fr-FR') : '-'} · statut {sale.status}
                    </div>
                  </div>
                ))}
                {insuranceSales.length === 0 && <p className="text-gray-500">Aucune vente sous assurance.</p>}
              </div>
            </TabsContent>

            <TabsContent value="invoices">
              <div className="space-y-4">
                <form onSubmit={generateInvoice} className="grid grid-cols-1 gap-2 md:grid-cols-3">
                  <select
                    className="h-10 rounded-xl border border-black/10 bg-white/70 px-3 text-sm dark:border-white/15 dark:bg-white/5 dark:text-white"
                    value={invoiceForm.insurance_structure_id}
                    onChange={(e) => setInvoiceForm({ ...invoiceForm, insurance_structure_id: e.target.value })}
                    required
                  >
                    <option value="">Assureur…</option>
                    {structures.map((structure) => (
                      <option key={structure.id} value={structure.id}>{structure.name}</option>
                    ))}
                  </select>
                  <Input type="date" value={invoiceForm.period_start} onChange={(e) => setInvoiceForm({ ...invoiceForm, period_start: e.target.value })} required />
                  <Input type="date" value={invoiceForm.period_end} onChange={(e) => setInvoiceForm({ ...invoiceForm, period_end: e.target.value })} required />
                  <Input type="date" placeholder="Échéance" value={invoiceForm.due_date} onChange={(e) => setInvoiceForm({ ...invoiceForm, due_date: e.target.value })} />
                  <Input placeholder="Notes" value={invoiceForm.notes} onChange={(e) => setInvoiceForm({ ...invoiceForm, notes: e.target.value })} />
                  <Button type="submit">Générer la facture</Button>
                </form>

                <div className="space-y-2">
                  {invoices.map((invoice) => (
                    <div key={invoice.id} className="rounded-xl border p-3 text-sm">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-mono text-xs">{invoice.invoice_number}</span>
                        <Badge variant="secondary">{invoice.status}</Badge>
                      </div>
                      <div className="mt-1 font-medium">{invoice.structure_name || '-'} · {invoice.period_start} → {invoice.period_end}</div>
                      <div className="text-xs text-secondary-500">
                        Total {invoice.total_amount} · encaissé {invoice.paid_amount} · reste {invoice.remaining}
                      </div>
                      <div className="mt-2 flex flex-wrap gap-2">
                        <Button size="sm" variant="outline" onClick={() => window.open(`/api/v1/insurance/invoices/${invoice.id}`, '_blank')}>
                          <FileDown className="h-3.5 w-3.5" /> Voir
                        </Button>
                        {['Brouillon'].includes(invoice.status) && (
                          <Button size="sm" onClick={() => updateInvoiceStatus(invoice.id, 'Emise')}>
                            Émettre
                          </Button>
                        )}
                        {['Emise'].includes(invoice.status) && (
                          <Button size="sm" variant="outline" onClick={() => updateInvoiceStatus(invoice.id, 'Envoyee')}>
                            Envoyée
                          </Button>
                        )}
                      </div>
                    </div>
                  ))}
                  {invoices.length === 0 && <p className="text-gray-500">Aucune facture.</p>}
                </div>
              </div>
            </TabsContent>

            <TabsContent value="payments">
              <div className="space-y-4">
                <form onSubmit={recordPayment} className="grid grid-cols-1 gap-2 md:grid-cols-3">
                  <select
                    className="h-10 rounded-xl border border-black/10 bg-white/70 px-3 text-sm dark:border-white/15 dark:bg-white/5 dark:text-white"
                    value={paymentForm.insurance_structure_id}
                    onChange={(e) => setPaymentForm({ ...paymentForm, insurance_structure_id: e.target.value })}
                    required
                  >
                    <option value="">Assureur…</option>
                    {structures.map((structure) => (
                      <option key={structure.id} value={structure.id}>{structure.name}</option>
                    ))}
                  </select>
                  <Input type="number" placeholder="Montant" value={paymentForm.amount} onChange={(e) => setPaymentForm({ ...paymentForm, amount: e.target.value })} required />
                  <Input placeholder="Mode" value={paymentForm.method} onChange={(e) => setPaymentForm({ ...paymentForm, method: e.target.value })} />
                  <Input placeholder="Référence" value={paymentForm.reference} onChange={(e) => setPaymentForm({ ...paymentForm, reference: e.target.value })} />
                  <Input placeholder="Notes" value={paymentForm.notes} onChange={(e) => setPaymentForm({ ...paymentForm, notes: e.target.value })} />
                  <select
                    className="h-10 rounded-xl border border-black/10 bg-white/70 px-3 text-sm dark:border-white/15 dark:bg-white/5 dark:text-white"
                    value={paymentForm.invoice_id}
                    onChange={(e) => setPaymentForm({ ...paymentForm, invoice_id: e.target.value })}
                  >
                    <option value="">Facture (optionnel)</option>
                    {invoices.map((invoice) => (
                      <option key={invoice.id} value={invoice.id}>{invoice.invoice_number}</option>
                    ))}
                  </select>
                  <Button type="submit" className="md:col-span-3">
                    <Wallet className="h-4 w-4" /> Enregistrer le paiement
                  </Button>
                </form>

                <div className="space-y-2">
                  {invoices.map((invoice) => (
                    <div key={invoice.id} className="rounded-xl border p-3 text-sm">
                      <div className="flex items-center justify-between">
                        <span className="font-mono text-xs">{invoice.invoice_number}</span>
                        <Badge variant="secondary">{invoice.status}</Badge>
                      </div>
                      <div className="text-xs text-secondary-500">
                        {invoice.structure_name || '-'} · total {invoice.total_amount} · encaissé {invoice.paid_amount} · reste {invoice.remaining}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </TabsContent>
          </Tabs>
        </CardContent>
      </Card>
    </div>
  )
}
