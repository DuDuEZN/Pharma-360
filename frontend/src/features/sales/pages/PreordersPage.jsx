import React, { useCallback, useEffect, useMemo, useState } from 'react'
import api from '@/lib/api'
import { useToast } from '@/components/common/Toast'
import { Button } from '@/components/ui/button.jsx'
import { Input } from '@/components/ui/input.jsx'
import { Card, CardHeader, CardTitle, CardContent } from '@/components/ui/card.jsx'
import { Badge } from '@/components/ui/badge.jsx'
import { Package, Printer, Search, Phone, Bell, CheckCircle2 } from 'lucide-react'

const BASE = '/preorders'

const STATUS_META = {
  EN_ATTENTE: { label: 'En attente', variant: 'warning' },
  DISPONIBLE: { label: 'Produit reçu (à rappeler)', variant: 'success' },
  APPELE: { label: 'Client appelé', variant: 'info' },
  LIVRE: { label: 'Retiré', variant: 'secondary' },
  ANNULE: { label: 'Annulé', variant: 'danger' },
}

const FILTERS = [
  { value: '', label: 'Tous' },
  { value: 'EN_ATTENTE', label: 'En attente' },
  { value: 'DISPONIBLE', label: 'Produit reçu' },
  { value: 'APPELE', label: 'Client appelé' },
  { value: 'LIVRE', label: 'Retiré' },
  { value: 'ANNULE', label: 'Annulé' },
]

function StatusBadge({ status }) {
  const meta = STATUS_META[status] || { label: status, variant: 'secondary' }
  return <Badge variant={meta.variant}>{meta.label}</Badge>
}

export default function PreordersPage() {
  const { addToast } = useToast()
  const [items, setItems] = useState([])
  const [notifications, setNotifications] = useState([])
  const [search, setSearch] = useState('')
  const [status, setStatus] = useState('')
  const [loading, setLoading] = useState(false)
  const [pickupCode, setPickupCode] = useState('')
  const [found, setFound] = useState(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const [listRes, notifRes] = await Promise.all([
        api.get(`${BASE}/`, {
          params: { search: search || undefined, status: status || undefined, page_size: 100 },
        }),
        api.get(`${BASE}/notifications`, { params: { unread_only: true, limit: 20 } }),
      ])
      setItems(listRes.data?.items || [])
      setNotifications(notifRes.data || [])
    } catch (e) {
      addToast({ type: 'error', title: 'Erreur', message: 'Chargement impossible' })
    } finally {
      setLoading(false)
    }
  }, [search, status, addToast])

  useEffect(() => { load() }, [load])

  const counts = useMemo(() => {
    return items.reduce((acc, item) => {
      acc[item.status] = (acc[item.status] || 0) + 1
      return acc
    }, {})
  }, [items])

  const lookup = async () => {
    if (!pickupCode.trim()) return
    try {
      const r = await api.get(`${BASE}/lookup/${encodeURIComponent(pickupCode.trim())}`)
      setFound(r.data)
    } catch (e) {
      addToast({ type: 'error', title: 'Erreur', message: 'Code de retrait inconnu' })
      setFound(null)
    }
  }

  const runAction = async (action, id, successMessage) => {
    try {
      await api.post(`${BASE}/${id}/${action}`)
      addToast({ type: 'success', title: 'OK', message: successMessage })
      if (found?.id === id) setFound(null)
      load()
    } catch (e) {
      addToast({
        type: 'error',
        title: 'Action impossible',
        message: e.response?.data?.detail || 'Échec de l’opération',
      })
    }
  }

  const deliver = (id) => runAction('deliver', id, 'Précommande remise au client')
  const markCalled = (id) => runAction('called', id, 'Client marqué comme appelé')
  const reserve = (id) => runAction('mark-available', id, 'Produit réservé pour le client')

  const cancel = async (id) => {
    try {
      await api.post(`${BASE}/${id}/cancel`, { reason: 'Annulation manuelle' })
      addToast({ type: 'success', title: 'OK', message: 'Précommande annulée' })
      load()
    } catch (e) {
      addToast({ type: 'error', title: 'Erreur', message: e.response?.data?.detail || 'Échec' })
    }
  }

  const printReceipt = (id) => {
    window.open(`/api/v1${BASE}/${id}/receipt`, '_blank')
  }

  const markNotificationRead = async (id) => {
    try {
      await api.post(`${BASE}/notifications/${id}/read`)
      setNotifications((prev) => prev.filter((n) => n.id !== id))
    } catch (e) {
      addToast({ type: 'error', title: 'Erreur', message: 'Notification non acquittée' })
    }
  }

  const renderActions = (preorder, compact = false) => (
    <div className="flex flex-wrap gap-2">
      {preorder.status === 'EN_ATTENTE' && (
        <Button size="sm" variant="outline" onClick={() => reserve(preorder.id)}>
          Réserver
        </Button>
      )}
      {preorder.status === 'DISPONIBLE' && (
        <Button size="sm" variant="outline" onClick={() => markCalled(preorder.id)}>
          <Phone className="h-3.5 w-3.5" /> Client appelé
        </Button>
      )}
      {(preorder.status === 'DISPONIBLE' || preorder.status === 'APPELE') && (
        <Button size="sm" onClick={() => deliver(preorder.id)}>
          <CheckCircle2 className="h-3.5 w-3.5" /> Remettre
        </Button>
      )}
      {preorder.status !== 'ANNULE' && preorder.status !== 'LIVRE' && (
        <Button size="sm" variant="ghost" onClick={() => cancel(preorder.id)}>
          Annuler
        </Button>
      )}
      {!compact && (
        <Button size="sm" variant="secondary" onClick={() => printReceipt(preorder.id)}>
          <Printer className="h-3.5 w-3.5" /> Second reçu
        </Button>
      )}
    </div>
  )

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Package className="h-5 w-5 text-primary-600" /> Précommandes
          </CardTitle>
          <p className="text-sm text-secondary-500 dark:text-secondary-400">
            Suivi des produits indisponibles : réception, appel du client, retrait.
          </p>
        </CardHeader>
        <CardContent className="space-y-4">
          {notifications.length > 0 && (
            <div className="rounded-2xl border border-primary-500/20 bg-primary-500/[0.06] p-3">
              <div className="mb-2 flex items-center gap-2 text-sm font-semibold text-primary-700 dark:text-primary-300">
                <Bell className="h-4 w-4" /> À rappeler ({notifications.length})
              </div>
              <div className="space-y-2">
                {notifications.map((notification) => (
                  <div
                    key={notification.id}
                    className="flex flex-col gap-2 rounded-xl bg-white/70 p-2 text-sm dark:bg-white/[0.06] sm:flex-row sm:items-center sm:justify-between"
                  >
                    <span>{notification.message}</span>
                    <Button size="sm" variant="ghost" onClick={() => markNotificationRead(notification.id)}>
                      Traité
                    </Button>
                  </div>
                ))}
              </div>
            </div>
          )}

          <div className="flex flex-col gap-2 sm:flex-row">
            <Input
              placeholder="Code de retrait"
              value={pickupCode}
              onChange={(e) => setPickupCode(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && lookup()}
            />
            <Button onClick={lookup}>
              <Search className="h-4 w-4" /> Rechercher
            </Button>
          </div>

          {found && (
            <div className="rounded-2xl border border-black/[0.08] p-4 dark:border-white/10">
              <div className="flex items-center justify-between gap-3">
                <div>
                  <div className="font-semibold">{found.product_name} × {found.quantity}</div>
                  <div className="text-sm text-secondary-500">
                    {found.customer_name} · {found.customer_phone}
                  </div>
                  <div className="mt-1 text-xs text-secondary-400">
                    Vente : {found.sale_number || '-'} · Code : {found.pickup_code}
                  </div>
                </div>
                <StatusBadge status={found.status} />
              </div>
              <div className="mt-3">{renderActions(found)}</div>
            </div>
          )}

          <div className="flex flex-col gap-2 sm:flex-row">
            <Input
              placeholder="Rechercher (nom, téléphone, code, référence)"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
            <select
              className="h-10 rounded-xl border border-black/10 bg-white/70 px-3 text-sm dark:border-white/15 dark:bg-white/5 dark:text-white"
              value={status}
              onChange={(e) => setStatus(e.target.value)}
            >
              {FILTERS.map((filter) => (
                <option key={filter.value} value={filter.value}>
                  {filter.label}
                </option>
              ))}
            </select>
          </div>

          <div className="flex flex-wrap gap-2 text-xs text-secondary-500 dark:text-secondary-400">
            <span>En attente : {counts.EN_ATTENTE || 0}</span>
            <span>· Produit reçu : {counts.DISPONIBLE || 0}</span>
            <span>· Appelé : {counts.APPELE || 0}</span>
            <span>· Retiré : {counts.LIVRE || 0}</span>
          </div>

          {loading ? (
            <p className="text-sm text-secondary-500">Chargement…</p>
          ) : (
            <div className="space-y-2">
              {items.map((preorder) => (
                <div
                  key={preorder.id}
                  className="rounded-2xl border border-black/[0.08] p-3 text-sm dark:border-white/10"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-mono text-xs text-secondary-500">{preorder.pickup_code}</span>
                    <StatusBadge status={preorder.status} />
                  </div>
                  <div className="mt-1 font-medium">{preorder.product_name} × {preorder.quantity}</div>
                  <div className="text-xs text-secondary-500">
                    {preorder.customer_name} · {preorder.customer_phone}
                  </div>
                  <div className="text-xs text-secondary-400">
                    Vente : {preorder.sale_number || '-'} · Reçu le{' '}
                    {preorder.created_at ? new Date(preorder.created_at).toLocaleDateString('fr-FR') : '-'}
                  </div>
                  <div className="mt-2">{renderActions(preorder)}</div>
                </div>
              ))}
              {items.length === 0 && (
                <p className="text-sm text-secondary-500">Aucune précommande.</p>
              )}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  )
}
