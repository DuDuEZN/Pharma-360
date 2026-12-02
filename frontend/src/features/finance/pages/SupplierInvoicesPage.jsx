import React, { useCallback, useEffect, useMemo, useState } from 'react'
import {
  AlertTriangle,
  FileText,
  Plus,
  RefreshCw,
  Search,
  Wallet,
} from 'lucide-react'

import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card.jsx'
import { Button } from '@/components/ui/button.jsx'
import { Input } from '@/components/ui/input.jsx'
import { Label } from '@/components/ui/label.jsx'
import { Badge } from '@/components/ui/badge.jsx'
import { Modal, ModalBody, ModalFooter, ModalHeader } from '@/components/ui/Modal'
import { Skeleton } from '@/components/ui/Skeleton'
import { formatCurrency, formatDate } from '@/lib/utils'
import { scanUrl } from '@/lib/files'
import financeApi from '../api'

const METHOD_LABELS = {
  CASH: 'Espèces',
  BANK: 'Banque',
  MOBILE_MONEY: 'Mobile Money',
  CARD: 'Carte',
  OTHER: 'Autre',
}

const STATUS_LABELS = {
  OPEN: 'À payer',
  PARTIAL: 'Partiellement payée',
  PAID: 'Payée',
  CANCELLED: 'Annulée',
}

const STATUS_VARIANTS = {
  OPEN: 'secondary',
  PARTIAL: 'default',
  PAID: 'outline',
  CANCELLED: 'destructive',
}

const today = () => new Date().toISOString().slice(0, 10)
const firstDayOfMonth = () => {
  const date = new Date()
  return new Date(date.getFullYear(), date.getMonth(), 1)
    .toISOString()
    .slice(0, 10)
}
const idempotencyKey = (prefix) =>
  `${prefix}-${Date.now()}-${Math.random().toString(36).slice(2)}`

const emptyInvoice = {
  supplier_name: '',
  supplier_phone: '',
  reference: '',
  description: '',
  original_amount: '',
  issue_date: today(),
  due_date: '',
  account_code: '',
  notes: '',
  attachment_url: '',
}

const emptyPayment = {
  wallet_id: '',
  amount: '',
  payment_date: today(),
  method: 'CASH',
  reference: '',
  notes: '',
}

export default function SupplierInvoicesPage() {
  const [invoices, setInvoices] = useState([])
  const [summary, setSummary] = useState({
    outstanding: 0,
    overdue: 0,
    count: 0,
    by_supplier: {},
  })
  const [wallets, setWallets] = useState([])
  const [filters, setFilters] = useState({
    from: firstDayOfMonth(),
    to: today(),
    status: '',
    overdue: false,
    search: '',
  })
  const [searchInput, setSearchInput] = useState('')
  const [isLoading, setIsLoading] = useState(true)
  const [isSaving, setIsSaving] = useState(false)
  const [error, setError] = useState('')
  const [invoiceOpen, setInvoiceOpen] = useState(false)
  const [attachmentUploading, setAttachmentUploading] = useState(false)
  const [paymentInvoice, setPaymentInvoice] = useState(null)
  const [invoiceForm, setInvoiceForm] = useState(emptyInvoice)
  const [paymentForm, setPaymentForm] = useState(emptyPayment)

  const activeWallets = useMemo(
    () => wallets.filter((wallet) => wallet.is_active !== false),
    [wallets]
  )
  const bySupplier = useMemo(
    () =>
      Object.entries(summary.by_supplier || {}).sort((a, b) => b[1] - a[1]),
    [summary]
  )

  const load = useCallback(async () => {
    setIsLoading(true)
    setError('')
    try {
      const params = { limit: 200 }
      if (filters.from) params.from = filters.from
      if (filters.to) params.to = filters.to
      if (filters.status) params.status = filters.status
      if (filters.overdue) params.overdue = true
      if (filters.search) params.search = filters.search
      const [invoicesResponse, walletsResponse] = await Promise.all([
        financeApi.listSupplierInvoices(params),
        financeApi.listWallets(),
      ])
      setInvoices(invoicesResponse.data.invoices || [])
      setSummary(
        invoicesResponse.data.summary || {
          outstanding: 0,
          overdue: 0,
          count: 0,
          by_supplier: {},
        }
      )
      setWallets(walletsResponse.data.wallets || [])
    } catch (err) {
      setError(
        err?.response?.data?.detail?.message ||
          err?.response?.data?.detail ||
          'Impossible de charger les factures fournisseurs.'
      )
    } finally {
      setIsLoading(false)
    }
  }, [filters])

  useEffect(() => {
    load()
  }, [load])

  const openInvoice = () => {
    setInvoiceForm({ ...emptyInvoice, issue_date: today() })
    setInvoiceOpen(true)
  }

  const handleAttachmentChange = async (event) => {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return
    setAttachmentUploading(true)
    setError('')
    try {
      const response = await financeApi.uploadAttachment(file)
      const path = response.data?.path
      if (path) {
        setInvoiceForm((form) => ({ ...form, attachment_url: path }))
      }
    } catch (err) {
      setError(
        err?.response?.data?.detail?.message ||
          err?.response?.data?.detail ||
          'Téléversement du justificatif impossible.'
      )
    } finally {
      setAttachmentUploading(false)
    }
  }

  const submitInvoice = async (event) => {
    event.preventDefault()
    setIsSaving(true)
    setError('')
    try {
      await financeApi.createSupplierInvoice({
        supplier_name: invoiceForm.supplier_name,
        supplier_phone: invoiceForm.supplier_phone || undefined,
        reference: invoiceForm.reference || undefined,
        description: invoiceForm.description || undefined,
        original_amount: Number(invoiceForm.original_amount),
        issue_date: invoiceForm.issue_date,
        due_date: invoiceForm.due_date || undefined,
        account_code: invoiceForm.account_code || undefined,
        notes: invoiceForm.notes || undefined,
        attachment_url: invoiceForm.attachment_url || undefined,
        idempotency_key: idempotencyKey('supplier-invoice'),
      })
      setInvoiceOpen(false)
      setInvoiceForm(emptyInvoice)
      await load()
    } catch (err) {
      setError(
        err?.response?.data?.detail?.message ||
          err?.response?.data?.detail ||
          "Enregistrement de la facture impossible."
      )
    } finally {
      setIsSaving(false)
    }
  }

  const openPayment = (invoice) => {
    setPaymentInvoice(invoice)
    setPaymentForm({
      ...emptyPayment,
      wallet_id: activeWallets[0]?.id || '',
      amount: invoice.outstanding_amount,
      payment_date: today(),
    })
  }

  const submitPayment = async (event) => {
    event.preventDefault()
    if (!paymentInvoice) return
    setIsSaving(true)
    setError('')
    try {
      await financeApi.paySupplierInvoice(paymentInvoice.id, {
        wallet_id: Number(paymentForm.wallet_id),
        amount: Number(paymentForm.amount),
        payment_date: paymentForm.payment_date,
        method: paymentForm.method,
        reference: paymentForm.reference || undefined,
        notes: paymentForm.notes || undefined,
        idempotency_key: idempotencyKey('supplier-payment'),
      })
      setPaymentInvoice(null)
      setPaymentForm(emptyPayment)
      await load()
    } catch (err) {
      setError(
        err?.response?.data?.detail?.message ||
          err?.response?.data?.detail ||
          'Paiement impossible.'
      )
    } finally {
      setIsSaving(false)
    }
  }

  const cancelInvoice = async (invoice) => {
    if (
      !window.confirm(
        `Annuler la facture ${invoice.reference ? `« ${invoice.reference} » ` : ''}` +
          `de ${formatCurrency(invoice.original_amount)} ? La dette sera supprimée.`
      )
    ) {
      return
    }
    setError('')
    try {
      await financeApi.cancelSupplierInvoice(invoice.id, {
        reason: 'Annulation depuis la liste des factures fournisseurs',
      })
      await load()
    } catch (err) {
      setError(
        err?.response?.data?.detail?.message ||
          err?.response?.data?.detail ||
          'Annulation impossible.'
      )
    }
  }

  return (
    <div className="mx-auto w-full max-w-7xl space-y-6 p-4 lg:p-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-sm font-medium text-muted-foreground">Gestion financière</p>
          <h1 className="text-2xl font-semibold tracking-tight">Factures fournisseurs</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Suivez ce que vous devez aux grossistes et laboratoires, puis payez
            au fur et à mesure.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" onClick={load} disabled={isLoading}>
            <RefreshCw className="mr-2 h-4 w-4" />
            Actualiser
          </Button>
          <Button onClick={openInvoice}>
            <Plus className="mr-2 h-4 w-4" />
            Nouvelle facture
          </Button>
        </div>
      </div>

      {error ? (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700 dark:border-red-900/40 dark:bg-red-950/40 dark:text-red-300">
          {error}
        </div>
      ) : null}

      <div className="grid gap-4 sm:grid-cols-3">
        <Card>
          <CardContent className="p-5">
            <p className="text-sm text-muted-foreground">Total à payer</p>
            <p className="mt-1 text-2xl font-semibold">
              {formatCurrency(summary.outstanding)}
            </p>
            <p className="mt-1 text-xs text-muted-foreground">
              {summary.count} facture{summary.count > 1 ? 's' : ''} en cours
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-5">
            <p className="flex items-center gap-2 text-sm text-muted-foreground">
              <AlertTriangle className="h-4 w-4" /> En retard
            </p>
            <p className="mt-1 text-2xl font-semibold text-amber-600">
              {formatCurrency(summary.overdue)}
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-5">
            <p className="text-sm text-muted-foreground">Principaux fournisseurs</p>
            {bySupplier.length === 0 ? (
              <p className="mt-2 text-sm text-muted-foreground">
                Aucune dette en cours.
              </p>
            ) : (
              <div className="mt-2 space-y-1 text-sm">
                {bySupplier.slice(0, 4).map(([name, amount]) => (
                  <div key={name} className="flex justify-between gap-4">
                    <span className="truncate text-muted-foreground">{name}</span>
                    <span className="font-medium">{formatCurrency(amount)}</span>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader className="gap-3">
          <CardTitle>Journal des factures fournisseurs</CardTitle>
          <form
            className="flex flex-wrap items-end gap-2"
            onSubmit={(event) => {
              event.preventDefault()
              setFilters((current) => ({ ...current, search: searchInput }))
            }}
          >
            <div className="space-y-1">
              <Label htmlFor="invoice-from" className="text-xs">
                Du
              </Label>
              <Input
                id="invoice-from"
                type="date"
                value={filters.from}
                onChange={(event) =>
                  setFilters((current) => ({ ...current, from: event.target.value }))
                }
              />
            </div>
            <div className="space-y-1">
              <Label htmlFor="invoice-to" className="text-xs">
                Au
              </Label>
              <Input
                id="invoice-to"
                type="date"
                value={filters.to}
                onChange={(event) =>
                  setFilters((current) => ({ ...current, to: event.target.value }))
                }
              />
            </div>
            <select
              className="h-10 rounded-md border border-input bg-background px-3 text-sm"
              value={filters.status}
              onChange={(event) =>
                setFilters((current) => ({ ...current, status: event.target.value }))
              }
            >
              <option value="">Tous les statuts</option>
              <option value="OPEN">À payer</option>
              <option value="PARTIAL">Partiellement payées</option>
              <option value="PAID">Payées</option>
              <option value="CANCELLED">Annulées</option>
            </select>
            <label className="flex h-10 items-center gap-2 rounded-md border border-input px-3 text-sm">
              <input
                type="checkbox"
                checked={filters.overdue}
                onChange={(event) =>
                  setFilters((current) => ({
                    ...current,
                    overdue: event.target.checked,
                  }))
                }
              />
              En retard
            </label>
            <div className="relative">
              <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
              <Input
                className="w-52 pl-9"
                placeholder="Fournisseur, référence..."
                value={searchInput}
                onChange={(event) => setSearchInput(event.target.value)}
              />
            </div>
            <Button type="submit" variant="outline">
              Filtrer
            </Button>
          </form>
        </CardHeader>
        <CardContent>
          {isLoading ? (
            <div className="space-y-3">
              {[0, 1, 2].map((item) => (
                <Skeleton key={item} className="h-16 w-full rounded-xl" />
              ))}
            </div>
          ) : invoices.length === 0 ? (
            <p className="py-8 text-center text-sm text-muted-foreground">
              Aucune facture fournisseur pour ces filtres.
            </p>
          ) : (
            <div className="divide-y">
              {invoices.map((invoice) => {
                const canPay =
                  invoice.status !== 'PAID' &&
                  invoice.status !== 'CANCELLED' &&
                  invoice.outstanding_amount > 0
                const canCancel =
                  invoice.status !== 'CANCELLED' && invoice.paid_amount === 0
                return (
                  <div
                    key={invoice.id}
                    className="flex flex-wrap items-center justify-between gap-3 py-3"
                  >
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <FileText className="h-4 w-4 text-muted-foreground" />
                        <p className="font-medium">{invoice.supplier_name}</p>
                        <Badge variant={STATUS_VARIANTS[invoice.status] || 'outline'}>
                          {STATUS_LABELS[invoice.status] || invoice.status}
                        </Badge>
                        {invoice.is_overdue ? (
                          <Badge variant="destructive">
                            En retard de {invoice.days_overdue} j
                          </Badge>
                        ) : null}
                        {invoice.source_module ? (
                          <Badge variant="outline">{invoice.source_module}</Badge>
                        ) : null}
                      </div>
                      <p className="mt-1 text-xs text-muted-foreground">
                        {formatDate(invoice.issue_date)}
                        {invoice.due_date
                          ? ` · échéance ${formatDate(invoice.due_date)}`
                          : ''}
                        {invoice.reference ? ` · ${invoice.reference}` : ''}
                      </p>
                      {invoice.description ? (
                        <p className="mt-1 text-xs text-muted-foreground">
                          {invoice.description}
                        </p>
                      ) : null}
                      {invoice.attachment_url ? (
                        <a
                          href={scanUrl(invoice.attachment_url)}
                          target="_blank"
                          rel="noreferrer"
                          className="mt-1 inline-block text-xs font-medium text-primary-600 underline-offset-2 hover:underline dark:text-primary-300"
                        >
                          Justificatif joint
                        </a>
                      ) : null}
                    </div>
                    <div className="flex flex-wrap items-center gap-4">
                      <div className="text-right">
                        <p className="font-semibold">
                          {formatCurrency(invoice.outstanding_amount)}
                        </p>
                        <p className="text-xs text-muted-foreground">
                          payé {formatCurrency(invoice.paid_amount)} /{' '}
                          {formatCurrency(invoice.original_amount)}
                        </p>
                      </div>
                      <div className="flex gap-2">
                        <Button
                          size="sm"
                          disabled={!canPay}
                          onClick={() => openPayment(invoice)}
                        >
                          Payer
                        </Button>
                        <Button
                          size="sm"
                          variant="outline"
                          disabled={!canCancel}
                          onClick={() => cancelInvoice(invoice)}
                        >
                          Annuler
                        </Button>
                      </div>
                    </div>
                  </div>
                )
              })}
            </div>
          )}
        </CardContent>
      </Card>

      <Modal isOpen={invoiceOpen} onClose={() => setInvoiceOpen(false)}>
        <form onSubmit={submitInvoice}>
          <ModalHeader>Nouvelle facture fournisseur</ModalHeader>
          <ModalBody className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-2">
                <Label htmlFor="invoice-supplier">Fournisseur</Label>
                <Input
                  id="invoice-supplier"
                  required
                  placeholder="Grossiste, laboratoire..."
                  value={invoiceForm.supplier_name}
                  onChange={(event) =>
                    setInvoiceForm((form) => ({
                      ...form,
                      supplier_name: event.target.value,
                    }))
                  }
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="invoice-phone">Téléphone</Label>
                <Input
                  id="invoice-phone"
                  value={invoiceForm.supplier_phone}
                  onChange={(event) =>
                    setInvoiceForm((form) => ({
                      ...form,
                      supplier_phone: event.target.value,
                    }))
                  }
                />
              </div>
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-2">
                <Label htmlFor="invoice-amount">Montant (FCFA)</Label>
                <Input
                  id="invoice-amount"
                  type="number"
                  min="1"
                  step="0.01"
                  required
                  value={invoiceForm.original_amount}
                  onChange={(event) =>
                    setInvoiceForm((form) => ({
                      ...form,
                      original_amount: event.target.value,
                    }))
                  }
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="invoice-reference">Référence</Label>
                <Input
                  id="invoice-reference"
                  placeholder="N° facture fournisseur"
                  value={invoiceForm.reference}
                  onChange={(event) =>
                    setInvoiceForm((form) => ({
                      ...form,
                      reference: event.target.value,
                    }))
                  }
                />
              </div>
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-2">
                <Label htmlFor="invoice-issue">Date de facture</Label>
                <Input
                  id="invoice-issue"
                  type="date"
                  required
                  value={invoiceForm.issue_date}
                  onChange={(event) =>
                    setInvoiceForm((form) => ({
                      ...form,
                      issue_date: event.target.value,
                    }))
                  }
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="invoice-due">Échéance</Label>
                <Input
                  id="invoice-due"
                  type="date"
                  value={invoiceForm.due_date}
                  onChange={(event) =>
                    setInvoiceForm((form) => ({
                      ...form,
                      due_date: event.target.value,
                    }))
                  }
                />
              </div>
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-2">
                <Label htmlFor="invoice-code">Code comptable (facultatif)</Label>
                <Input
                  id="invoice-code"
                  placeholder="Pour l'export expert-comptable"
                  value={invoiceForm.account_code}
                  onChange={(event) =>
                    setInvoiceForm((form) => ({
                      ...form,
                      account_code: event.target.value,
                    }))
                  }
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="invoice-notes">Notes</Label>
                <Input
                  id="invoice-notes"
                  value={invoiceForm.notes}
                  onChange={(event) =>
                    setInvoiceForm((form) => ({
                      ...form,
                      notes: event.target.value,
                    }))
                  }
                />
              </div>
            </div>
            <div className="space-y-2">
              <Label htmlFor="invoice-description">Description</Label>
              <textarea
                id="invoice-description"
                rows={2}
                className="w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
                value={invoiceForm.description}
                onChange={(event) =>
                  setInvoiceForm((form) => ({
                    ...form,
                    description: event.target.value,
                  }))
                }
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="invoice-attachment">Document justificatif (scan, photo ou PDF)</Label>
              <Input
                id="invoice-attachment"
                type="file"
                accept=".jpg,.jpeg,.png,.webp,.pdf"
                onChange={handleAttachmentChange}
                disabled={attachmentUploading}
              />
              {attachmentUploading && (
                <p className="text-xs text-gray-500">Téléversement en cours…</p>
              )}
              {invoiceForm.attachment_url && (
                <div className="flex flex-wrap items-center gap-3 text-sm">
                  <a
                    href={scanUrl(invoiceForm.attachment_url)}
                    target="_blank"
                    rel="noreferrer"
                    className="font-medium text-primary-600 underline-offset-2 hover:underline dark:text-primary-300"
                  >
                    Voir le justificatif joint
                  </a>
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    onClick={() => setInvoiceForm((form) => ({ ...form, attachment_url: '' }))}
                  >
                    Retirer
                  </Button>
                </div>
              )}
            </div>
          </ModalBody>
          <ModalFooter>
            <Button
              type="button"
              variant="outline"
              onClick={() => setInvoiceOpen(false)}
            >
              Annuler
            </Button>
            <Button type="submit" disabled={isSaving}>
              {isSaving ? 'Enregistrement...' : 'Enregistrer'}
            </Button>
          </ModalFooter>
        </form>
      </Modal>

      <Modal isOpen={Boolean(paymentInvoice)} onClose={() => setPaymentInvoice(null)}>
        <form onSubmit={submitPayment}>
          <ModalHeader>Payer la facture fournisseur</ModalHeader>
          <ModalBody className="space-y-4">
            {paymentInvoice ? (
              <div className="rounded-xl border bg-muted/40 px-4 py-3 text-sm">
                <p className="font-medium">{paymentInvoice.supplier_name}</p>
                <p className="text-muted-foreground">
                  Reste à payer : {formatCurrency(paymentInvoice.outstanding_amount)}
                </p>
              </div>
            ) : null}
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-2">
                <Label htmlFor="payment-wallet">Portefeuille qui paie</Label>
                <select
                  id="payment-wallet"
                  required
                  className="h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
                  value={paymentForm.wallet_id}
                  onChange={(event) =>
                    setPaymentForm((form) => ({
                      ...form,
                      wallet_id: event.target.value,
                    }))
                  }
                >
                  <option value="">Choisir</option>
                  {activeWallets.map((wallet) => (
                    <option key={wallet.id} value={wallet.id}>
                      {wallet.name} · {formatCurrency(wallet.current_balance)}
                    </option>
                  ))}
                </select>
              </div>
              <div className="space-y-2">
                <Label htmlFor="payment-amount">Montant (FCFA)</Label>
                <Input
                  id="payment-amount"
                  type="number"
                  min="1"
                  step="0.01"
                  required
                  value={paymentForm.amount}
                  onChange={(event) =>
                    setPaymentForm((form) => ({
                      ...form,
                      amount: event.target.value,
                    }))
                  }
                />
              </div>
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-2">
                <Label htmlFor="payment-date">Date du paiement</Label>
                <Input
                  id="payment-date"
                  type="date"
                  required
                  value={paymentForm.payment_date}
                  onChange={(event) =>
                    setPaymentForm((form) => ({
                      ...form,
                      payment_date: event.target.value,
                    }))
                  }
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="payment-method">Moyen de paiement</Label>
                <select
                  id="payment-method"
                  className="h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
                  value={paymentForm.method}
                  onChange={(event) =>
                    setPaymentForm((form) => ({
                      ...form,
                      method: event.target.value,
                    }))
                  }
                >
                  {Object.entries(METHOD_LABELS).map(([value, label]) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </select>
              </div>
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-2">
                <Label htmlFor="payment-reference">Référence</Label>
                <Input
                  id="payment-reference"
                  placeholder="N° virement, reçu..."
                  value={paymentForm.reference}
                  onChange={(event) =>
                    setPaymentForm((form) => ({
                      ...form,
                      reference: event.target.value,
                    }))
                  }
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="payment-notes">Notes</Label>
                <Input
                  id="payment-notes"
                  value={paymentForm.notes}
                  onChange={(event) =>
                    setPaymentForm((form) => ({
                      ...form,
                      notes: event.target.value,
                    }))
                  }
                />
              </div>
            </div>
            <p className="flex items-start gap-2 text-xs text-muted-foreground">
              <Wallet className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              Le montant sera débité du portefeuille choisi. Un paiement partiel
              laisse le reste à payer sur la facture.
            </p>
          </ModalBody>
          <ModalFooter>
            <Button
              type="button"
              variant="outline"
              onClick={() => setPaymentInvoice(null)}
            >
              Annuler
            </Button>
            <Button type="submit" disabled={isSaving || activeWallets.length === 0}>
              {isSaving ? 'Paiement...' : 'Payer'}
            </Button>
          </ModalFooter>
        </form>
      </Modal>
    </div>
  )
}
