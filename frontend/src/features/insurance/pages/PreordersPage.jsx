import React, { useCallback, useEffect, useState } from 'react'
import {
  Package, Search, Bell, Printer, PhoneCall, CheckCircle2,
  ChevronLeft, ChevronRight, ClipboardList, Ban,
} from 'lucide-react'
import { useToast } from '@/components/common/Toast'
import { Button } from '@/components/ui/button.jsx'
import { Input } from '@/components/ui/input.jsx'
import { Label } from '@/components/ui/label.jsx'
import { Card, CardHeader, CardTitle, CardContent, CardDescription } from '@/components/ui/card.jsx'
import { Badge } from '@/components/ui/badge.jsx'
import {
  Table, TableBody, TableCell, TableHead, TableHeader, TableRow,
} from '@/components/ui/table.jsx'
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter,
} from '@/components/ui/dialog.jsx'
import {
  Select, SelectTrigger, SelectValue, SelectContent, SelectItem,
} from '@/components/ui/select.jsx'
import preordersApi from '../preordersApi'
import { SaleDetailsModal } from '@/features/sales'
import { formatCurrency, formatDate } from '@/lib/utils'

const PAGE_SIZE = 50

const STATUS = {
  EN_ATTENTE: { label: 'En attente', variant: 'warning' },
  DISPONIBLE: { label: 'Produit reçu — à rappeler', variant: 'default' },
  APPELE: { label: 'Client appelé', variant: 'info' },
  LIVRE: { label: 'Livré', variant: 'success' },
  ANNULE: { label: 'Annulé', variant: 'destructive' },
}

const statusBadge = (status) => (
  <Badge variant={STATUS[status]?.variant || 'secondary'}>
    {STATUS[status]?.label || status}
  </Badge>
)

export default function PreordersPage() {
  const { addToast } = useToast()

  const [tab, setTab] = useState('list')
  const [items, setItems] = useState([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [search, setSearch] = useState('')
  const [status, setStatus] = useState('')
  const [loading, setLoading] = useState(false)

  const [pickupCode, setPickupCode] = useState('')
  const [found, setFound] = useState(null)
  const [detail, setDetail] = useState(null)
  const [saleDetailId, setSaleDetailId] = useState(null)
  const [cancelTarget, setCancelTarget] = useState(null)
  const [cancelReason, setCancelReason] = useState('')
  const [busy, setBusy] = useState(false)

  const [preparation, setPreparation] = useState([])
  const [notifications, setNotifications] = useState([])

  const showError = (error, fallback) => {
    addToast({
      type: 'error', title: 'Erreur',
      message: error?.response?.data?.detail || error?.message || fallback,
    })
  }

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const response = await preordersApi.list({
        search: search || undefined,
        status: status || undefined,
        page,
        page_size: PAGE_SIZE,
      })
      const data = response.data || {}
      setItems(data.items || [])
      setTotal(Number(data.total || 0))
    } catch (error) {
      showError(error, 'Chargement des précommandes impossible')
    } finally {
      setLoading(false)
    }
  }, [search, status, page, addToast])

  useEffect(() => { load() }, [load])

  const loadPreparation = useCallback(async () => {
    try {
      const response = await preordersApi.preparation()
      setPreparation(response.data?.items || [])
    } catch (error) {
      showError(error, 'Chargement de la préparation impossible')
    }
  }, [addToast])

  const loadNotifications = useCallback(async () => {
    try {
      const response = await preordersApi.notifications({ limit: 100 })
      setNotifications(response.data || [])
    } catch (error) {
      showError(error, 'Chargement des notifications impossible')
    }
  }, [addToast])

  useEffect(() => {
    if (tab === 'preparation') loadPreparation()
    if (tab === 'notifications') loadNotifications()
  }, [tab, loadPreparation, loadNotifications])

  const runAction = async (action, message, id, closeDetail = false) => {
    setBusy(true)
    try {
      const response = await action()
      addToast({ type: 'success', title: 'Précommande', message })
      if (closeDetail) {
        setDetail(null)
        setFound(null)
      } else if (response?.data) {
        setDetail(response.data)
        setFound(response.data)
      }
      load()
      if (tab === 'preparation') loadPreparation()
    } catch (error) {
      showError(error, 'Action impossible')
    } finally {
      setBusy(false)
    }
  }

  const lookup = async () => {
    const code = pickupCode.trim()
    if (!code) return
    setBusy(true)
    try {
      const response = await preordersApi.lookup(code)
      setFound(response.data)
    } catch (error) {
      showError(error, 'Code de retrait inconnu')
      setFound(null)
    } finally {
      setBusy(false)
    }
  }

  const openReceipt = async (id) => {
    try {
      await preordersApi.openReceipt(id)
    } catch (error) {
      showError(error, 'Impression du reçu impossible')
    }
  }

  const markRead = async (id) => {
    try {
      await preordersApi.markNotificationRead(id)
      setNotifications((prev) => prev.map((n) => (
        n.id === id ? { ...n, is_read: true } : n
      )))
    } catch (error) {
      showError(error, 'Mise à jour impossible')
    }
  }

  const confirmCancel = async () => {
    const target = cancelTarget
    setCancelTarget(null)
    await runAction(
      () => preordersApi.cancel(target.id, cancelReason.trim() || 'Annulation manuelle'),
      'Précommande annulée',
      target.id,
      true,
    )
    setCancelReason('')
  }

  const actionButtons = (preorder, compact = false) => (
    <div className={compact ? 'flex flex-wrap gap-1' : 'mt-2 flex flex-wrap gap-1'}>
      {preorder.status === 'EN_ATTENTE' && (
        <Button
          size={'sm'} variant="outline"
          disabled={busy}
          onClick={(event) => {
            event.stopPropagation()
            runAction(
              () => preordersApi.markAvailable(preorder.id),
              'Produit réservé — appelez le client',
              preorder.id,
            )
          }}
        ><ClipboardList className="mr-1 h-4 w-4" />Réserver</Button>
      )}
      {preorder.status === 'DISPONIBLE' && (
        <Button
          size={'sm'}
          disabled={busy}
          onClick={(event) => {
            event.stopPropagation()
            runAction(
              () => preordersApi.markCalled(preorder.id),
              'Client marqué comme appelé',
              preorder.id,
            )
          }}
        ><PhoneCall className="mr-1 h-4 w-4" />Client appelé</Button>
      )}
      {['DISPONIBLE', 'APPELE'].includes(preorder.status) && (
        <Button
          size="sm" variant="default"
          disabled={busy}
          onClick={(event) => {
            event.stopPropagation()
            runAction(
              () => preordersApi.deliver(preorder.id),
              'Précommande remise au client',
              preorder.id,
              true,
            )
          }}
        ><CheckCircle2 className="mr-1 h-4 w-4" />Remettre</Button>
      )}
      {['EN_ATTENTE', 'DISPONIBLE', 'APPELE'].includes(preorder.status) && (
        <Button
          size={'sm'} variant="ghost"
          className="text-danger-500"
          onClick={(event) => {
            event.stopPropagation()
            setCancelTarget(preorder)
            setCancelReason('')
          }}
        ><Ban className="mr-1 h-4 w-4" />Annuler</Button>
      )}
      <Button
        size={'sm'} variant="outline"
        onClick={(event) => { event.stopPropagation(); openReceipt(preorder.id) }}
      ><Printer className="mr-1 h-4 w-4" />Réimprimer le reçu</Button>
    </div>
  )

  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE))

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <div>
            <CardTitle className="flex items-center gap-2">
              <Package className="h-5 w-5 text-primary-600" /> Précommandes
            </CardTitle>
            <CardDescription>
              En attente → produit reçu (à rappeler) → client appelé → livré.
            </CardDescription>
          </div>
        </CardHeader>
        <CardContent>
          <div className="mb-4 flex flex-wrap gap-1 border-b pb-2">
            {[
              { id: 'list', label: 'Suivi', icon: Package },
              { id: 'preparation', label: 'À préparer', icon: ClipboardList },
              { id: 'notifications', label: 'Notifications', icon: Bell },
            ].map((item) => (
              <Button
                key={item.id}
                variant={tab === item.id ? 'default' : 'ghost'}
                size="sm"
                onClick={() => setTab(item.id)}
              >
                <item.icon className="mr-1 h-4 w-4" />{item.label}
              </Button>
            ))}
          </div>

          {tab === 'list' && (
            <>
              <div className="mb-3 flex flex-wrap items-end gap-2 rounded-lg border p-3">
                <div className="min-w-[180px] flex-1">
                  <Label>Code de retrait</Label>
                  <Input
                    value={pickupCode}
                    onChange={(e) => setPickupCode(e.target.value)}
                    onKeyDown={(e) => e.key === 'Enter' && lookup()}
                    placeholder="Ex. : PR-2405-0007"
                  />
                </div>
                <Button disabled={busy} onClick={lookup}><Search className="mr-1 h-4 w-4" />Retrouver</Button>
              </div>

              {found && (
                <div className="mb-4 rounded-lg border border-primary-200 bg-primary-50/60 p-3 text-sm">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-semibold">
                      {found.product_name} × {found.quantity}
                    </span>
                    {statusBadge(found.status)}
                  </div>
                  <p className="mt-1">
                    {found.customer_name} · {found.customer_phone} · {found.reference}
                  </p>
                  {actionButtons(found, true)}
                </div>
              )}

              <div className="mb-3 flex flex-wrap items-end gap-2">
                <div className="min-w-[200px] flex-1">
                  <Label>Recherche</Label>
                  <Input
                    value={search}
                    onChange={(e) => { setSearch(e.target.value); setPage(1) }}
                    placeholder="Nom, téléphone, code, référence…"
                  />
                </div>
                <div className="min-w-[160px]">
                  <Label>Statut</Label>
                  <Select value={status} onValueChange={(v) => { setStatus(v); setPage(1) }}>
                    <SelectTrigger><SelectValue placeholder="Tous" /></SelectTrigger>
                    <SelectContent>
                      <SelectItem value="">Tous</SelectItem>
                      {Object.entries(STATUS).map(([key, value]) => (
                        <SelectItem key={key} value={key}>{value.label}</SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
              </div>

              {loading && <p className="text-sm text-gray-500">Chargement…</p>}

              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Référence</TableHead>
                    <TableHead>Client</TableHead>
                    <TableHead>Produit</TableHead>
                    <TableHead>Vente</TableHead>
                    <TableHead>Statut</TableHead>
                    <TableHead>Date</TableHead>
                    <TableHead />
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {items.map((preorder) => (
                    <TableRow
                      key={preorder.id}
                      className={preorder.sale_id ? 'cursor-pointer' : undefined}
                      onClick={preorder.sale_id ? () => setSaleDetailId(preorder.sale_id) : undefined}
                      title={preorder.sale_id ? 'Cliquez pour voir la vente liée' : undefined}
                    >
                      <TableCell className="font-mono text-xs">
                        {preorder.pickup_code}
                        <br /><span className="text-gray-500">{preorder.reference}</span>
                      </TableCell>
                      <TableCell>
                        {preorder.customer_name}
                        <br /><span className="text-xs text-gray-500">{preorder.customer_phone}</span>
                      </TableCell>
                      <TableCell>
                        {preorder.product_name} × {preorder.quantity}
                        <br /><span className="text-xs text-gray-500">
                          {formatCurrency(preorder.unit_price)} l'unité
                        </span>
                      </TableCell>
                      <TableCell>
                        {preorder.sale_id ? (
                          <button
                            type="button"
                            className="font-medium text-primary-600 underline-offset-2 hover:underline dark:text-primary-300"
                            onClick={(event) => { event.stopPropagation(); setSaleDetailId(preorder.sale_id) }}
                          >
                            {preorder.sale_number || `#${preorder.sale_id}`}
                          </button>
                        ) : (preorder.sale_number || '-')}
                      </TableCell>
                      <TableCell>{statusBadge(preorder.status)}</TableCell>
                      <TableCell>
                        {preorder.created_at ? formatDate(preorder.created_at) : '-'}
                      </TableCell>
                      <TableCell className="text-right">
                        <Button
                          variant="ghost" size="sm"
                          onClick={(event) => { event.stopPropagation(); setDetail(preorder) }}
                        >
                          Détails
                        </Button>
                        {['DISPONIBLE', 'APPELE'].includes(preorder.status) && (
                          <Button
                            variant="ghost" size="sm" disabled={busy}
                            onClick={(event) => {
                              event.stopPropagation()
                              runAction(
                                () => preordersApi.deliver(preorder.id),
                                'Précommande remise au client',
                                preorder.id,
                                true,
                              )
                            }}
                          >Remettre</Button>
                        )}
                        <Button
                          variant="ghost" size="sm"
                          onClick={(event) => { event.stopPropagation(); openReceipt(preorder.id) }}
                        >
                          <Printer className="h-4 w-4" />
                        </Button>
                      </TableCell>
                    </TableRow>
                  ))}
                  {items.length === 0 && !loading && (
                    <TableRow><TableCell colSpan={7} className="text-center text-gray-500">
                      Aucune précommande pour ces filtres.
                    </TableCell></TableRow>
                  )}
                </TableBody>
              </Table>

              <div className="mt-3 flex items-center justify-between text-sm">
                <span>{total} précommande(s)</span>
                <div className="flex items-center gap-2">
                  <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>
                    <ChevronLeft className="h-4 w-4" />
                  </Button>
                  <span>Page {page} / {totalPages}</span>
                  <Button variant="outline" size="sm" disabled={page >= totalPages} onClick={() => setPage((p) => p + 1)}>
                    <ChevronRight className="h-4 w-4" />
                  </Button>
                </div>
              </div>
            </>
          )}

          {tab === 'preparation' && (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Produit</TableHead>
                  <TableHead>À commander</TableHead>
                  <TableHead>Commandes</TableHead>
                  <TableHead>Disponibles à rappeler</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {preparation.map((line) => (
                  <TableRow key={line.product_id}>
                    <TableCell>{line.product_name}</TableCell>
                    <TableCell className="font-semibold">{line.pending_quantity}</TableCell>
                    <TableCell>{line.pending_count}</TableCell>
                    <TableCell>{line.available_count}</TableCell>
                  </TableRow>
                ))}
                {preparation.length === 0 && (
                  <TableRow><TableCell colSpan={4} className="text-center text-gray-500">
                    Aucune précommande en attente de réception.
                  </TableCell></TableRow>
                )}
              </TableBody>
            </Table>
          )}

          {tab === 'notifications' && (
            <div className="space-y-2">
              {notifications.map((notification) => (
                <div
                  key={notification.id}
                  className={`flex items-start justify-between rounded-lg border p-3 text-sm ${
                    notification.is_read ? 'bg-gray-50 opacity-70' : 'bg-primary-50/50'
                  }`}
                >
                  <div>
                    <p className="font-semibold">{notification.title}</p>
                    <p>{notification.message}</p>
                    <p className="text-xs text-gray-500">
                      {notification.created_at ? formatDate(notification.created_at) : ''}
                    </p>
                  </div>
                  {!notification.is_read && (
                    <Button size="sm" variant="outline" onClick={() => markRead(notification.id)}>
                      Marquer lu
                    </Button>
                  )}
                </div>
              ))}
              {notifications.length === 0 && (
                <p className="text-sm text-gray-500">Aucune notification.</p>
              )}
            </div>
          )}
        </CardContent>
      </Card>

      {/* Détail complet avec cycle de vie */}
      {detail && (
        <Dialog open onOpenChange={(open) => !open && setDetail(null)}>
          <DialogContent>
            <DialogHeader><DialogTitle>Précommande {detail.reference}</DialogTitle></DialogHeader>
            <div className="space-y-2 py-2 text-sm">
              <p className="flex items-center justify-between">
                <span>Statut</span>{statusBadge(detail.status)}
              </p>
              <p><strong>Code de retrait :</strong> {detail.pickup_code}</p>
              <p><strong>Client :</strong> {detail.customer_name} · {detail.customer_phone}</p>
              <p><strong>Produit :</strong> {detail.product_name} × {detail.quantity}</p>
              <p><strong>Vente :</strong> {detail.sale_number || '-'}</p>
              <p><strong>Lot réservé :</strong> {detail.batch_number || '-'}</p>
              {detail.available_at && <p><strong>Disponible depuis :</strong> {formatDate(detail.available_at)}</p>}
              {detail.called_at && <p><strong>Appelé le :</strong> {formatDate(detail.called_at)}</p>}
              {detail.delivered_at && <p><strong>Livré le :</strong> {formatDate(detail.delivered_at)}</p>}
              {detail.cancelled_at && <p><strong>Annulé le :</strong> {formatDate(detail.cancelled_at)}</p>}
              {detail.notes && <p className="whitespace-pre-wrap"><strong>Notes :</strong> {detail.notes}</p>}
              {actionButtons(detail, true)}
            </div>
            <DialogFooter>
              <Button variant="outline" onClick={() => setDetail(null)}>Fermer</Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      )}

      {/* Annulation avec motif */}
      {cancelTarget && (
        <Dialog open onOpenChange={(open) => !open && setCancelTarget(null)}>
          <DialogContent>
            <DialogHeader><DialogTitle>Annuler la précommande</DialogTitle></DialogHeader>
            <div className="space-y-2 py-2">
              <Label>Motif (facultatif)</Label>
              <Input
                value={cancelReason} onChange={(e) => setCancelReason(e.target.value)}
                placeholder="Ex. : client a renoncé"
              />
            </div>
            <DialogFooter>
              <Button variant="outline" onClick={() => setCancelTarget(null)}>Retour</Button>
              <Button variant="destructive" disabled={busy} onClick={confirmCancel}>
                Confirmer l'annulation
              </Button>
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
