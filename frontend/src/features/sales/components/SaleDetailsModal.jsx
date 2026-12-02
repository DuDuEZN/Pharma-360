import React, { useEffect, useState } from 'react'
import { Button } from '@/components/ui/button.jsx'
import { Badge } from '@/components/ui/badge.jsx'
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter,
} from '@/components/ui/dialog.jsx'
import {
  Table, TableBody, TableCell, TableHead, TableHeader, TableRow,
} from '@/components/ui/table.jsx'
import { formatCurrency, formatDate } from '@/lib/utils'
import { downloadScan, isImageScan, scanUrl } from '@/lib/files'
import salesApi from '../api'

const number = (value) => Number(value || 0)

export default function SaleDetailsModal({ open, saleId, onClose }) {
  const [sale, setSale] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!open || !saleId) {
      setSale(null)
      setError('')
      return undefined
    }

    let cancelled = false
    setLoading(true)
    setError('')
    salesApi
      .getSale(saleId)
      .then((response) => {
        if (!cancelled) setSale(response.data || null)
      })
      .catch((err) => {
        if (!cancelled) {
          setSale(null)
          setError(
            err?.response?.data?.detail ||
            err?.message ||
            'Impossible de charger le détail de la vente'
          )
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })

    return () => {
      cancelled = true
    }
  }, [open, saleId])

  if (!open) return null

  const items = sale?.items || []

  /** Exporte le détail de la vente en CSV (lisible Excel, UTF-8). */
  const handleDownload = () => {
    if (!sale) return
    const escape = (value) => `"${String(value ?? '').replace(/"/g, '""')}"`
    const rows = [
      ['Vente', sale.sale_number || sale.id],
      ['Statut', sale.status || ''],
      ['Date', sale.created_at ? formatDate(sale.created_at) : ''],
      ['Client', sale.insured_customer_name || sale.customer_name || 'Client anonyme'],
      ['Enregistrée par', sale.user_name || ''],
      ['Assureur', sale.insurer_snapshot || ''],
      ['Paiement', sale.payment_method || ''],
      [],
      ['Produit', 'Code', 'Lot', 'Code-barres lot', 'Quantité', 'Prix unitaire', 'Montant', 'Part assureur', 'Part client'],
      ...items.map((item) => [
        item.product_name,
        item.product_code || '',
        item.batch_number || '',
        item.batch_barcode || item.product_barcode || '',
        item.quantity,
        number(item.unit_price).toFixed(2),
        number(item.total_price).toFixed(2),
        number(item.insurance_amount).toFixed(2),
        number(item.patient_amount).toFixed(2),
      ]),
      [],
      ['Sous-total', number(sale.subtotal).toFixed(2)],
      ['Remise', number(sale.discount).toFixed(2)],
      ['TVA', number(sale.tax_amount).toFixed(2)],
      ['Total', number(sale.total).toFixed(2)],
    ]
    if (sale.is_insurance_sale) {
      rows.push(['Part assureur', number(sale.insurance_amount).toFixed(2)])
      rows.push(['Part client', number(sale.patient_amount).toFixed(2)])
    }

    const csv = '\ufeff' + rows.map((row) => row.map(escape).join(';')).join('\r\n')
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `vente-${sale.sale_number || sale.id}.csv`
    document.body.appendChild(link)
    link.click()
    document.body.removeChild(link)
    URL.revokeObjectURL(url)
  }
  const hasPreorder = Boolean(sale?.has_preorder) || items.some((item) => item.is_preorder)
  const kindLabel = sale?.is_insurance_sale
    ? 'Assurance'
    : hasPreorder
      ? 'Précommande'
      : 'Vente'
  return (
    <Dialog open onOpenChange={(value) => !value && onClose?.()}>
      <DialogContent className="max-h-[85vh] max-w-4xl overflow-y-auto">
        <DialogHeader>
          <DialogTitle>
            Détail {kindLabel.toLowerCase()} {sale?.sale_number ? `#${sale.sale_number}` : ''}
          </DialogTitle>
        </DialogHeader>

        {loading && <p className="py-4 text-sm text-gray-500">Chargement du détail…</p>}

        {!loading && error && (
          <p className="rounded-lg bg-danger-500/10 p-3 text-sm text-danger-600 dark:text-danger-300">
            {error}
          </p>
        )}

        {!loading && !error && sale && (
          <div className="space-y-4 text-sm">
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant="info">{kindLabel}</Badge>
              <Badge variant={sale.status === 'paid' ? 'success' : 'secondary'}>
                {sale.status}
              </Badge>
              {sale.created_at && (
                <span className="text-gray-500">{formatDate(sale.created_at)}</span>
              )}
            </div>

            <div className="grid grid-cols-1 gap-x-6 gap-y-1.5 md:grid-cols-2">
              <p><strong>Client :</strong> {sale.insured_customer_name || sale.customer_name || 'Client anonyme'}</p>
              <p><strong>Enregistrée par :</strong> {sale.user_name || '-'}</p>
              {sale.is_insurance_sale && (
                <>
                  <p><strong>Taux assureur :</strong> {number(sale.insurance_rate)}%</p>
                  <p><strong>Assureur :</strong> {sale.insurer_snapshot || '-'}</p>
                  <p><strong>Employeur :</strong> {sale.employer_snapshot || '-'}</p>
                  <p><strong>Police :</strong> {sale.policy_number_snapshot || '-'}</p>
                  <p><strong>Adhérent :</strong> {sale.member_number_snapshot || '-'}</p>
                </>
              )}
              {sale.payment_method && (
                <p><strong>Paiement :</strong> {sale.payment_method}{sale.payment_reference ? ` · ${sale.payment_reference}` : ''}</p>
              )}
              {sale.payment_date && (
                <p><strong>Payée le :</strong> {formatDate(sale.payment_date)}</p>
              )}
            </div>

            {sale.notes && (
              <div className="rounded-lg bg-black/[0.03] p-2 dark:bg-white/[0.05]">
                <strong>Notes :</strong> {sale.notes}
              </div>
            )}

            {sale.prescription_scan_path && (
              <div className="space-y-2 rounded-lg border border-black/[0.08] p-3 dark:border-white/10">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <strong>
                    Ordonnance {sale.prescription_number || ''}
                  </strong>
                  <div className="flex gap-2">
                    <a
                      href={scanUrl(sale.prescription_scan_path)}
                      target="_blank"
                      rel="noreferrer"
                      className="text-sm font-medium text-primary-600 underline-offset-2 hover:underline dark:text-primary-300"
                    >
                      Voir le scan
                    </a>
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => downloadScan(sale.prescription_scan_path, sale.prescription_number || 'ordonnance')}
                    >
                      Télécharger
                    </Button>
                  </div>
                </div>
                {isImageScan(sale.prescription_scan_path) && (
                  <img
                    src={scanUrl(sale.prescription_scan_path)}
                    alt="Scan de l'ordonnance"
                    className="max-h-64 w-full rounded border border-black/10 object-contain dark:border-white/10"
                  />
                )}
              </div>
            )}

            <div>
              <h4 className="mb-2 font-semibold">Articles</h4>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Produit</TableHead>
                    <TableHead>Qté</TableHead>
                    <TableHead>Prix unitaire</TableHead>
                    <TableHead>Montant</TableHead>
                    {sale.is_insurance_sale && (
                      <>
                        <TableHead>Part assureur</TableHead>
                        <TableHead>Part client</TableHead>
                      </>
                    )}
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {items.map((item) => (
                    <TableRow key={item.id || item.product_id}>
                      <TableCell>
                        <div className="font-medium">{item.product_name}</div>
                        <div className="text-xs text-gray-500">
                          {item.product_code || '—'} · Lot {item.batch_number || '—'}
                          {item.batch_location ? ` · ${item.batch_location}` : ''}
                        </div>
                        {item.is_preorder && (
                          <Badge variant="warning" className="mt-1">Précommande</Badge>
                        )}
                      </TableCell>
                      <TableCell>{item.quantity}</TableCell>
                      <TableCell>{formatCurrency(item.unit_price)}</TableCell>
                      <TableCell>{formatCurrency(item.total_price)}</TableCell>
                      {sale.is_insurance_sale && (
                        <>
                          <TableCell>{formatCurrency(item.insurance_amount)}</TableCell>
                          <TableCell>{formatCurrency(item.patient_amount)}</TableCell>
                        </>
                      )}
                    </TableRow>
                  ))}
                  {items.length === 0 && (
                    <TableRow>
                      <TableCell colSpan={sale.is_insurance_sale ? 6 : 4} className="text-center text-gray-500">
                        Aucun article enregistré.
                      </TableCell>
                    </TableRow>
                  )}
                </TableBody>
              </Table>
            </div>

            <div className="ml-auto w-full max-w-sm space-y-1 rounded-lg border border-black/[0.08] bg-black/[0.02] p-3 dark:border-white/10 dark:bg-white/[0.03]">
              <div className="flex justify-between"><span>Sous-total</span><span>{formatCurrency(sale.subtotal)}</span></div>
              {number(sale.discount) > 0 && (
                <div className="flex justify-between text-danger-500"><span>Remise</span><span>-{formatCurrency(sale.discount)}</span></div>
              )}
              <div className="flex justify-between"><span>TVA</span><span>{formatCurrency(sale.tax_amount)}</span></div>
              <div className="flex justify-between border-t pt-1 font-semibold dark:border-white/10">
                <span>Total</span><span>{formatCurrency(sale.total)}</span>
              </div>
              {sale.is_insurance_sale && (
                <>
                  <div className="flex justify-between text-primary-700 dark:text-primary-300">
                    <span>Part assureur ({number(sale.insurance_rate)}%)</span>
                    <span>{formatCurrency(sale.insurance_amount)}</span>
                  </div>
                  <div className="flex justify-between border-t pt-1 font-semibold dark:border-white/10">
                    <span>À encaisser en caisse</span>
                    <span>{formatCurrency(sale.amount_due ?? sale.patient_amount)}</span>
                  </div>
                </>
              )}
            </div>
          </div>
        )}

        <DialogFooter>
          <Button variant="outline" onClick={handleDownload} disabled={!sale}>
            Télécharger le détail
          </Button>
          <Button variant="outline" onClick={() => onClose?.()}>Fermer</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
