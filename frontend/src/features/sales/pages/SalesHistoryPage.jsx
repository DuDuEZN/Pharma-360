import React, { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowLeft, Eye, FileText, RefreshCw, Search } from 'lucide-react'

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card.jsx'
import { Button } from '@/components/ui/button.jsx'
import { Input } from '@/components/ui/input.jsx'
import { Label } from '@/components/ui/label.jsx'
import { Badge } from '@/components/ui/badge.jsx'
import {
  Select, SelectTrigger, SelectValue, SelectContent, SelectItem,
} from '@/components/ui/select.jsx'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table.jsx'
import { Skeleton } from '@/components/ui/Skeleton'
import { useToast } from '@/components/common/Toast'
import { formatCurrency, formatDate } from '@/lib/utils'
import salesApi from '../api'
import SaleDetailsModal from '../components/SaleDetailsModal'

const PAGE_SIZE = 20

const STATUS_LABELS = {
  paid: 'Payée',
  pending: 'En attente',
  cancelled: 'Annulée',
  refunded: 'Remboursée',
}

const STATUS_VARIANTS = {
  paid: 'success',
  pending: 'warning',
  cancelled: 'danger',
  refunded: 'secondary',
}

/**
 * Historique des ventes, en lecture seule.
 *
 * Affiche les ventes validées (par défaut) et permet d'ouvrir le détail
 * complet de chaque vente, sans aucune action de modification ou d'annulation.
 */
export default function SalesHistoryPage() {
  const { addToast } = useToast()

  const [sales, setSales] = useState([])
  const [loading, setLoading] = useState(true)
  const [page, setPage] = useState(1)
  const [total, setTotal] = useState(0)
  const [totalPages, setTotalPages] = useState(1)
  const [status, setStatus] = useState('paid')
  const [dateFrom, setDateFrom] = useState('')
  const [dateTo, setDateTo] = useState('')
  const [selectedSaleId, setSelectedSaleId] = useState(null)

  const loadSales = useCallback(async () => {
    setLoading(true)
    try {
      const response = await salesApi.list({
        status: status && status !== 'all' ? status : undefined,
        date_from: dateFrom || undefined,
        date_to: dateTo || undefined,
        page,
        page_size: PAGE_SIZE,
      })
      const data = response.data || {}
      setSales(data.sales || [])
      setTotal(data.total || 0)
      setTotalPages(data.total_pages || 1)
    } catch (error) {
      addToast({
        type: 'error',
        title: 'Erreur',
        message:
          error.response?.data?.detail ||
          "Impossible de charger l'historique des ventes",
      })
    } finally {
      setLoading(false)
    }
  }, [addToast, dateFrom, dateTo, page, status])

  useEffect(() => {
    loadSales()
  }, [loadSales])

  const resetFilters = () => {
    setStatus('paid')
    setDateFrom('')
    setDateTo('')
    setPage(1)
  }

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <CardTitle className="flex items-center gap-2">
                <FileText className="h-5 w-5 text-primary-600" />
                Historique des ventes
              </CardTitle>
              <CardDescription>
                Consultez les ventes validées et le détail de chaque ticket. Cet
                écran est en lecture seule.
              </CardDescription>
            </div>
            <Button variant="outline" asChild>
              <Link to="/sales">
                <ArrowLeft className="mr-2 h-4 w-4" />
                Retour à la vente
              </Link>
            </Button>
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid grid-cols-1 gap-3 md:grid-cols-4">
            <div className="space-y-1">
              <Label>Statut</Label>
              <Select
                value={status}
                onValueChange={(value) => {
                  setStatus(value)
                  setPage(1)
                }}
              >
                <SelectTrigger>
                  <SelectValue placeholder="Tous les statuts" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="paid">Payées</SelectItem>
                  <SelectItem value="pending">En attente</SelectItem>
                  <SelectItem value="cancelled">Annulées</SelectItem>
                  <SelectItem value="refunded">Remboursées</SelectItem>
                  <SelectItem value="all">Toutes</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-1">
              <Label>Du</Label>
              <Input
                type="date"
                value={dateFrom}
                onChange={(event) => {
                  setDateFrom(event.target.value)
                  setPage(1)
                }}
              />
            </div>
            <div className="space-y-1">
              <Label>Au</Label>
              <Input
                type="date"
                value={dateTo}
                onChange={(event) => {
                  setDateTo(event.target.value)
                  setPage(1)
                }}
              />
            </div>
            <div className="flex items-end gap-2">
              <Button
                variant="outline"
                onClick={loadSales}
                disabled={loading}
                title="Rafraîchir"
              >
                <RefreshCw className={`mr-2 h-4 w-4 ${loading ? 'animate-spin' : ''}`} />
                Rafraîchir
              </Button>
              <Button variant="ghost" onClick={resetFilters}>
                Réinitialiser
              </Button>
            </div>
          </div>

          <div className="flex items-center gap-2 text-sm text-gray-500">
            <Search className="h-4 w-4" />
            {total} vente{total > 1 ? 's' : ''} trouvée{total > 1 ? 's' : ''}
          </div>

          <div className="overflow-x-auto">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>N° vente</TableHead>
                  <TableHead>Date</TableHead>
                  <TableHead>Client</TableHead>
                  <TableHead>Caissier</TableHead>
                  <TableHead>Articles</TableHead>
                  <TableHead>Total</TableHead>
                  <TableHead>Statut</TableHead>
                  <TableHead className="text-right">Détail</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {loading &&
                  [1, 2, 3, 4, 5].map((row) => (
                    <TableRow key={`skeleton-${row}`}>
                      <TableCell colSpan={8}>
                        <Skeleton className="h-8 w-full" />
                      </TableCell>
                    </TableRow>
                  ))}

                {!loading && sales.length === 0 && (
                  <TableRow>
                    <TableCell colSpan={8} className="py-8 text-center text-gray-500">
                      Aucune vente ne correspond à ces critères.
                    </TableCell>
                  </TableRow>
                )}

                {!loading &&
                  sales.map((sale) => (
                    <TableRow key={sale.id}>
                      <TableCell className="font-mono text-sm">
                        {sale.sale_number || sale.id}
                      </TableCell>
                      <TableCell>{formatDate(sale.created_at)}</TableCell>
                      <TableCell>
                        {sale.insured_customer_name || sale.customer_name || 'Client anonyme'}
                      </TableCell>
                      <TableCell>{sale.user_name || '—'}</TableCell>
                      <TableCell>{sale.item_count}</TableCell>
                      <TableCell className="font-medium">
                        {formatCurrency(sale.total)}
                      </TableCell>
                      <TableCell>
                        <Badge variant={STATUS_VARIANTS[sale.status] || 'secondary'}>
                          {STATUS_LABELS[sale.status] || sale.status}
                        </Badge>
                      </TableCell>
                      <TableCell className="text-right">
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={() => setSelectedSaleId(sale.id)}
                        >
                          <Eye className="mr-1 h-4 w-4" />
                          Voir
                        </Button>
                      </TableCell>
                    </TableRow>
                  ))}
              </TableBody>
            </Table>
          </div>

          {totalPages > 1 && (
            <div className="flex items-center justify-between">
              <span className="text-sm text-gray-500">
                Page {page} sur {totalPages}
              </span>
              <div className="flex gap-2">
                <Button
                  variant="outline"
                  size="sm"
                  disabled={page <= 1 || loading}
                  onClick={() => setPage((value) => Math.max(1, value - 1))}
                >
                  Précédent
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  disabled={page >= totalPages || loading}
                  onClick={() => setPage((value) => Math.min(totalPages, value + 1))}
                >
                  Suivant
                </Button>
              </div>
            </div>
          )}
        </CardContent>
      </Card>

      <SaleDetailsModal
        open={Boolean(selectedSaleId)}
        saleId={selectedSaleId}
        onClose={() => setSelectedSaleId(null)}
      />
    </div>
  )
}
