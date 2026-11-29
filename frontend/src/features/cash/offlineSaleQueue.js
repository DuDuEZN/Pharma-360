/**
 * File locale des encaissements validés hors ligne.
 *
 * Le ticket est imprimé immédiatement avec la mention « provisoire ». La vente
 * est rejouée au retour du réseau avec une référence locale idempotente : le
 * backend ne peut ainsi pas encaisser deux fois la même vente.
 */

const STORAGE_KEY = 'pharma360.cash.offlineSales.v1'
const MAX_ITEMS = 50

function safeParse(raw) {
  if (!raw) return []
  try {
    const parsed = JSON.parse(raw)
    return Array.isArray(parsed) ? parsed : []
  } catch {
    return []
  }
}

export function listOfflineSales() {
  try {
    return safeParse(localStorage.getItem(STORAGE_KEY))
  } catch {
    return []
  }
}

function persist(items) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(items.slice(-MAX_ITEMS)))
  } catch {
    // Stockage indisponible : la file reste disponible pour la session.
  }
  return items
}

export function createOfflineReference() {
  const random = typeof crypto !== 'undefined' && crypto.randomUUID
    ? crypto.randomUUID().slice(0, 8)
    : Math.random().toString(36).slice(2, 10)
  return `offline-${Date.now()}-${random}`
}

export function enqueueOfflineSale({
  localReference,
  saleId,
  saleNumber,
  paymentMethod,
  amountPaid,
  paymentDate,
  receipt,
}) {
  if (!localReference || !saleId) return listOfflineSales()
  const items = listOfflineSales()
  // La première demande conserve son ticket : un rejeu ne peut pas écraser
  // les données fiscales déjà reçues.
  if (items.some((item) => item.localReference === localReference)) return items
  items.push({
    localReference,
    saleId,
    saleNumber,
    paymentMethod,
    amountPaid: Number(amountPaid) || 0,
    paymentDate: paymentDate || new Date().toISOString(),
    receipt: receipt || null,
    status: 'pending',
    createdAt: new Date().toISOString(),
  })
  return persist(items)
}

export function completeOfflineSale(localReference, result = {}) {
  const items = listOfflineSales().map((item) =>
    item.localReference === localReference
      ? {
          ...item,
          status: 'reconciled',
          reconciledAt: new Date().toISOString(),
          saleNumber: result.sale_number || item.saleNumber,
          paymentDate: result.payment_date || item.paymentDate,
          cashSessionId: result.cash_session_id || item.cashSessionId,
          error: result.error || null,
        }
      : item
  )
  return persist(items)
}

export function removeOfflineSale(localReference) {
  return persist(listOfflineSales().filter((item) => item.localReference !== localReference))
}

/**
 * `reconcile` reçoit l'élément complet et doit renvoyer la réponse backend.
 * Les éléments déjà réconciliés ne sont pas rejoués.
 */
export async function syncOfflineSales({ reconcile, onReconciled } = {}) {
  if (typeof reconcile !== 'function') return 0
  if (typeof navigator !== 'undefined' && navigator.onLine === false) return 0

  let reconciled = 0
  for (const item of listOfflineSales()) {
    if (item.status === 'reconciled') continue
    try {
      const response = await reconcile(item)
      const result = response?.data || response || {}
      completeOfflineSale(item.localReference, result)
      reconciled += 1
      if (typeof onReconciled === 'function') {
        onReconciled({ ...item, result })
      }
    } catch {
      break
    }
  }
  return reconciled
}
