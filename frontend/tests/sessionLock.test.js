import { describe, expect, it } from 'vitest'
import { idleLimitMs, isIdle } from '../src/hooks/useSessionLock'

describe('Verrouillage de session', () => {
  it('utilise la durée configurée en minutes', () => {
    expect(idleLimitMs(15)).toBe(15 * 60 * 1000)
    expect(idleLimitMs('30')).toBe(30 * 60 * 1000)
  })

  it('retombe sur 30 minutes pour une valeur invalide', () => {
    expect(idleLimitMs(0)).toBe(30 * 60 * 1000)
    expect(idleLimitMs('abc')).toBe(30 * 60 * 1000)
  })

  it('verrouille uniquement après la durée d’inactivité', () => {
    const lastActivity = 1_000_000
    expect(isIdle(lastActivity, lastActivity + 14 * 60 * 1000, 15)).toBe(false)
    expect(isIdle(lastActivity, lastActivity + 15 * 60 * 1000, 15)).toBe(true)
  })
})
