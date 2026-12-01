import React, { useCallback, useEffect, useState } from 'react'
import {
  Banknote,
  CreditCard,
  RefreshCw,
  Search,
  Smartphone,
  Wallet,
} from 'lucide-react'

import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card.jsx'
import { Button } from '@/components/ui/button.jsx'
import { Input } from '@/components/ui/input.jsx'
import { Label } from '@/components/ui/label.jsx'
import { Badge } from '@/components/ui/badge.jsx'
import { Skeleton } from '@/components/ui/Skeleton'
import { formatCurrency, formatDate } from '@/lib/utils'
import financeApi from '../api'

const METHOD_LABELS = {
  CASH: 'Espèces',
  BANK: 'Banque',
  CARD: 'Carte',
  MOBILE_MONEY: 'Mobile Money',
  OTHER: 'Autre',
  CREDIT: 'Crédit',
}

const METHOD_ICONS = {
  CASH: Banknote,
  BANK: Banknote,
  CARD: CreditCard,
  MOBILE_MONEY: Smartphone,
  OTHER: Wallet,
  CREDIT: Wallet,
}

const SOURCE_LABELS = {
  LIVE: 'Encaissement',
  BACKFILL: 'Reprise',
}

const today = () => new Date().toISOString().slice(0, 10)

function methodVariant(method) {
  if (method === 'CREDIT') return 'destructive'
  if (method === 'MOBILE_MONEY') return 'default'
  return 'secondary'
}

export default function FinanceSalesPage() {
  const [sales, setSales] = useState([])
  const [summary, setSummary] = useState({
    total_sales: 0,
    total_received: 0,
    total_credit: 0,
    total_insurance: 0,
    count: 0,
  })
  const [filters, setFilters] = useState({
    from: '',
    to: '',
    payment_method: '',
    search: '',
  })
  const [searchInput, setSearchInput] = useState('')
  const [isLoading, setIsLoading] = useState(true)
  const [isSyncing, setIsSyncing] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  const load = useCallback(async () => {
    setIsLoading(true)
    setError('')
    try {
      const params = { limit: 100 }
      if (filters.from) params.from = filters.from
      if (filters.to) params.to = filters.to
      if (filters.payment_method) params.payment_method = filters.payment_method
      if (filters.search) params.search = filters.search
      const response = await financeApi.listSales(params)
      setSales(response.data.sales || [])
      setSummary(
        response.data.summary || {
          total_sales: 0,
          total_received: 0,
          total_credit: 0,
          total_insurance: 0,
          count: 0,
        }
      )
    } catch (err) {
      setError(
        err?.response?.data?.detail?.message ||
          err?.response?.data?.detail ||
          'Impossible de charger les ventes.'
      )
    } finally {
      setIsLoading(false)
    }
  }, [filters])

  useEffect(() => {
    load()
  }, [load])

  const syncSales = async () => {
    setIsSyncing(true)
    setError('')
    setNotice('')
    try {
      const response = await financeApi.syncSales()
      const data = response.data || {}
      setNotice(
        `${data.created || 0} vente(s) ajoutée(s), ${data.already_present || 0} déjà présente(s).`
      )
      await load()
    } catch (err) {
      setError(
        err?.response?.data?.detail?.message ||
          err?.response?.data?.detail ||
          'La reprise des ventes a échoué.'
      )
    } finally {
      setIsSyncing(false)
    }
  }

  return (
    <div className="mx-auto w-full max-w-7xl space-y-6 p-4 lg:p-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-sm font-medium text-muted-foreground">Gestion financière</p>
          <h1 className="text-2xl font-semibold tracking-tight">Ventes & trésorerie</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Chaque vente validée en caisse alimente automatiquement l'argent disponible
            et les créances clients ou assureurs.
          </p>
        </div>
        <div className="flex gap-2">
          <Button variant="outline" onClick={load} disabled={isLoading}>
            <RefreshCw className="mr-2 h-4 w-4" />
            Actualiser
          </Button>
          <Button onClick={syncSales} disabled={isSyncing}>
            <RefreshCw className={`mr-2 h-4 w-4 ${isSyncing ? 'animate-spin' : ''}`} />
            {isSyncing ? 'Reprise...' : 'Récupérer les ventes'}
          </Button>
        </div>
      </div>

      {error ? (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700 dark:border-red-900/40 dark:bg-red-950/40 dark:text-red-300">
          {error}
        </div>
      ) : null}
      {notice ? (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700 dark:border-emerald-900/40 dark:bg-emerald-950/40 dark:text-emerald-300">
          {notice}
        </div>
      ) : null}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Card>
          <CardContent className="p-5">
            <p className="text-sm text-muted-foreground">Total des ventes</p>
            <p className="mt-1 text-2xl font-semibold">
              {formatCurrency(summary.total_sales)}
            </p>
            <p className="mt-1 text-xs text-muted-foreground">
              {summary.count} vente(s) suivie(s)
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-5">
            <p className="text-sm text-muted-foreground">Déjà encaissé</p>
            <p className="mt-1 text-2xl font-semibold text-emerald-600">
              {formatCurrency(summary.total_received)}
            </p>
            <p className="mt-1 text-xs text-muted-foreground">
              Espèces, banque et Mobile Money
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-5">
            <p className="text-sm text-muted-foreground">Crédits clients</p>
            <p className="mt-1 text-2xl font-semibold text-amber-600">
              {formatCurrency(summary.total_credit)}
            </p>
            <p className="mt-1 text-xs text-muted-foreground">
              À recouvrer auprès des clients
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-5">
            <p className="text-sm text-muted-foreground">Part assureurs</p>
            <p className="mt-1 text-2xl font-semibold text-sky-600">
              {formatCurrency(summary.total_insurance)}
            </p>
            <p className="mt-1 text-xs text-muted-foreground">
              À encaisser auprès des assurances
            </p>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader className="gap-3">
          <CardTitle>Historique des ventes</CardTitle>
          <form
            className="flex flex-wrap items-end gap-3"
            onSubmit={(event) => {
              event.preventDefault()
              setFilters((current) => ({ ...current, search: searchInput }))
            }}
          >
            <div className="space-y-2">
              <Label htmlFor="sales-from">Du</Label>
              <Input
                id="sales-from"
                type="date"
                value={filters.from}
                onChange={(event) =>
                  setFilters((current) => ({ ...current, from: event.target.value }))
                }
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="sales-to">Au</Label>
              <Input
                id="sales-to"
                type="date"
                value={filters.to}
                onChange={(event) =>
                  setFilters((current) => ({ ...current, to: event.target.value }))
                }
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="sales-method">Moyen</Label>
              <select
                id="sales-method"
                className="h-10 rounded-md border border-input bg-background px-3 text-sm"
                value={filters.payment_method}
                onChange={(event) =>
                  setFilters((current) => ({
                    ...current,
                    payment_method: event.target.value,
                  }))
                }
              >
                <option value="">Tous</option>
                {Object.entries(METHOD_LABELS).map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            </div>
            <div className="space-y-2">
              <Label htmlFor="sales-search">Recherche</Label>
              <div className="relative">
                <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
                <Input
                  id="sales-search"
                  className="w-56 pl-9"
                  placeholder="N° vente, client..."
                  value={searchInput}
                  onChange={(event) => setSearchInput(event.target.value)}
                />
              </div>
            </div>
            <Button type="submit" variant="outline">
              Filtrer
            </Button>
            <Button
              type="button"
              variant="ghost"
              onClick={() => {
                setSearchInput('')
                setFilters({ from: '', to: '', payment_method: '', search: '' })
              }}
            >
              Réinitialiser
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
          ) : sales.length === 0 ? (
            <div className="py-10 text-center text-sm text-muted-foreground">
              <p>Aucune vente suivie pour ces filtres.</p>
              <p className="mt-2">
                Les nouvelles ventes s'ajoutent automatiquement. Pour les ventes
                déjà payées, utilisez « Récupérer les ventes ».
              </p>
            </div>
          ) : (
            <div className="divide-y">
              {sales.map((sale) => {
                const Icon = METHOD_ICONS[sale.payment_method] || Wallet
                return (
                  <div
                    key={sale.id}
                    className="flex flex-wrap items-center justify-between gap-3 py-3"
                  >
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <p className="font-medium">{sale.sale_number}</p>
                        <Badge variant={methodVariant(sale.payment_method)}>
                          <Icon className="mr-1 h-3 w-3" />
                          {METHOD_LABELS[sale.payment_method] || sale.payment_method}
                        </Badge>
                        <Badge variant="outline">
                          {SOURCE_LABELS[sale.source] || sale.source}
                        </Badge>
                      </div>
                      <p className="mt-1 text-xs text-muted-foreground">
                        {sale.customer_name || 'Client comptoir'}
                        {sale.insurer_name ? ` · ${sale.insurer_name}` : ''}
                        {' · '}
                        {formatDate(sale.sale_date)}
                        {sale.wallet_name ? ` · ${sale.wallet_name}` : ''}
                      </p>
                    </div>
                    <div className="flex flex-wrap items-center gap-6 text-right">
                      <div>
                        <p className="text-xs text-muted-foreground">Encaissé</p>
                        <p className="font-semibold text-emerald-600">
                          {formatCurrency(sale.paid_amount)}
                        </p>
                      </div>
                      <div>
                        <p className="text-xs text-muted-foreground">Crédit client</p>
                        <p className="font-medium text-amber-600">
                          {formatCurrency(sale.client_credit_amount)}
                        </p>
                      </div>
                      <div>
                        <p className="text-xs text-muted-foreground">Assurance</p>
                        <p className="font-medium text-sky-600">
                          {formatCurrency(sale.insurance_amount)}
                        </p>
                      </div>
                      <div>
                        <p className="text-xs text-muted-foreground">Total</p>
                        <p className="font-semibold">{formatCurrency(sale.total_amount)}</p>
                      </div>
                    </div>
                  </div>
                )
              })}
            </div>
          )}
        </CardContent>
      </Card>

      <p className="text-xs text-muted-foreground">
        Dernière mise à jour : {formatDate(today())}. Les montants sont exprimés en FCFA.
      </p>
    </div>
  )
}
