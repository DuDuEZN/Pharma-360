import { afterAll, beforeAll, describe, expect, it } from 'vitest'
import {
  formatDate,
  formatDateShort,
  formatDayMonth,
  parseDate,
  toDateParam,
} from '../src/lib/utils'

const originalTimezone = process.env.TZ

// Fuseau négatif : c'est là que `new Date('YYYY-MM-DD')` décale d'un jour.
beforeAll(() => {
  process.env.TZ = 'Etc/GMT+2'
})

afterAll(() => {
  process.env.TZ = originalTimezone
})

describe('Dates du tableau de bord', () => {
  it('parse les dates sans heure en heure locale', () => {
    expect(parseDate('2026-11-30').getDate()).toBe(30)
    expect(parseDate('2026-11-30').getMonth()).toBe(10)
  })

  it('convertit une date locale en paramètre API', () => {
    expect(toDateParam(new Date(2026, 10, 30))).toBe('2026-11-30')
    expect(toDateParam('2026-11-30')).toBe('2026-11-30')
  })

  it('affiche les jours de mouvements sans décalage', () => {
    expect(formatDayMonth('2026-11-30')).toBe('30/11')
    expect(formatDateShort('2026-12-01')).toBe('01 déc.')
  })

  it('affiche la période complète du tableau de bord', () => {
    expect(formatDate('2026-11-30')).toBe('30 novembre 2026')
  })
})
