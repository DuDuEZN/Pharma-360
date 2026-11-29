import { beforeEach, describe, expect, it, vi } from 'vitest'
import {
  completeEmecefIssue,
  enqueueEmecefIssue,
  listEmecefQueue,
  removeEmecefIssue,
  syncEmecefQueue,
} from '@/features/cash/emecefQueue'

beforeEach(() => {
  localStorage.clear()
  vi.restoreAllMocks()
  Object.defineProperty(navigator, 'onLine', { configurable: true, value: true })
})

describe('file locale des certifications e-MECeF', () => {
  it('enregistre une seule fois la même référence idempotente', () => {
    enqueueEmecefIssue({
      saleId: 42,
      saleNumber: 'VTE-42',
      reference: 'sale-42-VTE-42',
    })
    enqueueEmecefIssue({
      saleId: 42,
      saleNumber: 'VTE-42',
      reference: 'sale-42-VTE-42',
    })

    expect(listEmecefQueue()).toHaveLength(1)
  })

  it('transmet la référence au backend et marque la certification synchronisée', async () => {
    enqueueEmecefIssue({
      saleId: 42,
      saleNumber: 'VTE-42',
      reference: 'sale-42-VTE-42',
    })
    const issue = vi.fn().mockResolvedValue({
      data: { code_mecef_dgi: 'MECEF-2026-00000001' },
    })
    const onSynced = vi.fn()

    const synced = await syncEmecefQueue({ issue, onSynced })

    expect(synced).toBe(1)
    expect(issue).toHaveBeenCalledWith(42, 'sale-42-VTE-42')
    expect(onSynced).toHaveBeenCalledTimes(1)
    expect(listEmecefQueue()[0]).toMatchObject({
      status: 'synced',
      codeMecefDgi: 'MECEF-2026-00000001',
    })
  })

  it('conserve la demande en attente après une panne puis la régularise', async () => {
    enqueueEmecefIssue({
      saleId: 7,
      saleNumber: 'VTE-7',
      reference: 'sale-7-VTE-7',
    })
    const issue = vi
      .fn()
      .mockRejectedValueOnce(new Error('offline'))
      .mockResolvedValueOnce({ data: { code_mecef_dgi: 'MECEF-2026-00000002' } })

    expect(await syncEmecefQueue({ issue })).toBe(0)
    expect(listEmecefQueue()[0].status).toBe('pending')

    expect(await syncEmecefQueue({ issue })).toBe(1)
    expect(issue).toHaveBeenCalledTimes(2)
    expect(listEmecefQueue()[0].status).toBe('synced')
  })

  it('ne tente rien pendant une coupure réseau', async () => {
    Object.defineProperty(navigator, 'onLine', { configurable: true, value: false })
    enqueueEmecefIssue({
      saleId: 9,
      saleNumber: 'VTE-9',
      reference: 'sale-9-VTE-9',
    })
    const issue = vi.fn()

    expect(await syncEmecefQueue({ issue })).toBe(0)
    expect(issue).not.toHaveBeenCalled()
  })

  it('permet de finaliser et retirer manuellement une demande', () => {
    enqueueEmecefIssue({
      saleId: 3,
      saleNumber: 'VTE-3',
      reference: 'sale-3-VTE-3',
    })

    completeEmecefIssue('sale-3-VTE-3', { codeMECeFDGI: 'MECEF-2026-00000003' })
    expect(listEmecefQueue()[0].codeMecefDgi).toBe('MECEF-2026-00000003')

    removeEmecefIssue('sale-3-VTE-3')
    expect(listEmecefQueue()).toHaveLength(0)
  })
})
