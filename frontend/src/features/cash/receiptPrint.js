/**
 * Impression réelle des tickets de caisse 80 mm.
 *
 * Le ticket est rendu dans une fenêtre autonome : ni le thème de l'application
 * ni la règle CSS globale `@media print` (réservée au rapport de caisse) ne
 * peuvent masquer le document imprimé.
 */

import QRCode from 'qrcode'
import { formatCurrency, formatDateTime } from '@/lib/utils'

export const PAYMENT_METHOD_LABELS = {
  cash: 'Espèces',
  card: 'Carte',
  mobile: 'Mobile Money',
  credit: 'Crédit',
}

export function getPaymentMethodLabel(method, fallback = method || '-') {
  return PAYMENT_METHOD_LABELS[method] || fallback
}

function number(value) {
  const parsed = Number(value)
  return Number.isFinite(parsed) ? parsed : 0
}

function text(value, fallback = '-') {
  const normalized = value === undefined || value === null ? '' : String(value).trim()
  return normalized || fallback
}

function escapeHtml(value) {
  return String(value ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;')
}

function firstValue(...values) {
  return values.find(
    (value) => value !== undefined && value !== null && String(value).trim() !== ''
  )
}

function normalizeFiscal(receipt = {}) {
  const source = receipt.emecef_invoice || receipt.emecef || {}
  const status = String(source.status || '')
  const normalizedStatus = ['pending', 'confirmed', 'synced', 'error'].includes(status)
    ? status
    : ''

  return {
    code: text(
      firstValue(
        source.code_mecef_dgi,
        source.codeMECeFDGI,
        receipt.code_mecef_dgi,
        receipt.codeMECeFDGI
      ),
      ''
    ),
    nim: text(firstValue(source.nim, receipt.nim), ''),
    counters: text(firstValue(source.counters, receipt.counters), ''),
    dateTime: text(firstValue(source.date_time, source.dateTime, receipt.date_time), ''),
    qrCode: text(firstValue(source.qr_code, source.qrCode, receipt.qr_code), ''),
    status: normalizedStatus,
  }
}

/**
 * Convertit la chaîne QR retournée par la DGI en SVG imprimable.
 * Le contenu du QR n'est jamais reconstruit localement : il s'agit de la
 * valeur officielle `qrCode` renvoyée lors de la confirmation.
 */
function buildFiscalQrSvg(value) {
  if (!value) return ''
  try {
    const qr = QRCode.create(value, { errorCorrectionLevel: 'M' })
    const size = qr.modules.size
    const quietZone = 2
    const total = size + quietZone * 2
    const modules = []
    for (let row = 0; row < size; row += 1) {
      for (let column = 0; column < size; column += 1) {
        if (qr.modules.data[row * size + column]) {
          modules.push(`M${column + quietZone} ${row + quietZone}h1v1h-1z`)
        }
      }
    }
    return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${total} ${total}" width="34mm" height="34mm" shape-rendering="crispEdges" role="img" aria-label="QR code fiscal DGI"><rect width="100%" height="100%" fill="#fff"/><path d="${modules.join(' ')}" fill="#000"/></svg>`
  } catch {
    return ''
  }
}

export function normalizeReceiptForPrint(receipt = {}, pharmacy = {}, cashier) {
  const paidAt = receipt.payment_date || receipt.created_at || new Date().toISOString()
  const items = (receipt.items || []).map((item) => {
    const quantity = number(item.quantity ?? 1)
    const unitPrice = number(item.unit_price ?? item.price ?? 0)
    return {
      name: text(item.product_name || item.name, 'Article'),
      batch: item.batch_number ? text(item.batch_number, '') : '',
      quantity,
      unitPrice,
      lineTotal: number(item.line_total ?? unitPrice * quantity),
      saleUnit: item.sale_unit || '',
    }
  })

  return {
    saleNumber: text(receipt.sale_number, `#${receipt.id || ''}`),
    paidAt,
    printedAt: new Date().toISOString(),
    cashier: text(receipt.cashier || cashier, '-'),
    customer: text(receipt.customer_name || receipt.customer?.name, 'Anonyme'),
    paymentMethod: getPaymentMethodLabel(receipt.payment_method),
    items,
    subtotal: number(receipt.subtotal ?? receipt.total_amount ?? receipt.total ?? 0),
    taxAmount: number(receipt.tax_amount ?? 0),
    discountAmount: number(receipt.discount_amount ?? receipt.discount ?? 0),
    insuranceAmount: number(receipt.insurance_amount ?? 0),
    invoiceTotal: number(receipt.invoice_total ?? 0),
    totalAmount: number(receipt.total_amount ?? receipt.total ?? 0),
    amountPaid: number(receipt.amount_paid ?? receipt.paid_amount ?? 0),
    change: number(receipt.change ?? 0),
    isInsuranceSale: Boolean(receipt.is_insurance_sale),
    fiscal: normalizeFiscal(receipt),
    pharmacy: {
      name: text(pharmacy.name, 'Pharma 360'),
      address: pharmacy.address ? text(pharmacy.address, '') : '',
      phone: pharmacy.phone ? text(pharmacy.phone, '') : '',
      taxId: pharmacy.taxId || pharmacy.tax_id || '',
      license: pharmacy.license || pharmacy.pharmacy_license || '',
    },
  }
}

export function buildReceiptHtml(receipt = {}, pharmacy = {}, cashier) {
  const data = normalizeReceiptForPrint(receipt, pharmacy, cashier)
  const money = (value) => escapeHtml(formatCurrency(value))

  const rows = data.items
    .map((item) => {
      const label = `${item.name}${item.saleUnit === 'bulk' ? ' (vrac)' : ''}`
      const batch = item.batch ? `<div class="batch">Lot ${escapeHtml(item.batch)}</div>` : ''
      return `<tr><td class="item">${escapeHtml(label)}${batch}</td><td class="qty">${item.quantity}</td><td class="amount">${money(item.lineTotal)}</td></tr>`
    })
    .join('')

  const fiscalIds = [
    data.pharmacy.taxId ? `<div>NIF/IFU : ${escapeHtml(data.pharmacy.taxId)}</div>` : '',
    data.pharmacy.license ? `<div>Licence : ${escapeHtml(data.pharmacy.license)}</div>` : '',
  ].filter(Boolean).join('')

  const insuranceRows = data.isInsuranceSale
    ? `<div class="row"><span>Total facturé</span><span>${money(data.invoiceTotal)}</span></div>
       <div class="row"><span>Part assureur</span><span>${money(data.insuranceAmount)}</span></div>
       <div class="row strong"><span>Part client encaissée</span><span>${money(data.totalAmount)}</span></div>`
    : `<div class="row strong"><span>Total</span><span>${money(data.totalAmount)}</span></div>`

  const fiscalQr = buildFiscalQrSvg(data.fiscal.qrCode)
  const fiscalRows = [
    data.fiscal.code ? `<div class="row"><span>Code MECeF/DGI</span><span class="fiscal-code">${escapeHtml(data.fiscal.code)}</span></div>` : '',
    data.fiscal.nim ? `<div class="row"><span>NIM</span><span>${escapeHtml(data.fiscal.nim)}</span></div>` : '',
    data.fiscal.counters ? `<div class="row"><span>Compteurs</span><span>${escapeHtml(data.fiscal.counters)}</span></div>` : '',
    data.fiscal.dateTime ? `<div class="row"><span>Date DGI</span><span>${escapeHtml(data.fiscal.dateTime)}</span></div>` : '',
  ].filter(Boolean).join('')

  const fiscalBlock = data.fiscal.code
    ? `<div class="separator"></div>
       <div class="center fiscal-title">FACTURE NORMALISÉE e-MECeF</div>
       ${fiscalRows}
       ${fiscalQr ? `<div class="qr">${fiscalQr}</div><div class="center muted">QR code officiel DGI</div>` : ''}`
    : data.fiscal.status === 'pending'
      ? `<div class="separator"></div>
         <div class="center fiscal-pending">e-MECeF : certification en attente</div>
         <div class="center muted">Ticket provisoire, non valable pour le fisc tant que la DGI n'a pas renvoyé le code MECeF et le QR code.</div>`
      : ''

  return `<!DOCTYPE html>
<html lang="fr">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=80mm">
  <title>Ticket ${escapeHtml(data.saleNumber)}</title>
  <style>
    @page { size: 80mm auto; margin: 0; }
    * { box-sizing: border-box; }
    html, body { margin: 0; padding: 0; background: #fff; color: #000; }
    body { width: 80mm; font-family: "Courier New", Courier, monospace; font-size: 10pt; line-height: 1.35; }
    .sheet { width: 80mm; padding: 2mm; }
    .center { text-align: center; }
    .pharmacy { font-size: 12pt; font-weight: 700; text-transform: uppercase; word-break: break-word; }
    .muted { font-size: 8.5pt; }
    .separator { border-top: 1px dashed #000; margin: 2mm 0; }
    .row { display: flex; justify-content: space-between; gap: 2mm; margin: 0.5mm 0; }
    .row.strong { font-weight: 700; }
    table { width: 100%; border-collapse: collapse; }
    td { vertical-align: top; padding: 0.5mm 0; }
    td.item { word-break: break-word; }
    td.qty { width: 10mm; text-align: center; }
    td.amount { width: 24mm; text-align: right; white-space: nowrap; }
    .batch { font-size: 8pt; }
    .fiscal-title { font-weight: 700; margin-bottom: 1mm; }
    .fiscal-code { font-weight: 700; word-break: break-all; text-align: right; }
    .fiscal-pending { font-weight: 700; color: #000; }
    .qr { display: flex; justify-content: center; margin: 2mm 0 1mm; }
    .footer { margin-top: 3mm; text-align: center; font-size: 8.5pt; }
    @media screen { body { padding: 8px; } }
    @media print { .sheet { width: 80mm; } tr { break-inside: avoid; } }
  </style>
</head>
<body>
  <div class="sheet">
    <div class="center pharmacy">${escapeHtml(data.pharmacy.name)}</div>
    ${data.pharmacy.address ? `<div class="center muted">${escapeHtml(data.pharmacy.address)}</div>` : ''}
    ${data.pharmacy.phone ? `<div class="center muted">Tél. ${escapeHtml(data.pharmacy.phone)}</div>` : ''}
    ${fiscalIds}
    <div class="separator"></div>
    <div class="center">TICKET DE CAISSE</div>
    <div class="row"><span>N° vente</span><span>${escapeHtml(data.saleNumber)}</span></div>
    <div class="row"><span>Date paiement</span><span>${escapeHtml(formatDateTime(data.paidAt))}</span></div>
    <div class="row"><span>Caissier</span><span>${escapeHtml(data.cashier)}</span></div>
    <div class="row"><span>Client</span><span>${escapeHtml(data.customer)}</span></div>
    <div class="row"><span>Paiement</span><span>${escapeHtml(data.paymentMethod)}</span></div>
    <div class="separator"></div>
    <table><tbody>${rows}</tbody></table>
    <div class="separator"></div>
    <div class="row"><span>Sous-total</span><span>${money(data.subtotal)}</span></div>
    ${data.taxAmount ? `<div class="row"><span>TVA</span><span>${money(data.taxAmount)}</span></div>` : ''}
    ${data.discountAmount ? `<div class="row"><span>Remise</span><span>-${money(data.discountAmount)}</span></div>` : ''}
    ${insuranceRows}
    <div class="row"><span>Montant payé</span><span>${money(data.amountPaid)}</span></div>
    <div class="row"><span>Monnaie rendue</span><span>${money(data.change)}</span></div>
    ${fiscalBlock}
    <div class="separator"></div>
    <div class="footer">Merci de votre visite.</div>
    <div class="footer muted">Édité le ${escapeHtml(formatDateTime(data.printedAt))}</div>
  </div>
</body>
</html>`
}

export function printReceipt(receipt = {}, pharmacy = {}, cashier) {
  const html = buildReceiptHtml(receipt, pharmacy, cashier)
  const win = window.open('', '_blank', 'width=360,height=800')

  if (!win || !win.document) {
    throw new Error('Autorisez les fenêtres contextuelles pour imprimer le ticket')
  }

  win.document.open()
  win.document.write(html)
  win.document.close()
  win.focus()

  let printed = false
  const triggerPrint = () => {
    if (printed) return
    printed = true
    // Laisse le temps au navigateur de composer la page 80 mm avant d'ouvrir
    // la boîte d'impression, sinon certains imprimeurs sortent une page vide.
    if (typeof win.setTimeout === 'function') win.setTimeout(() => win.print(), 120)
    else win.print()
  }

  if (win.document.readyState === 'complete') triggerPrint()
  else win.document.addEventListener('DOMContentLoaded', triggerPrint, { once: true })

  return win
}
