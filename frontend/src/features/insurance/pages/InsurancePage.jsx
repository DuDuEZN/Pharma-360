import React, { useCallback, useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Shield, Plus, Eye, FileText, Printer, Receipt, Trash2 } from 'lucide-react'
import { useToast } from '@/components/common/Toast'
import { SearchSelect } from '@/components/common'
import { useAuth } from '@/hooks/useAuth'
import { Button } from '@/components/ui/button.jsx'
import { Input } from '@/components/ui/input.jsx'
import { Label } from '@/components/ui/label.jsx'
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card.jsx'
import { Badge } from '@/components/ui/badge.jsx'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table.jsx'
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from '@/components/ui/dialog.jsx'
import {
  Select, SelectTrigger, SelectValue, SelectContent, SelectItem,
} from '@/components/ui/select.jsx'
import insuranceApi from '../api'
import { SaleDetailsModal } from '@/features/sales'
import { formatCurrency, formatDate } from '@/lib/utils'

const TABS = [
  { id: 'structures', label: 'Assureurs' },
  { id: 'employers', label: 'Employeurs' },
  { id: 'clients', label: 'Clients assurés' },
  { id: 'sales', label: 'Ventes' },
  { id: 'invoices', label: 'Factures' },
  { id: 'payments', label: 'Paiements' },
]

const EMPTY_STRUCTURE = {
  name: '', code: '', contact: '', phone: '', email: '', address: '',
  is_active: true,
}
const EMPTY_EMPLOYER = { name: '', address: '', phone: '', email: '', notes: '' }

const downloadBlob = (blob, filename) => {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  URL.revokeObjectURL(url)
}

export default function InsurancePage() {
  const { addToast } = useToast()
  const { user } = useAuth()
  const navigate = useNavigate()
  const canManage = ['admin', 'manager'].includes(user?.role)

  const [tab, setTab] = useState('structures')
  const [structures, setStructures] = useState([])
  const [employers, setEmployers] = useState([])
  const [clients, setClients] = useState([])
  const [sales, setSales] = useState([])
  const [invoices, setInvoices] = useState([])
  const [payments, setPayments] = useState([])
  const [loading, setLoading] = useState(false)

  const [search, setSearch] = useState('')
  const [structureFilter, setStructureFilter] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [dateFrom, setDateFrom] = useState('')
  const [dateTo, setDateTo] = useState('')

  const [dialog, setDialog] = useState(null)
  const [form, setForm] = useState({})
  const [saving, setSaving] = useState(false)
  const [saleDetailId, setSaleDetailId] = useState(null)

  const [invoiceForm, setInvoiceForm] = useState({
    insurance_structure_id: '', period_start: '', period_end: '', due_date: '', notes: '',
  })
  const [paymentForm, setPaymentForm] = useState({
    insurance_structure_id: '', amount: '', method: '', reference: '', notes: '',
  })
  const [paymentAllocations, setPaymentAllocations] = useState([])

  const [invoiceDetail, setInvoiceDetail] = useState(null)
  const [invoiceDetailLoading, setInvoiceDetailLoading] = useState(false)
  const [invoiceEdit, setInvoiceEdit] = useState({ due_date: '', notes: '' })
  const [savingInvoice, setSavingInvoice] = useState(false)

  const showError = (error, fallback) => {
    addToast({
      type: 'error', title: 'Erreur',
      message: error?.response?.data?.detail || error?.message || fallback,
    })
  }

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const params = { search: search || undefined }
      switch (tab) {
        case 'structures': {
          const r = await insuranceApi.listStructures(params)
          setStructures(r.data || [])
          const e = await insuranceApi.listEmployers()
          setEmployers(e.data || [])
          break
        }
        case 'employers': {
          const r = await insuranceApi.listEmployers(params)
          setEmployers(r.data || [])
          break
        }
        case 'clients': {
          const r = await insuranceApi.listClients({
            ...params,
            structure_id: structureFilter || undefined,
          })
          setClients(r.data || [])
          const s = await insuranceApi.listStructures()
          setStructures(s.data || [])
          const e = await insuranceApi.listEmployers()
          setEmployers(e.data || [])
          break
        }
        case 'sales': {
          const r = await insuranceApi.listSales({
            structure_id: structureFilter || undefined,
            status: statusFilter || undefined,
            date_from: dateFrom || undefined,
            date_to: dateTo || undefined,
          })
          setSales(Array.isArray(r.data) ? r.data : r.data?.items || [])
          const s = await insuranceApi.listStructures()
          setStructures(s.data || [])
          break
        }
        case 'invoices': {
          const r = await insuranceApi.listInvoices({
            structure_id: structureFilter || undefined,
            status: statusFilter || undefined,
          })
          setInvoices(r.data?.items || [])
          const s = await insuranceApi.listStructures()
          setStructures(s.data || [])
          break
        }
        case 'payments': {
          const r = await insuranceApi.listPayments({
            structure_id: structureFilter || undefined,
          })
          setPayments(r.data?.items || [])
          // Factures disponibles pour affecter le paiement au recouvrement.
          const inv = await insuranceApi.listInvoices({
            structure_id: structureFilter || undefined,
          })
          setInvoices(inv.data?.items || [])
          const s = await insuranceApi.listStructures()
          setStructures(s.data || [])
          break
        }
        default:
          break
      }
    } catch (error) {
      showError(error, 'Chargement impossible')
    } finally {
      setLoading(false)
    }
  }, [tab, search, structureFilter, statusFilter, dateFrom, dateTo, addToast])

  useEffect(() => { load() }, [load])

  const openDialog = (kind, item = null) => {
    setDialog({ kind, id: item?.id || null })
    setForm(
      item
        ? { ...item }
        : kind === 'structure' ? { ...EMPTY_STRUCTURE } : { ...EMPTY_EMPLOYER }
    )
  }

  const saveEntity = async (event) => {
    event.preventDefault()
    if (!canManage) return
    setSaving(true)
    try {
      const payload = { ...form }
      delete payload.id
      delete payload.created_at
      delete payload.updated_at
      const resource = dialog.kind === 'structure' ? 'structures' : 'employers'
      if (dialog.id) {
        await insuranceApi[`update${dialog.kind === 'structure' ? 'Structure' : 'Employer'}`](dialog.id, payload)
      } else {
        await insuranceApi[`create${dialog.kind === 'structure' ? 'Structure' : 'Employer'}`](payload)
      }
      addToast({ type: 'success', title: 'Enregistré', message: `${resource} mis à jour` })
      setDialog(null)
      load()
    } catch (error) {
      showError(error, 'Enregistrement impossible')
    } finally {
      setSaving(false)
    }
  }

  const removeEntity = async () => {
    if (!dialog?.id || !canManage) return
    setSaving(true)
    try {
      if (dialog.kind === 'structure') await insuranceApi.deleteStructure(dialog.id)
      else await insuranceApi.deleteEmployer(dialog.id)
      addToast({ type: 'success', title: 'Supprimé' })
      setDialog(null)
      load()
    } catch (error) {
      showError(error, 'Suppression impossible')
    } finally {
      setSaving(false)
    }
  }

  const generateInvoice = async (event) => {
    event.preventDefault()
    const insuranceStructureId = Number(invoiceForm.insurance_structure_id)
    if (!Number.isInteger(insuranceStructureId) || insuranceStructureId <= 0) {
      addToast({ type: 'warning', title: 'Assureur requis', message: 'Sélectionnez un assureur avant de générer la facture.' })
      return
    }
    if (!invoiceForm.period_start || !invoiceForm.period_end) {
      addToast({ type: 'warning', title: 'Période requise', message: 'Renseignez les dates de début et de fin.' })
      return
    }
    if (invoiceForm.period_start > invoiceForm.period_end) {
      addToast({ type: 'warning', title: 'Période invalide', message: 'La date de début doit précéder la date de fin.' })
      return
    }
    try {
      const response = await insuranceApi.generateInvoice({
        ...invoiceForm,
        insurance_structure_id: insuranceStructureId,
      })
      addToast({
        type: 'success', title: 'Facture générée',
        message: response.data?.invoice_number || '',
      })
      setTab('invoices')
      load()
    } catch (error) {
      showError(error, 'Génération impossible')
    }
  }

  const recordPayment = async (event) => {
    event.preventDefault()
    const allocations = paymentAllocations
      .filter((row) => row.invoice_id && Number(row.amount) > 0)
      .map((row) => ({ invoice_id: Number(row.invoice_id), amount: Number(row.amount) }))
    try {
      await insuranceApi.recordPayment({
        ...paymentForm,
        insurance_structure_id: Number(paymentForm.insurance_structure_id),
        amount: Number(paymentForm.amount),
        allocations,
      })
      addToast({ type: 'success', title: 'Paiement enregistré' })
      setPaymentForm({ insurance_structure_id: '', amount: '', method: '', reference: '', notes: '' })
      setPaymentAllocations([])
      load()
    } catch (error) {
      showError(error, 'Paiement impossible')
    }
  }

  const addAllocationRow = () => {
    setPaymentAllocations((rows) => [...rows, { invoice_id: '', amount: '' }])
  }

  const updateAllocationRow = (index, patch) => {
    setPaymentAllocations((rows) =>
      rows.map((row, rowIndex) => (rowIndex === index ? { ...row, ...patch } : row))
    )
  }

  const removeAllocationRow = (index) => {
    setPaymentAllocations((rows) => rows.filter((_, rowIndex) => rowIndex !== index))
  }

  const openInvoiceDetail = async (invoice) => {
    setInvoiceDetailLoading(true)
    try {
      const response = await insuranceApi.getInvoice(invoice.id)
      const data = response.data || {}
      setInvoiceDetail(data)
      setInvoiceEdit({ due_date: data.due_date || '', notes: data.notes || '' })
    } catch (error) {
      showError(error, 'Impossible de charger la facture')
    } finally {
      setInvoiceDetailLoading(false)
    }
  }

  const refreshInvoiceDetail = async (invoiceId) => {
    const response = await insuranceApi.getInvoice(invoiceId)
    const data = response.data || {}
    setInvoiceDetail(data)
    setInvoiceEdit({ due_date: data.due_date || '', notes: data.notes || '' })
  }

  const saveInvoiceEdits = async () => {
    if (!invoiceDetail) return
    setSavingInvoice(true)
    try {
      await insuranceApi.updateInvoice(invoiceDetail.id, {
        due_date: invoiceEdit.due_date || null,
        notes: invoiceEdit.notes || null,
      })
      addToast({ type: 'success', title: 'Facture mise à jour' })
      await refreshInvoiceDetail(invoiceDetail.id)
      await load()
    } catch (error) {
      showError(error, 'Mise à jour impossible')
    } finally {
      setSavingInvoice(false)
    }
  }

  const changeInvoiceStatus = async (id, status) => {
    try {
      await insuranceApi.updateInvoiceStatus(id, status)
      addToast({ type: 'success', title: 'Statut mis à jour' })
      load()
    } catch (error) {
      showError(error, 'Mise à jour impossible')
    }
  }

  const printInvoice = async (invoice) => {
    try {
      const response = await insuranceApi.getInvoice(invoice.id)
      const data = response.data || {}
      const lines = data.lines || []
      const html = `<!DOCTYPE html><html><head><meta charset="utf-8"><title>${data.invoice_number}</title>
        <style>body{font-family:Arial,sans-serif;margin:24px;color:#222}table{width:100%;border-collapse:collapse;margin-top:16px}
        th,td{border:1px solid #ccc;padding:6px;font-size:12px;text-align:left}h1{font-size:18px}</style></head><body>
        <h1>Pharma 360 — Facture ${data.invoice_number}</h1>
        <p>Assureur : ${data.structure_name || ''} · Période : ${data.period_start} → ${data.period_end}<br>
        Échéance : ${data.due_date || '-'} · Statut : ${data.status || ''}</p>
        <table><thead><tr><th>Ticket</th><th>Date</th><th>Assuré</th><th>Patient</th><th>Employeur</th><th>Police</th><th>Adhérent</th><th>Prescripteur</th><th>Total</th><th>Assureur</th><th>Client</th></tr></thead>
        <tbody>${lines.map((l) => `<tr><td>${l.sale_number || l.sale_id}</td><td>${l.sale_date ? formatDate(l.sale_date) : ''}</td><td>${l.assured_name || ''}</td><td>${l.patient_name || ''}</td><td>${l.employer_name || ''}</td><td>${l.policy_number || ''}</td><td>${l.member_number || ''}</td><td>${l.prescriber_name || ''}</td><td>${formatCurrency(l.total_amount)}</td><td>${formatCurrency(l.insurance_amount)}</td><td>${formatCurrency(l.patient_amount)}</td></tr>`).join('')}</tbody></table>
        <p style="text-align:right;margin-top:16px"><strong>Total assureur : ${formatCurrency(data.total_amount)}</strong><br>
        Payé : ${formatCurrency(data.paid_amount)} · Solde : ${formatCurrency(data.remaining)}</p>
        <script>window.print()</script></body></html>`
      const win = window.open('', '_blank')
      if (!win) throw new Error('Autorisez les pop-ups pour imprimer')
      win.document.write(html)
      win.document.close()
    } catch (error) {
      showError(error, 'Impression impossible')
    }
  }

  const exportCsv = (rows, filename, headers) => {
    if (!rows.length) return
    const escapeCsv = (value) => `"${String(value ?? '').replace(/"/g, '""')}"`
    const csv = [headers.map(escapeCsv).join(';'), ...rows.map((row) => row.map(escapeCsv).join(';'))].join('\n')
    downloadBlob(new Blob(['\ufeff' + csv], { type: 'text/csv;charset=utf-8' }), filename)
  }

  const filters = (
    <div className="mb-4 flex flex-wrap items-end gap-2">
      <div className="min-w-[180px] flex-1">
        <Label>Recherche</Label>
        <Input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Nom, téléphone, police…" />
      </div>
      {(tab === 'clients' || tab === 'sales' || tab === 'invoices' || tab === 'payments') && (
        <div className="min-w-[160px]">
          <Label>Assureur</Label>
          <SearchSelect
            clientOnly
            className="w-56"
            value={structureFilter || ''}
            onChange={setStructureFilter}
            fallbackOptions={structures}
            mapOption={(structure) => ({ value: structure.id, label: structure.name })}
            entityLabel="Assureur"
            placeholder="Rechercher un assureur..."
            emptyLabel="Tous les assureurs"
          />
        </div>
      )}
      {(tab === 'sales' || tab === 'invoices') && (
        <div className="min-w-[140px]">
          <Label>Statut</Label>
          <Select value={statusFilter} onValueChange={setStatusFilter}>
            <SelectTrigger><SelectValue placeholder="Tous" /></SelectTrigger>
            <SelectContent>
              <SelectItem value="">Tous</SelectItem>
              {(tab === 'sales'
                ? ['pending', 'paid', 'cancelled', 'refunded']
                : ['Brouillon', 'Emise', 'Envoyee', 'Partiellement payee', 'Payee', 'Annulee', 'En litige']
              ).map((s) => <SelectItem key={s} value={s}>{s}</SelectItem>)}
            </SelectContent>
          </Select>
        </div>
      )}
      {tab === 'sales' && (
        <>
          <div><Label>Du</Label><Input type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} /></div>
          <div><Label>Au</Label><Input type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)} /></div>
        </>
      )}
    </div>
  )

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <div>
            <CardTitle className="flex items-center gap-2"><Shield className="h-5 w-5 text-primary-600" />Assurance</CardTitle>
            <CardDescription>
              Assureurs, employeurs et clients assurés (fiche Client) · ventes, factures et recouvrement.
            </CardDescription>
          </div>
          <Button variant="outline" size="sm" onClick={() => navigate('/customers')}>
            Gérer les clients
          </Button>
        </CardHeader>
        <CardContent>
          <div className="mb-4 flex flex-wrap gap-1 border-b pb-2">
            {TABS.map((item) => (
              <Button
                key={item.id}
                variant={tab === item.id ? 'default' : 'ghost'}
                size="sm"
                onClick={() => setTab(item.id)}
              >
                {item.label}
              </Button>
            ))}
          </div>
          {filters}

          {loading && <p className="text-sm text-gray-500">Chargement…</p>}

          {tab === 'structures' && (
            <div>
              <div className="mb-2 flex items-center justify-between">
                <h3 className="font-semibold">Assureurs</h3>
                {canManage && <Button size="sm" onClick={() => openDialog('structure')}><Plus className="mr-1 h-4 w-4" />Ajouter</Button>}
              </div>
              <Table>
                <TableHeader><TableRow><TableHead>Nom</TableHead><TableHead>Code</TableHead><TableHead>Contact</TableHead><TableHead>Statut</TableHead><TableHead /></TableRow></TableHeader>
                <TableBody>
                  {structures.map((s) => (
                    <TableRow key={s.id}>
                      <TableCell>{s.name}</TableCell><TableCell>{s.code || '-'}</TableCell>
                      <TableCell>{s.contact || s.phone || '-'}</TableCell>
                      <TableCell><Badge variant={s.is_active ? 'success' : 'secondary'}>{s.is_active ? 'Actif' : 'Inactif'}</Badge></TableCell>
                      <TableCell className="text-right">
                        {canManage && (
                          <>
                            <Button variant="ghost" size="sm" onClick={() => openDialog('structure', s)}>Modifier</Button>
                            <Button variant="ghost" size="sm" className="text-danger-500" onClick={() => setDialog({ kind: 'structure', id: s.id, delete: true })}>Supprimer</Button>
                          </>
                        )}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          )}

          {tab === 'employers' && (
            <div>
              <div className="mb-2 flex items-center justify-between">
                <h3 className="font-semibold">Employeurs</h3>
                {canManage && <Button size="sm" onClick={() => openDialog('employer')}><Plus className="mr-1 h-4 w-4" />Ajouter</Button>}
              </div>
              <Table>
                <TableHeader><TableRow><TableHead>Nom</TableHead><TableHead>Téléphone</TableHead><TableHead>Email</TableHead><TableHead>Adresse</TableHead><TableHead /></TableRow></TableHeader>
                <TableBody>
                  {employers.map((e) => (
                    <TableRow key={e.id}>
                      <TableCell>{e.name}</TableCell><TableCell>{e.phone || '-'}</TableCell>
                      <TableCell>{e.email || '-'}</TableCell><TableCell>{e.address || '-'}</TableCell>
                      <TableCell className="text-right">
                        {canManage && (
                          <>
                            <Button variant="ghost" size="sm" onClick={() => openDialog('employer', e)}>Modifier</Button>
                            <Button variant="ghost" size="sm" className="text-danger-500" onClick={() => setDialog({ kind: 'employer', id: e.id, delete: true })}>Supprimer</Button>
                          </>
                        )}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          )}

          {tab === 'clients' && (
            <div>
              <div className="mb-2 flex items-center justify-between">
                <h3 className="font-semibold">Clients assurés</h3>
                <Button size="sm" variant="outline" onClick={() => navigate('/customers')}>
                  Créer depuis la fiche Client
                </Button>
              </div>
              <Table>
                <TableHeader><TableRow><TableHead>Client</TableHead><TableHead>Assureur</TableHead><TableHead>Employeur</TableHead><TableHead>Police</TableHead><TableHead>Adhérent</TableHead><TableHead>Taux</TableHead><TableHead>Catégories non couvertes</TableHead></TableRow></TableHeader>
                <TableBody>
                  {clients.map((c) => (
                    <TableRow key={c.id}>
                      <TableCell>{c.name}<br /><span className="text-xs text-gray-500">{c.phone || ''}</span></TableCell>
                      <TableCell>{c.structure_name || '-'}</TableCell>
                      <TableCell>{c.employer_name || '-'}</TableCell>
                      <TableCell>{c.policy_number || '-'}</TableCell>
                      <TableCell>{c.member_number || '-'}</TableCell>
                      <TableCell>{Number(c.coverage_rate || 0)}%</TableCell>
                      <TableCell>{(c.uncovered_category_names || []).join(', ') || 'Aucune'}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          )}

          {tab === 'sales' && (
            <div>
              <div className="mb-2 flex items-center justify-between">
                <h3 className="font-semibold">Ventes sous assurance</h3>
                <Button variant="outline" size="sm" onClick={() => exportCsv(
                  sales.map((s) => [s.sale_number, s.created_at, s.customer_name, s.insurer_snapshot || s.structure_name, s.total, s.insurance_amount, s.patient_amount, s.status]),
                  'ventes-assurance.csv',
                  ['N°', 'Date', 'Client', 'Assureur', 'Total', 'Part assureur', 'Part client', 'Statut'],
                )}><Printer className="mr-1 h-4 w-4" />Exporter</Button>
              </div>
              <Table>
                <TableHeader><TableRow><TableHead>N°</TableHead><TableHead>Date</TableHead><TableHead>Assuré</TableHead><TableHead>Assureur</TableHead><TableHead>Employeur</TableHead><TableHead>Total</TableHead><TableHead>Assureur</TableHead><TableHead>Client</TableHead><TableHead>Statut</TableHead></TableRow></TableHeader>
                <TableBody>
                  {sales.map((s) => (
                    <TableRow
                      key={s.id}
                      className={s.id ? 'cursor-pointer' : undefined}
                      onClick={s.id ? () => setSaleDetailId(s.id) : undefined}
                      title={s.id ? 'Cliquez pour voir le détail de la vente' : undefined}
                    >
                      <TableCell>
                        {s.id ? (
                          <button
                            type="button"
                            className="font-medium text-primary-600 underline-offset-2 hover:underline dark:text-primary-300"
                            onClick={(event) => { event.stopPropagation(); setSaleDetailId(s.id) }}
                          >
                            {s.sale_number || `#${s.id}`}
                          </button>
                        ) : (s.sale_number || '-')}
                      </TableCell>
                      <TableCell>{s.created_at ? formatDate(s.created_at) : '-'}</TableCell>
                      <TableCell>{s.insured_customer_name || s.customer_name || '-'}</TableCell>
                      <TableCell>{s.insurer_snapshot || s.structure_name || '-'}</TableCell>
                      <TableCell>{s.employer_snapshot || '-'}</TableCell>
                      <TableCell>{formatCurrency(s.total)}</TableCell>
                      <TableCell>{formatCurrency(s.insurance_amount)}</TableCell>
                      <TableCell>{formatCurrency(s.patient_amount)}</TableCell>
                      <TableCell>{s.status}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          )}

          {tab === 'invoices' && (
            <div className="space-y-4">
              {canManage && (
                <Card>
                  <CardHeader><CardTitle className="text-base"><FileText className="mr-2 inline h-4 w-4" />Générer une facture</CardTitle></CardHeader>
                  <CardContent>
                    <form onSubmit={generateInvoice} className="grid grid-cols-1 gap-3 md:grid-cols-5">
                      <div><Label>Assureur</Label>
                        <SearchSelect
                          clientOnly
                          value={invoiceForm.insurance_structure_id || ''}
                          onChange={(v) => setInvoiceForm((prev) => ({ ...prev, insurance_structure_id: v }))}
                          fallbackOptions={structures}
                          mapOption={(structure) => ({ value: structure.id, label: structure.name })}
                          entityLabel="Assureur"
                          placeholder="Rechercher un assureur..."
                          emptyLabel="Choisir un assureur"
                        />
                      </div>
                      <div><Label>Du</Label><Input type="date" required value={invoiceForm.period_start} onChange={(e) => setInvoiceForm({ ...invoiceForm, period_start: e.target.value })} /></div>
                      <div><Label>Au</Label><Input type="date" required value={invoiceForm.period_end} onChange={(e) => setInvoiceForm({ ...invoiceForm, period_end: e.target.value })} /></div>
                      <div><Label>Échéance</Label><Input type="date" value={invoiceForm.due_date} onChange={(e) => setInvoiceForm({ ...invoiceForm, due_date: e.target.value })} /></div>
                      <div className="flex items-end"><Button type="submit" className="w-full">Générer</Button></div>
                    </form>
                  </CardContent>
                </Card>
              )}
              <Table>
                <TableHeader><TableRow><TableHead>N°</TableHead><TableHead>Assureur</TableHead><TableHead>Période</TableHead><TableHead>Montant</TableHead><TableHead>Payé</TableHead><TableHead>Solde</TableHead><TableHead>Statut</TableHead><TableHead /></TableRow></TableHeader>
                <TableBody>
                  {invoices.map((inv) => (
                    <TableRow key={inv.id}>
                      <TableCell>{inv.invoice_number}</TableCell>
                      <TableCell>{inv.structure_name || '-'}</TableCell>
                      <TableCell>{inv.period_start} → {inv.period_end}</TableCell>
                      <TableCell>{formatCurrency(inv.total_amount)}</TableCell>
                      <TableCell>{formatCurrency(inv.paid_amount)}</TableCell>
                      <TableCell>{formatCurrency(inv.remaining)}</TableCell>
                      <TableCell><Badge variant={['Payee', 'Partiellement payee'].includes(inv.status) ? 'success' : 'warning'}>{inv.status}</Badge></TableCell>
                      <TableCell className="text-right">
                        <Button variant="ghost" size="sm" onClick={() => openInvoiceDetail(inv)}>
                          <Eye className="mr-1 h-4 w-4" />Ouvrir
                        </Button>
                        <Button variant="ghost" size="sm" onClick={() => printInvoice(inv)}><Printer className="mr-1 h-4 w-4" />Imprimer</Button>
                        {canManage && (
                          <Select value="" onValueChange={(v) => changeInvoiceStatus(inv.id, v)}>
                            <SelectTrigger className="h-8 w-32"><SelectValue placeholder="Statut" /></SelectTrigger>
                            <SelectContent>
                              {['Emise', 'Envoyee', 'Payee', 'Annulee', 'En litige'].map((s) => <SelectItem key={s} value={s}>{s}</SelectItem>)}
                            </SelectContent>
                          </Select>
                        )}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          )}

          {tab === 'payments' && (
            <div>
              {canManage && (
                <Card className="mb-4">
                  <CardHeader><CardTitle className="text-base"><Receipt className="mr-2 inline h-4 w-4" />Enregistrer un paiement / recouvrement</CardTitle></CardHeader>
                  <CardContent>
                    <form onSubmit={recordPayment} className="space-y-4">
                      <div className="grid grid-cols-1 gap-3 md:grid-cols-6">
                        <div><Label>Assureur</Label>
                          <SearchSelect
                            clientOnly
                            value={paymentForm.insurance_structure_id || ''}
                            onChange={(v) => setPaymentForm((prev) => ({ ...prev, insurance_structure_id: v }))}
                            fallbackOptions={structures}
                            mapOption={(structure) => ({ value: structure.id, label: structure.name })}
                            entityLabel="Assureur"
                            placeholder="Rechercher un assureur..."
                            emptyLabel="Choisir un assureur"
                          />
                        </div>
                        <div><Label>Montant</Label><Input type="number" min="0" step="0.01" required value={paymentForm.amount} onChange={(e) => setPaymentForm({ ...paymentForm, amount: e.target.value })} /></div>
                        <div><Label>Méthode</Label><Input value={paymentForm.method} onChange={(e) => setPaymentForm({ ...paymentForm, method: e.target.value })} placeholder="Chèque, virement…" /></div>
                        <div><Label>Référence</Label><Input value={paymentForm.reference} onChange={(e) => setPaymentForm({ ...paymentForm, reference: e.target.value })} /></div>
                        <div><Label>Notes</Label><Input value={paymentForm.notes} onChange={(e) => setPaymentForm({ ...paymentForm, notes: e.target.value })} /></div>
                        <div className="flex items-end"><Button type="submit" className="w-full">Enregistrer</Button></div>
                      </div>

                      <div className="space-y-2 rounded-lg border border-black/[0.08] p-3 dark:border-white/10">
                        <div className="flex items-center justify-between">
                          <div>
                            <Label>Affectation aux factures</Label>
                            <p className="text-xs text-gray-500">
                              Rattachez tout ou partie du paiement aux factures de recouvrement concernées.
                            </p>
                          </div>
                          <Button type="button" variant="outline" size="sm" onClick={addAllocationRow}>
                            <Plus className="mr-1 h-4 w-4" />Ajouter
                          </Button>
                        </div>
                        {paymentAllocations.length === 0 && (
                          <p className="text-sm text-gray-500">
                            Aucune affectation : le paiement restera un acompte non rattaché.
                          </p>
                        )}
                        {paymentAllocations.map((row, index) => {
                          const options = invoices.filter(
                            (inv) =>
                              !paymentForm.insurance_structure_id ||
                              String(inv.insurance_structure_id) === String(paymentForm.insurance_structure_id)
                          )
                          return (
                            <div key={`allocation-${index}`} className="flex flex-wrap items-center gap-2">
                              <div className="min-w-[240px] flex-1">
                                <Select
                                  value={row.invoice_id}
                                  onValueChange={(value) => updateAllocationRow(index, { invoice_id: value })}
                                >
                                  <SelectTrigger><SelectValue placeholder="Choisir une facture" /></SelectTrigger>
                                  <SelectContent>
                                    {options.length === 0 && (
                                      <SelectItem value="__none" disabled>Aucune facture pour cet assureur</SelectItem>
                                    )}
                                    {options.map((inv) => (
                                      <SelectItem key={inv.id} value={String(inv.id)}>
                                        {inv.invoice_number} · reste {formatCurrency(inv.remaining)}
                                      </SelectItem>
                                    ))}
                                  </SelectContent>
                                </Select>
                              </div>
                              <Input
                                type="number"
                                min="0"
                                step="0.01"
                                className="w-40"
                                placeholder="Montant"
                                value={row.amount}
                                onChange={(e) => updateAllocationRow(index, { amount: e.target.value })}
                              />
                              <Button
                                type="button"
                                variant="ghost"
                                size="icon"
                                onClick={() => removeAllocationRow(index)}
                                title="Retirer cette affectation"
                              >
                                <Trash2 className="h-4 w-4 text-danger-500" />
                              </Button>
                            </div>
                          )
                        })}
                      </div>
                    </form>
                  </CardContent>
                </Card>
              )}
              <Table>
                <TableHeader><TableRow><TableHead>Date</TableHead><TableHead>Assureur</TableHead><TableHead>Montant</TableHead><TableHead>Méthode</TableHead><TableHead>Référence</TableHead><TableHead>Notes</TableHead></TableRow></TableHeader>
                <TableBody>
                  {payments.map((p) => (
                    <TableRow key={p.id}>
                      <TableCell>{p.created_at ? formatDate(p.created_at) : '-'}</TableCell>
                      <TableCell>{p.structure_name || '-'}</TableCell>
                      <TableCell>{formatCurrency(p.amount)}</TableCell>
                      <TableCell>{p.method || '-'}</TableCell>
                      <TableCell>{p.reference || '-'}</TableCell>
                      <TableCell>{p.notes || '-'}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          )}
        </CardContent>
      </Card>

      {dialog && !dialog.delete && (
        <Dialog open onOpenChange={(open) => !open && setDialog(null)}>
          <DialogContent>
            <form onSubmit={saveEntity}>
              <DialogHeader>
                <DialogTitle>{dialog.id ? 'Modifier' : 'Ajouter'} {dialog.kind === 'structure' ? 'un assureur' : 'un employeur'}</DialogTitle>
              </DialogHeader>
              <div className="space-y-3 py-4">
                <div><Label>Nom *</Label><Input required value={form.name || ''} onChange={(e) => setForm({ ...form, name: e.target.value })} /></div>
                {dialog.kind === 'structure' ? (
                  <>
                    <div><Label>Code</Label><Input value={form.code || ''} onChange={(e) => setForm({ ...form, code: e.target.value })} /></div>
                    <div><Label>Contact</Label><Input value={form.contact || ''} onChange={(e) => setForm({ ...form, contact: e.target.value })} /></div>
                    <div className="grid grid-cols-2 gap-3">
                      <div><Label>Téléphone</Label><Input value={form.phone || ''} onChange={(e) => setForm({ ...form, phone: e.target.value })} /></div>
                      <div><Label>Email</Label><Input value={form.email || ''} onChange={(e) => setForm({ ...form, email: e.target.value })} /></div>
                    </div>
                    <div><Label>Adresse</Label><Input value={form.address || ''} onChange={(e) => setForm({ ...form, address: e.target.value })} /></div>
                    <label className="flex items-center gap-2 text-sm">
                      <input type="checkbox" checked={Boolean(form.is_active)} onChange={(e) => setForm({ ...form, is_active: e.target.checked })} />
                      Actif
                    </label>
                  </>
                ) : (
                  <>
                    <div className="grid grid-cols-2 gap-3">
                      <div><Label>Téléphone</Label><Input value={form.phone || ''} onChange={(e) => setForm({ ...form, phone: e.target.value })} /></div>
                      <div><Label>Email</Label><Input value={form.email || ''} onChange={(e) => setForm({ ...form, email: e.target.value })} /></div>
                    </div>
                    <div><Label>Adresse</Label><Input value={form.address || ''} onChange={(e) => setForm({ ...form, address: e.target.value })} /></div>
                    <div><Label>Notes</Label><Input value={form.notes || ''} onChange={(e) => setForm({ ...form, notes: e.target.value })} /></div>
                  </>
                )}
              </div>
              <DialogFooter>
                <Button type="button" variant="outline" onClick={() => setDialog(null)}>Annuler</Button>
                <Button type="submit" disabled={saving}>{saving ? 'Enregistrement…' : 'Enregistrer'}</Button>
              </DialogFooter>
            </form>
          </DialogContent>
        </Dialog>
      )}

      {dialog?.delete && (
        <Dialog open onOpenChange={(open) => !open && setDialog(null)}>
          <DialogContent>
            <DialogHeader><DialogTitle>Confirmer la suppression</DialogTitle></DialogHeader>
            <p className="py-4 text-sm text-gray-600">Cette action est irréversible.</p>
            <DialogFooter>
              <Button variant="outline" onClick={() => setDialog(null)}>Annuler</Button>
              <Button variant="destructive" onClick={removeEntity} disabled={saving}>Supprimer</Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      )}

      {invoiceDetailLoading && (
        <p className="text-sm text-gray-500">Chargement de la facture…</p>
      )}

      {invoiceDetail && (
        <Dialog open onOpenChange={(open) => !open && setInvoiceDetail(null)}>
          <DialogContent className="max-h-[88vh] max-w-5xl overflow-y-auto">
            <DialogHeader>
              <DialogTitle className="flex flex-wrap items-center gap-2">
                <FileText className="h-5 w-5 text-primary-600" />
                Facture {invoiceDetail.invoice_number}
                <Badge variant={['Payee', 'Partiellement payee'].includes(invoiceDetail.status) ? 'success' : 'warning'}>
                  {invoiceDetail.status}
                </Badge>
              </DialogTitle>
            </DialogHeader>

            <div className="space-y-5 py-2 text-sm">
              <div className="grid grid-cols-2 gap-x-6 gap-y-2 md:grid-cols-4">
                <p><strong>Assureur :</strong> {invoiceDetail.structure_name || '—'}</p>
                <p><strong>Période :</strong> {invoiceDetail.period_start} → {invoiceDetail.period_end}</p>
                <p><strong>Total :</strong> {formatCurrency(invoiceDetail.total_amount)}</p>
                <p><strong>Payé :</strong> {formatCurrency(invoiceDetail.paid_amount)}</p>
                <p><strong>Solde :</strong> {formatCurrency(invoiceDetail.remaining)}</p>
                <div>
                  <Label>Échéance</Label>
                  <Input
                    type="date"
                    value={invoiceEdit.due_date || ''}
                    onChange={(e) => setInvoiceEdit((prev) => ({ ...prev, due_date: e.target.value }))}
                    disabled={!canManage}
                  />
                </div>
                <div className="col-span-2">
                  <Label>Notes</Label>
                  <Input
                    value={invoiceEdit.notes || ''}
                    onChange={(e) => setInvoiceEdit((prev) => ({ ...prev, notes: e.target.value }))}
                    disabled={!canManage}
                    placeholder="Référence de la facture, observations…"
                  />
                </div>
              </div>

              <div>
                <h4 className="mb-2 font-semibold">Tickets de caisse rattachés</h4>
                <div className="overflow-x-auto">
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>Ticket</TableHead>
                        <TableHead>Date</TableHead>
                        <TableHead>Assuré</TableHead>
                        <TableHead>Patient</TableHead>
                        <TableHead>Employeur</TableHead>
                        <TableHead>Police</TableHead>
                        <TableHead>Total</TableHead>
                        <TableHead>Part assureur</TableHead>
                        <TableHead>Part client</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {(invoiceDetail.lines || []).map((line) => (
                        <TableRow key={line.id}>
                          <TableCell>
                            <button
                              type="button"
                              className="font-medium text-primary-600 underline-offset-2 hover:underline dark:text-primary-300"
                              onClick={() => setSaleDetailId(line.sale_id)}
                              title="Voir le détail de la vente"
                            >
                              {line.sale_number || `#${line.sale_id}`}
                            </button>
                          </TableCell>
                          <TableCell>{line.sale_date ? formatDate(line.sale_date) : '—'}</TableCell>
                          <TableCell>{line.assured_name || '—'}</TableCell>
                          <TableCell>{line.patient_name || '—'}</TableCell>
                          <TableCell>{line.employer_name || '—'}</TableCell>
                          <TableCell>{line.policy_number || '—'}</TableCell>
                          <TableCell>{formatCurrency(line.total_amount)}</TableCell>
                          <TableCell>{formatCurrency(line.insurance_amount)}</TableCell>
                          <TableCell>{formatCurrency(line.patient_amount)}</TableCell>
                        </TableRow>
                      ))}
                      {(invoiceDetail.lines || []).length === 0 && (
                        <TableRow>
                          <TableCell colSpan={9} className="py-4 text-center text-gray-500">
                            Aucun ticket rattaché à cette facture.
                          </TableCell>
                        </TableRow>
                      )}
                    </TableBody>
                  </Table>
                </div>
              </div>

              <div>
                <h4 className="mb-2 font-semibold">Paiements rattachés</h4>
                <div className="overflow-x-auto">
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>Date</TableHead>
                        <TableHead>Montant</TableHead>
                        <TableHead>Méthode</TableHead>
                        <TableHead>Référence</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {(invoiceDetail.payments || []).map((payment) => (
                        <TableRow key={payment.id}>
                          <TableCell>{payment.payment_date ? formatDate(payment.payment_date) : '—'}</TableCell>
                          <TableCell>{formatCurrency(payment.amount)}</TableCell>
                          <TableCell>{payment.method || '—'}</TableCell>
                          <TableCell>{payment.reference || '—'}</TableCell>
                        </TableRow>
                      ))}
                      {(invoiceDetail.payments || []).length === 0 && (
                        <TableRow>
                          <TableCell colSpan={4} className="py-4 text-center text-gray-500">
                            Aucun paiement rattaché à cette facture.
                          </TableCell>
                        </TableRow>
                      )}
                    </TableBody>
                  </Table>
                </div>
              </div>
            </div>

            <DialogFooter>
              <Button variant="outline" onClick={() => setInvoiceDetail(null)}>Fermer</Button>
              <Button variant="outline" onClick={() => printInvoice(invoiceDetail)}>
                <Printer className="mr-1 h-4 w-4" />Imprimer
              </Button>
              {canManage && (
                <Button onClick={saveInvoiceEdits} disabled={savingInvoice}>
                  {savingInvoice ? 'Enregistrement…' : 'Enregistrer les modifications'}
                </Button>
              )}
            </DialogFooter>
          </DialogContent>
        </Dialog>
      )}

      <SaleDetailsModal
        open={saleDetailId !== null}
        saleId={saleDetailId}
        onClose={() => setSaleDetailId(null)}
      />
    </div>
  )
}
