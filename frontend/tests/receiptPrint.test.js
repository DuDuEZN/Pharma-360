import { afterEach, describe, expect, it, vi } from 'vitest'
import { formatDateTime } from '@/lib/utils'
import {
  buildReceiptHtml,
  normalizeReceiptForPrint,
  printReceipt,
} from '@/features/cash/receiptPrint'

const receipt = {
  sale_number: 'VTE-2026-001',
  created_at: '2026-01-01T08:00:00.000Z',
  payment_date: '2026-01-01T14:32:00.000Z',
  cashier: 'caissiere1',
  customer_name: 'Client test',
  payment_method: 'mobile',
  amount_paid: 1200,
  change: 200,
  subtotal: 1000,
  tax_amount: 0,
  total_amount: 1000,
  is_insurance_sale: false,
  items: [
    {
      product_name: 'Paracétamol 500mg',
      batch_number: 'LOT-9',
      quantity: 2,
      unit_price: 500,
    },
  ],
}

const pharmacy = {
  name: 'Pharmacie Test',
  address: 'Cotonou',
  phone: '+229 01 00 00 00 00',
  taxId: 'IFU-123456',
  license: 'LIC-789',
}

describe('impression du ticket de caisse', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('utilise le mode de paiement et la date de paiement réels', () => {
    const data = normalizeReceiptForPrint(receipt, pharmacy, 'fallback')

    expect(data.paymentMethod).toBe('Mobile Money')
    expect(data.paidAt).toBe(receipt.payment_date)
    expect(data.cashier).toBe('caissiere1')
    expect(data.items[0].lineTotal).toBe(1000)
  })

  it('génère un document 80 mm avec les identifiants fiscaux disponibles', () => {
    const html = buildReceiptHtml(receipt, pharmacy)

    expect(html).toContain('@page { size: 80mm auto; margin: 0; }')
    expect(html).toContain('TICKET DE CAISSE')
    expect(html).toContain('VTE-2026-001')
    expect(html).toContain(formatDateTime(receipt.payment_date))
    expect(html).toContain('Mobile Money')
    expect(html).toContain('Paracétamol 500mg')
    expect(html).toContain('LOT-9')
    expect(html).toContain('IFU-123456')
    expect(html).toContain('LIC-789')
  })

  it('ouvre une fenêtre autonome et déclenche réellement window.print()', () => {
    const fakeWindow = {
      document: {
        readyState: 'complete',
        open: vi.fn(),
        write: vi.fn(),
        close: vi.fn(),
        addEventListener: vi.fn(),
      },
      focus: vi.fn(),
      print: vi.fn(),
      setTimeout: (callback) => callback(),
    }
    vi.spyOn(window, 'open').mockReturnValue(fakeWindow)

    printReceipt(receipt, pharmacy)

    expect(window.open).toHaveBeenCalledTimes(1)
    expect(fakeWindow.document.write).toHaveBeenCalledTimes(1)
    expect(fakeWindow.document.close).toHaveBeenCalledTimes(1)
    expect(fakeWindow.focus).toHaveBeenCalledTimes(1)
    expect(fakeWindow.print).toHaveBeenCalledTimes(1)
  })

  it('signale un pop-up bloqué au lieu de simuler une impression', () => {
    vi.spyOn(window, 'open').mockReturnValue(null)

    expect(() => printReceipt(receipt, pharmacy)).toThrow(
      /fenêtres contextuelles/
    )
  })
})
