import { beforeEach, describe, expect, it, vi } from 'vitest'
import {
  completeOfflineSale,
  enqueueOfflineSale,
  listOfflineSales,
  syncOfflineSales,
} from '@/features/cash/offlineSaleQueue'

beforeEach(() => {
  localStorage.clear()
  vi.restoreAllMocks()
  Object.defineProperty(navigator, 'onLine', { configurable: true, value: true })
})

describe('file locale des encaissements hors ligne', () => {
  it('conserve le ticket et la référence idempotente', () => {
    const receipt = { id: 12, sale_number: 'VTE-12', items: [] }
    enqueueOfflineSale({
      localReference: 'offline-1',
      saleId: 12,
      saleNumber: 'VTE-12',
      paymentMethod: 'cash',
      amountPaid: 1000,
      paymentDate: '2026-11-29T18:00:00Z',
      receipt,
    })
    enqueueOfflineSale({
      localReference: 'offline-1',
      saleId: 12,
      saleNumber: 'VTE-12',
      paymentMethod: 'cash',
      amountPaid: 1000,
      receipt: { ...receipt, total_amount: 999 },
    })

    const items = listOfflineSales()
    expect(items).toHaveLength(1)
    expect(items[0].receipt.total_amount).toBeUndefined()
    expect(items[0].localReference).toBe('offline-1')
  })

  it('réconcilie une seule fois la même référence', async () => {
    enqueueOfflineSale({
      localReference: 'offline-2',
      saleId: 13,
      saleNumber: 'VTE-13',
      paymentMethod: 'mobile',
      amountPaid: 1500,
    })
    const reconcile = vi.fn().mockResolvedValue({
      data: { success: true, sale_id: 13, sale_number: 'VTE-13' },
    })

    expect(await syncOfflineSales({ reconcile })).toBe(1)
    expect(await syncOfflineSales({ reconcile })).toBe(0)
    expect(reconcile).toHaveBeenCalledTimes(1)
    expect(listOfflineSales()[0].status).toBe('reconciled')
  })

  it('garde l’encaissement en attente en cas de panne', async () => {
    enqueueOfflineSale({
      localReference: 'offline-3',
      saleId: 14,
      saleNumber: 'VTE-14',
      paymentMethod: 'card',
      amountPaid: 2000,
    })
    const reconcile = vi.fn().mockRejectedValue(new Error('offline'))

    expect(await syncOfflineSales({ reconcile })).toBe(0)
    expect(listOfflineSales()[0].status).toBe('pending')
  })

  it('ne réconcilie rien sans réseau', async () => {
    Object.defineProperty(navigator, 'onLine', { configurable: true, value: false })
    enqueueOfflineSale({
      localReference: 'offline-4',
      saleId: 15,
      saleNumber: 'VTE-15',
      paymentMethod: 'cash',
      amountPaid: 500,
    })
    const reconcile = vi.fn()

    expect(await syncOfflineSales({ reconcile })).toBe(0)
    expect(reconcile).not.toHaveBeenCalled()
  })

  it('permet de finaliser manuellement un encaissement', () => {
    enqueueOfflineSale({
      localReference: 'offline-5',
      saleId: 16,
      saleNumber: 'VTE-16',
      paymentMethod: 'cash',
      amountPaid: 700,
    })
    completeOfflineSale('offline-5', {
      sale_number: 'VTE-16',
      payment_date: '2026-11-29T19:00:00Z',
      cash_session_id: 4,
    })

    expect(listOfflineSales()[0]).toMatchObject({
      status: 'reconciled',
      cashSessionId: 4,
    })
  })
})
