/**
 * File locale durable des certifications e-MECeF en attente.
 *
 * La vente peut être encaissée puis imprimée avec un récapitulatif local ;
 * dès que la connexion revient, la file envoie les demandes au backend avec
 * une clé idempotente pour éviter une seconde certification par la DGI.
 */

const STORAGE_KEY = 'pharma360.emecef.queue.v1'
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

export function listEmecefQueue() {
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
    // Stockage indisponible : la file reste en mémoire pour la session.
  }
  return items
}

export function enqueueEmecefIssue({ saleId, saleNumber, reference, receipt }) {
  if (!reference) return listEmecefQueue()
  const items = listEmecefQueue()
  // Une référence déjà en file ne doit pas être écrasée : son ticket et son
  // état de certification sont la source de vérité pour la réimpression.
  if (items.some((item) => item.reference === reference)) return items
  items.push({
    reference,
    saleId,
    saleNumber,
    // Le ticket complet est conservé pour permettre une réimpression après
    // synchronisation, même si la modale de caisse a été fermée.
    receipt: receipt || null,
    status: 'pending',
    createdAt: new Date().toISOString(),
  })
  return persist(items)
}

export function completeEmecefIssue(reference, security = {}) {
  const items = listEmecefQueue().map((item) =>
    item.reference === reference
      ? {
          ...item,
          status: 'synced',
          syncedAt: new Date().toISOString(),
          codeMecefDgi: security.code_mecef_dgi || security.codeMECeFDGI || item.codeMecefDgi || '',
          nim: security.nim || item.nim || '',
          counters: security.counters || item.counters || '',
          dateTime: security.date_time || security.dateTime || item.dateTime || '',
          qrCode: security.qr_code || security.qrCode || item.qrCode || '',
          errorDesc: null,
        }
      : item
  )
  return persist(items)
}

export function removeEmecefIssue(reference) {
  return persist(listEmecefQueue().filter((item) => item.reference !== reference))
}

/**
 * Tente de synchroniser la file. `issue` reçoit (saleId, reference).
 * La file n'est vidée que lorsque le backend a confirmé la certification.
 */
export async function syncEmecefQueue({ issue, onSynced } = {}) {
  if (typeof issue !== 'function') return 0
  if (typeof navigator !== 'undefined' && navigator.onLine === false) return 0

  let synced = 0
  for (const item of listEmecefQueue()) {
    if (item.status === 'synced') continue
    try {
      const response = await issue(item.saleId, item.reference)
      const data = response?.data || response || {}
      completeEmecefIssue(item.reference, data)
      synced += 1
      if (typeof onSynced === 'function') {
        onSynced({ ...item, security: data })
      }
    } catch {
      // On garde l'élément en attente : une nouvelle tentative aura lieu
      // au prochain événement `online` ou au prochain paiement.
      break
    }
  }
  return synced
}
