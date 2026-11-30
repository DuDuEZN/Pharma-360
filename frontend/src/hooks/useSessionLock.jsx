import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
} from 'react'
import { Lock, LockKeyhole, LogOut, ShieldCheck, User } from 'lucide-react'
import { api } from '@/lib/api'
import { useAuth } from './useAuth'
import { usePharmacy } from '@/providers/PharmacyProvider'
import { Input } from '@/components/ui/input.jsx'
import { Button } from '@/components/ui/button.jsx'
import { Alert } from '@/components/ui/Alert'

export const SECURITY_SETTINGS_UPDATED_EVENT = 'pharma360:security-settings-updated'

const ACTIVITY_EVENTS = ['pointerdown', 'keydown', 'wheel', 'touchstart']
const SessionLockContext = createContext(null)

export function idleLimitMs(minutes) {
  const value = Number(minutes)
  const safeMinutes = Number.isFinite(value) && value > 0 ? value : 30
  return Math.max(1, safeMinutes) * 60 * 1000
}

export function isIdle(lastActivity, now, minutes) {
  return now - lastActivity >= idleLimitMs(minutes)
}

function LockScreen({ username, error, isUnlocking, onUnlock, onLogout }) {
  const { pharmacy } = usePharmacy()
  const [password, setPassword] = useState('')

  const handleSubmit = async (event) => {
    event.preventDefault()
    await onUnlock(password)
    setPassword('')
  }

  return (
    <div className="fixed inset-0 z-[9999] flex items-center justify-center overflow-hidden bg-[color:var(--p360-bg-canvas)] p-4">
      <div className="pointer-events-none absolute -left-32 -top-32 h-[420px] w-[420px] rounded-full bg-primary-400/25 blur-[120px]" />
      <div className="pointer-events-none absolute -bottom-40 -right-24 h-[460px] w-[460px] rounded-full bg-[#af52de]/20 blur-[130px]" />

      <div className="relative w-full max-w-[420px] animate-slide-up">
        <div className="rounded-3xl border border-white/60 bg-white/80 p-8 shadow-apple-lg backdrop-blur-2xl dark:border-white/10 dark:bg-white/[0.06]">
          <div className="mb-7 text-center">
            <div className="mx-auto mb-4 flex h-16 w-16 items-center justify-center rounded-2xl bg-primary-500/10 text-primary-600 dark:text-primary-300">
              <LockKeyhole className="h-8 w-8" />
            </div>
            <h1 className="font-heading text-[24px] font-bold tracking-tight text-[color:var(--p360-text-dark)] dark:text-white">
              Session verrouillée
            </h1>
            <p className="mt-1 text-[13px] text-secondary-600 dark:text-secondary-300">
              {pharmacy?.name || 'Pharma 360'}
            </p>
          </div>

          <div className="mb-5 flex items-center gap-3 rounded-xl bg-black/[0.035] p-3 dark:bg-white/[0.07]">
            <User className="h-4 w-4 text-secondary-500" />
            <span className="text-sm font-medium text-secondary-900 dark:text-white">
              {username}
            </span>
            <ShieldCheck className="ml-auto h-4 w-4 text-emerald-500" />
          </div>

          {error && (
            <Alert variant="danger" className="mb-5">
              <span>{error}</span>
            </Alert>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            <Input
              type="password"
              label="Mot de passe"
              placeholder="Mot de passe de session"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              leftIcon={Lock}
              required
              autoComplete="current-password"
              autoFocus
            />
            <Button type="submit" className="w-full" size="lg" disabled={isUnlocking}>
              {isUnlocking ? 'Déverrouillage…' : 'Déverrouiller la session'}
            </Button>
          </form>

          <button
            type="button"
            onClick={onLogout}
            className="mt-5 flex w-full items-center justify-center gap-2 text-[13px] font-medium text-secondary-500 transition-colors hover:text-danger-600 dark:text-secondary-400"
          >
            <LogOut className="h-4 w-4" />
            Se déconnecter
          </button>
        </div>
      </div>
    </div>
  )
}

export function SessionLockProvider({ children }) {
  const { user, isAuthenticated, login, logout } = useAuth()
  const [config, setConfig] = useState({ session_lock: true, session_timeout: 30 })
  const [isLocked, setIsLocked] = useState(false)
  const [error, setError] = useState(null)
  const [isUnlocking, setIsUnlocking] = useState(false)
  const lastActivityRef = useRef(Date.now())
  const lockedRef = useRef(false)

  const fetchConfig = useCallback(async () => {
    if (!isAuthenticated) return
    try {
      const response = await api.get('/settings/security')
      const data = response.data || {}
      const timeout = Number(data.session_timeout)
      setConfig({
        session_lock: data.session_lock !== false,
        session_timeout: Number.isFinite(timeout) && timeout > 0 ? timeout : 30,
      })
    } catch {
      // En cas d'indisponibilité, on conserve la dernière configuration connue.
    }
  }, [isAuthenticated])

  useEffect(() => {
    fetchConfig()
  }, [fetchConfig])

  useEffect(() => {
    const refresh = () => fetchConfig()
    window.addEventListener(SECURITY_SETTINGS_UPDATED_EVENT, refresh)
    window.addEventListener('focus', refresh)
    return () => {
      window.removeEventListener(SECURITY_SETTINGS_UPDATED_EVENT, refresh)
      window.removeEventListener('focus', refresh)
    }
  }, [fetchConfig])

  useEffect(() => {
    if (!isAuthenticated) {
      lockedRef.current = false
      setIsLocked(false)
    }
  }, [isAuthenticated])

  useEffect(() => {
    if (!config.session_lock && lockedRef.current) {
      lockedRef.current = false
      setIsLocked(false)
    }
  }, [config.session_lock])

  useEffect(() => {
    if (!isAuthenticated || !config.session_lock || isLocked) return undefined

    lastActivityRef.current = Date.now()
    const markActivity = () => {
      if (!lockedRef.current) lastActivityRef.current = Date.now()
    }
    ACTIVITY_EVENTS.forEach((event) =>
      window.addEventListener(event, markActivity, { passive: true })
    )

    const timer = window.setInterval(() => {
      if (lockedRef.current) return
      if (isIdle(lastActivityRef.current, Date.now(), config.session_timeout)) {
        lockedRef.current = true
        setIsLocked(true)
      }
    }, 1000)

    return () => {
      ACTIVITY_EVENTS.forEach((event) =>
        window.removeEventListener(event, markActivity)
      )
      window.clearInterval(timer)
    }
  }, [isAuthenticated, config.session_lock, config.session_timeout, isLocked])

  const lock = useCallback(() => {
    if (!isAuthenticated) return
    lockedRef.current = true
    setError(null)
    setIsLocked(true)
  }, [isAuthenticated])

  const unlock = useCallback(
    async (password) => {
      setError(null)
      if (!password || !password.trim()) {
        setError('Veuillez saisir votre mot de passe')
        return false
      }
      setIsUnlocking(true)
      try {
        const result = await login(user?.username, password)
        if (!result.success) {
          setError(result.message || 'Mot de passe incorrect')
          return false
        }
        lastActivityRef.current = Date.now()
        lockedRef.current = false
        setIsLocked(false)
        return true
      } finally {
        setIsUnlocking(false)
      }
    },
    [login, user]
  )

  return (
    <SessionLockContext.Provider value={{ isLocked, lock, unlock }}>
      {isLocked && isAuthenticated ? (
        <LockScreen
          username={user?.username}
          error={error}
          isUnlocking={isUnlocking}
          onUnlock={unlock}
          onLogout={logout}
        />
      ) : (
        children
      )}
    </SessionLockContext.Provider>
  )
}

export function useSessionLock() {
  const context = useContext(SessionLockContext)
  if (!context) {
    throw new Error('useSessionLock must be used within a SessionLockProvider')
  }
  return context
}

export default SessionLockProvider
