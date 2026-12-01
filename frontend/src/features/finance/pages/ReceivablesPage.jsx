import React, { useCallback, useEffect, useMemo, useState } from 'react'
import { AlertTriangle, Plus, Receipt, RefreshCw, Search } from 'lucide-react'

import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card.jsx'
import { Button } from '@/components/ui/button.jsx'
import { Input } from '@/components/ui/input.jsx'
import { Label } from '@/components/ui/label.jsx'
import { Badge } from '@/components/ui/badge.jsx'
import { Modal, ModalBody, ModalFooter, ModalHeader } from '@/components/ui/Modal'
import { Skeleton } from '@/components/ui/Skeleton'
import { formatCurrency, formatDate } from '@/lib/utils'
import financeApi from '../api'

const TYPE_LABELS = {
  CLIENT: 'Crédit client',
  INSURER: 'Créance assureur',
  OTHER: 'Autre',
}
const FAMILY_TABS = [
  { value: '', label: 'Tout' },
  { value: 'CLIENT', label: 'Crédits clients' },
  { value: 'INSURER', label: 'Créances assureurs' },
  { value: 'OTHER', label: 'Autres' },
]
const STATUS_LABELS = {
  OPEN: 'À encaisser',
  PARTIAL: 'Partiellement encaissé',
  PAID: 'Encaissé',
  CANCELLED: 'Annulé',
}
const METHOD_LABELS = {
  CASH: 'Espèces',
  BANK: 'Banque',
  MOBILE_MONEY: 'Mobile Money',
  CARD: 'Carte',
  OTHER: 'Autre',
}

const today = () => new Date().toISOString().slice(0, 10)
const idempotencyKey = (prefix) =>
  `${prefix}-${Date.now()}-${Math.random().toString(36).slice(2)}`

const emptyCreate = {
  receivable_type: 'CLIENT',
  debtor_name: '',
  debtor_phone: '',
  reference: '',
  original_amount: '',
  issue_date: today(),
  due_date: '',
  notes: '',
}

const emptyCollection = {
  wallet_id: '',
  amount: '',
  write_off_amount: '',
  collection_date: today(),
  method: 'CASH',
  reference: '',
  notes: '',
}

function statusVariant(status) {
  if (status === 'PAID') return 'secondary'
  if (status === 'CANCELLED') return 'outline'
  if (status === 'PARTIAL') return 'default'
  return 'destructive'
}

export default function ReceivablesPage() {
  const [receivables, setReceivables] = useState([])
  const [summary, setSummary] = useState({ outstanding: 0, overdue: 0, by_type: {} })
  const [wallets, setWallets] = useState([])
  const [filters, setFilters] = useState({ type: '', status: '', overdue: false, search: '' })
  const [searchInput, setSearchInput] = useState('')
  const [isLoading, setIsLoading] = useState(true)
  const [isSaving, setIsSaving] = useState(false)
  const [error, setError] = useState('')
  const [createOpen, setCreateOpen] = useState(false)
  const [collectTarget, setCollectTarget] = useState(null)
  const [createForm, setCreateForm] = useState(emptyCreate)
  const [collectionForm, setCollectionForm] = useState(emptyCollection)

  const load = useCallback(async () => {
    setIsLoading(true)
    setError('')
    try {
      const params = { limit: 100 }
      if (filters.type) params.receivable_type = filters.type
      if (filters.status) params.status = filters.status
      if (filters.overdue) params.overdue = true
      if (filters.search) params.search = filters.search
      const [receivablesResponse, walletsResponse] = await Promise.all([
        financeApi.listReceivables(params),
        financeApi.listWallets(),
      ])
      setReceivables(receivablesResponse.data.receivables || [])
      setSummary(receivablesResponse.data.summary || { outstanding: 0, overdue: 0, by_type: {} })
      setWallets(walletsResponse.data.wallets || [])
    } catch (err) {
      setError(
        err?.response?.data?.detail?.message ||
          err?.response?.data?.detail ||
          'Impossible de charger les créances.'
      )
    } finally {
      setIsLoading(false)
    }
  }, [filters])

  useEffect(() => {
    load()
  }, [load])

  const byType = useMemo(() => summary.by_type || {}, [summary])

  const submitCreate = async (event) => {
    event.preventDefault()
    setIsSaving(true)
    setError('')
    try {
      await financeApi.createReceivable({
        receivable_type: createForm.receivable_type,
        debtor: {
          kind: createForm.receivable_type,
          name: createForm.debtor_name,
          phone: createForm.debtor_phone || undefined,
        },
        reference: createForm.reference || undefined,
        original_amount: Number(createForm.original_amount),
        issue_date: createForm.issue_date,
        due_date: createForm.due_date || undefined,
        notes: createForm.notes || undefined,
        idempotency_key: idempotencyKey('receivable'),
      })
      setCreateForm({ ...emptyCreate, issue_date: today() })
      setCreateOpen(false)
      await load()
    } catch (err) {
      setError(
        err?.response?.data?.detail?.message ||
          err?.response?.data?.detail ||
          'Création impossible.'
      )
    } finally {
      setIsSaving(false)
    }
  }

  const openCollection = (receivable) => {
    setCollectTarget(receivable)
    setCollectionForm({
      ...emptyCollection,
      collection_date: today(),
      amount: String(receivable.outstanding_amount),
    })
  }

  const submitCollection = async (event) => {
    event.preventDefault()
    if (!collectTarget) return
    const amount = Number(collectionForm.amount || 0)
    const writeOff = Number(collectionForm.write_off_amount || 0)
    if (amount <= 0) {
      setError("Le montant encaissé doit être supérieur à zéro.")
      return
    }
    if (amount + writeOff > collectTarget.outstanding_amount) {
      setError('Le montant dépasse le reste à encaisser.')
      return
    }
    setIsSaving(true)
    setError('')
    try {
      await financeApi.collectReceivable(collectTarget.id, {
        wallet_id: Number(collectionForm.wallet_id),
        amount,
        write_off_amount: writeOff,
        collection_date: collectionForm.collection_date,
        method: collectionForm.method,
        reference: collectionForm.reference || undefined,
        notes: collectionForm.notes || undefined,
        idempotency_key: idempotencyKey('collection'),
      })
      setCollectTarget(null)
      await load()
    } catch (err) {
      setError(
        err?.response?.data?.detail?.message ||
          err?.response?.data?.detail ||
          'Encaissement impossible.'
      )
    } finally {
      setIsSaving(false)
    }
  }

  return (
    <div className="mx-auto w-full max-w-7xl space-y-6 p-4 lg:p-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-sm font-medium text-muted-foreground">Gestion financière</p>
          <h1 className="text-2xl font-semibold tracking-tight">
            Crédits clients & créances assureurs
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Suivez l'argent que les clients et les assureurs doivent encore à la pharmacie.
          </p>
        </div>
        <div className="flex gap-2">
          <Button variant="outline" onClick={load} disabled={isLoading}>
            <RefreshCw className="mr-2 h-4 w-4" />
            Actualiser
          </Button>
          <Button onClick={() => setCreateOpen(true)}>
            <Plus className="mr-2 h-4 w-4" />
            Nouvelle créance
          </Button>
        </div>
      </div>

      {error ? (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700 dark:border-red-900/40 dark:bg-red-950/40 dark:text-red-300">
          {error}
        </div>
      ) : null}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Card>
          <CardContent className="p-5">
            <p className="text-sm text-muted-foreground">Total à encaisser</p>
            <p className="mt-1 text-2xl font-semibold">{formatCurrency(summary.outstanding)}</p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-5">
            <p className="text-sm text-muted-foreground">Crédits clients</p>
            <p className="mt-1 text-2xl font-semibold">{formatCurrency(byType.CLIENT || 0)}</p>
            <p className="mt-1 text-xs text-muted-foreground">
              Ventes à crédit restant à recouvrer
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-5">
            <p className="text-sm text-muted-foreground">Créances assureurs</p>
            <p className="mt-1 text-2xl font-semibold">{formatCurrency(byType.INSURER || 0)}</p>
            <p className="mt-1 text-xs text-muted-foreground">
              Montants dus par les assurances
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
      </div>

      <div className="flex flex-wrap items-center gap-2">
        {FAMILY_TABS.map((tab) => (
          <Button
            key={tab.value || 'all'}
            size="sm"
            variant={filters.type === tab.value ? 'default' : 'outline'}
            onClick={() =>
              setFilters((current) => ({ ...current, type: tab.value }))
            }
          >
            {tab.label}
          </Button>
        ))}
      </div>

      <Card>
        <CardHeader className="gap-3">
          <CardTitle>Liste des créances</CardTitle>
          <form
            className="flex flex-wrap items-center gap-2"
            onSubmit={(event) => {
              event.preventDefault()
              setFilters((current) => ({ ...current, search: searchInput }))
            }}
          >
            <div className="relative">
              <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
              <Input
                className="w-56 pl-9"
                placeholder="Client, référence..."
                value={searchInput}
                onChange={(event) => setSearchInput(event.target.value)}
              />
            </div>
            <select
              className="h-10 rounded-md border border-input bg-background px-3 text-sm"
              value={filters.type}
              onChange={(event) =>
                setFilters((current) => ({ ...current, type: event.target.value }))
              }
            >
              <option value="">Tous les types</option>
              {Object.entries(TYPE_LABELS).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
            <select
              className="h-10 rounded-md border border-input bg-background px-3 text-sm"
              value={filters.status}
              onChange={(event) =>
                setFilters((current) => ({ ...current, status: event.target.value }))
              }
            >
              <option value="">Tous les statuts</option>
              {Object.entries(STATUS_LABELS).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={filters.overdue}
                onChange={(event) =>
                  setFilters((current) => ({ ...current, overdue: event.target.checked }))
                }
              />
              En retard seulement
            </label>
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
          ) : receivables.length === 0 ? (
            <p className="py-8 text-center text-sm text-muted-foreground">
              Aucune créance pour ces filtres.
            </p>
          ) : (
            <div className="divide-y">
              {receivables.map((receivable) => (
                <div
                  key={receivable.id}
                  className="flex flex-wrap items-center justify-between gap-3 py-3"
                >
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <p className="font-medium">{receivable.debtor_name}</p>
                      <Badge variant="outline">{TYPE_LABELS[receivable.receivable_type]}</Badge>
                      <Badge variant={statusVariant(receivable.status)}>
                        {STATUS_LABELS[receivable.status]}
                      </Badge>
                    </div>
                    <p className="mt-1 text-xs text-muted-foreground">
                      {receivable.reference || `Créance #${receivable.id}`}
                      {receivable.due_date
                        ? ` · échéance ${formatDate(receivable.due_date)}`
                        : ''}
                      {receivable.is_overdue ? ` · ${receivable.days_overdue} j de retard` : ''}
                    </p>
                  </div>
                  <div className="flex items-center gap-4">
                    <div className="text-right">
                      <p className="text-xs text-muted-foreground">Reste à encaisser</p>
                      <p className="font-semibold">
                        {formatCurrency(receivable.outstanding_amount)}
                      </p>
                      <p className="text-xs text-muted-foreground">
                        sur {formatCurrency(receivable.original_amount)}
                      </p>
                    </div>
                    <Button
                      size="sm"
                      disabled={!['OPEN', 'PARTIAL'].includes(receivable.status)}
                      onClick={() => openCollection(receivable)}
                    >
                      <Receipt className="mr-2 h-4 w-4" />
                      Encaisser
                    </Button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      <Modal isOpen={createOpen} onClose={() => setCreateOpen(false)}>
        <form onSubmit={submitCreate}>
          <ModalHeader>Nouvelle créance</ModalHeader>
          <ModalBody className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-2">
                <Label htmlFor="recv-type">Type</Label>
                <select
                  id="recv-type"
                  className="h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
                  value={createForm.receivable_type}
                  onChange={(event) =>
                    setCreateForm((form) => ({ ...form, receivable_type: event.target.value }))
                  }
                >
                  {Object.entries(TYPE_LABELS).map(([value, label]) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </select>
              </div>
              <div className="space-y-2">
                <Label htmlFor="recv-amount">Montant (FCFA)</Label>
                <Input
                  id="recv-amount"
                  type="number"
                  min="1"
                  step="0.01"
                  required
                  value={createForm.original_amount}
                  onChange={(event) =>
                    setCreateForm((form) => ({ ...form, original_amount: event.target.value }))
                  }
                />
              </div>
            </div>
            <div className="space-y-2">
              <Label htmlFor="recv-debtor">Débiteur</Label>
              <Input
                id="recv-debtor"
                required
                placeholder="Nom du client, de l'assureur..."
                value={createForm.debtor_name}
                onChange={(event) =>
                  setCreateForm((form) => ({ ...form, debtor_name: event.target.value }))
                }
              />
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-2">
                <Label htmlFor="recv-reference">Référence (facultatif)</Label>
                <Input
                  id="recv-reference"
                  value={createForm.reference}
                  onChange={(event) =>
                    setCreateForm((form) => ({ ...form, reference: event.target.value }))
                  }
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="recv-phone">Téléphone (facultatif)</Label>
                <Input
                  id="recv-phone"
                  value={createForm.debtor_phone}
                  onChange={(event) =>
                    setCreateForm((form) => ({ ...form, debtor_phone: event.target.value }))
                  }
                />
              </div>
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-2">
                <Label htmlFor="recv-issue">Date d'émission</Label>
                <Input
                  id="recv-issue"
                  type="date"
                  required
                  value={createForm.issue_date}
                  onChange={(event) =>
                    setCreateForm((form) => ({ ...form, issue_date: event.target.value }))
                  }
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="recv-due">Échéance (facultatif)</Label>
                <Input
                  id="recv-due"
                  type="date"
                  value={createForm.due_date}
                  onChange={(event) =>
                    setCreateForm((form) => ({ ...form, due_date: event.target.value }))
                  }
                />
              </div>
            </div>
          </ModalBody>
          <ModalFooter>
            <Button type="button" variant="outline" onClick={() => setCreateOpen(false)}>
              Annuler
            </Button>
            <Button type="submit" disabled={isSaving}>
              {isSaving ? 'Enregistrement...' : 'Créer'}
            </Button>
          </ModalFooter>
        </form>
      </Modal>

      <Modal isOpen={Boolean(collectTarget)} onClose={() => setCollectTarget(null)}>
        <form onSubmit={submitCollection}>
          <ModalHeader>
            Encaisser {collectTarget ? collectTarget.debtor_name : ''}
          </ModalHeader>
          <ModalBody className="space-y-4">
            {collectTarget ? (
              <p className="text-sm text-muted-foreground">
                Reste à encaisser :{' '}
                <span className="font-medium text-foreground">
                  {formatCurrency(collectTarget.outstanding_amount)}
                </span>
              </p>
            ) : null}
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-2">
                <Label htmlFor="collect-wallet">Portefeuille qui reçoit</Label>
                <select
                  id="collect-wallet"
                  required
                  className="h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
                  value={collectionForm.wallet_id}
                  onChange={(event) =>
                    setCollectionForm((form) => ({ ...form, wallet_id: event.target.value }))
                  }
                >
                  <option value="">Choisir</option>
                  {wallets.map((wallet) => (
                    <option key={wallet.id} value={wallet.id}>
                      {wallet.name}
                    </option>
                  ))}
                </select>
              </div>
              <div className="space-y-2">
                <Label htmlFor="collect-method">Moyen</Label>
                <select
                  id="collect-method"
                  className="h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
                  value={collectionForm.method}
                  onChange={(event) =>
                    setCollectionForm((form) => ({ ...form, method: event.target.value }))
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
                <Label htmlFor="collect-amount">Montant reçu</Label>
                <Input
                  id="collect-amount"
                  type="number"
                  min="0.01"
                  step="0.01"
                  required
                  value={collectionForm.amount}
                  onChange={(event) =>
                    setCollectionForm((form) => ({ ...form, amount: event.target.value }))
                  }
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="collect-writeoff">Retenue / écart</Label>
                <Input
                  id="collect-writeoff"
                  type="number"
                  min="0"
                  step="0.01"
                  value={collectionForm.write_off_amount}
                  onChange={(event) =>
                    setCollectionForm((form) => ({
                      ...form,
                      write_off_amount: event.target.value,
                    }))
                  }
                />
              </div>
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-2">
                <Label htmlFor="collect-date">Date</Label>
                <Input
                  id="collect-date"
                  type="date"
                  required
                  value={collectionForm.collection_date}
                  onChange={(event) =>
                    setCollectionForm((form) => ({
                      ...form,
                      collection_date: event.target.value,
                    }))
                  }
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="collect-reference">Référence</Label>
                <Input
                  id="collect-reference"
                  value={collectionForm.reference}
                  onChange={(event) =>
                    setCollectionForm((form) => ({ ...form, reference: event.target.value }))
                  }
                />
              </div>
            </div>
          </ModalBody>
          <ModalFooter>
            <Button type="button" variant="outline" onClick={() => setCollectTarget(null)}>
              Annuler
            </Button>
            <Button type="submit" disabled={isSaving}>
              {isSaving ? 'Enregistrement...' : 'Encaisser'}
            </Button>
          </ModalFooter>
        </form>
      </Modal>
    </div>
  )
}
