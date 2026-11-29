import React from 'react'
import { NavLink, useLocation } from 'react-router-dom'
import { useAuth } from '../../hooks/useAuth'
import { useTheme } from '../../providers/ThemeProvider'
import { usePharmacy } from '../../providers/PharmacyProvider'
import { HelpCircle, Monitor, Moon, Sun, X } from 'lucide-react'
import { cn } from '@/lib/utils'
import ModuleSwitcher from './ModuleSwitcher'
import { getModule, navigationForModule } from '@/config/modules'

function matchLength(href, pathname) {
  if (href === '/') {
    return pathname === '/' ? 0 : -1
  }
  if (pathname === href) {
    return href.length
  }
  if (pathname.startsWith(href + '/')) {
    return href.length
  }
  return -1
}

function Sidebar({ moduleKey, mobileOpen = false, onClose }) {
  const { user } = useAuth()
  const { theme, setTheme } = useTheme()
  const { pharmacy } = usePharmacy()
  const location = useLocation()

  const module = getModule(moduleKey)
  const navigation = navigationForModule(moduleKey, user?.role)

  // Le lien le plus spécifique gagne : /sales/new ne doit pas activer /sales.
  const bestMatch = navigation.reduce((best, item) => {
    const length = matchLength(item.href, location.pathname)
    return length > best ? length : best
  }, -1)

  const themeItems = [
    { icon: Sun, label: 'Clair', value: 'light' },
    { icon: Moon, label: 'Sombre', value: 'dark' },
    { icon: Monitor, label: 'Système', value: 'system' },
  ]

  return (
    <>
      {/* Voile mobile */}
      <div
        className={cn(
          'fixed inset-0 z-40 bg-black/20 backdrop-blur-sm transition-opacity duration-300 ease-apple lg:hidden',
          mobileOpen ? 'opacity-100' : 'pointer-events-none opacity-0'
        )}
        onClick={onClose}
        aria-hidden="true"
      />

      <aside
        className={cn(
          'fixed left-0 top-0 z-50 flex h-screen w-[264px] flex-col border-r border-black/[0.06] bg-white/75 backdrop-blur-2xl backdrop-saturate-150 transition-transform duration-[320ms] ease-spring dark:border-white/10 dark:bg-[#161617]/80 lg:translate-x-0',
          mobileOpen ? 'translate-x-0' : '-translate-x-full'
        )}
      >
        {/* Logo / nom de la pharmacie */}
        <div className="flex h-[68px] items-center gap-3 px-5">
          <img
            src="/logo-emblem.png"
            alt="Pharma 360"
            className="h-10 w-10 shrink-0 rounded-xl object-contain"
          />
          <div className="min-w-0 flex-1">
            <p className="truncate font-heading text-[15px] font-bold leading-tight tracking-tight text-[color:var(--p360-text-dark)] dark:text-white">
              Pharma 360
            </p>
            <p className="truncate text-[11px] font-medium text-secondary-500 dark:text-secondary-400">
              {pharmacy.name || 'Gestion de pharmacie'}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-full p-1.5 text-secondary-500 transition-colors hover:bg-black/[0.05] dark:hover:bg-white/10 lg:hidden"
            aria-label="Fermer le menu"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Sélecteur de modules + menu du module actif */}
        <ModuleSwitcher moduleKey={moduleKey} />

        <nav className="flex-1 space-y-0.5 overflow-y-auto px-3 py-2">
          <p className="px-1 pb-1.5 text-[10px] font-semibold uppercase tracking-[0.08em] text-secondary-400 dark:text-secondary-500">
            {module.name}
          </p>
          {navigation.map((item) => {
            const isActive = matchLength(item.href, location.pathname) === bestMatch

            return (
              <NavLink
                key={item.href}
                to={item.href}
                onClick={onClose}
                className={({ isActive: linkActive }) =>
                  cn(
                    'group flex items-center gap-3 rounded-xl px-3 py-2 text-[13.5px] font-medium tracking-tight transition-all duration-200 ease-apple',
                    isActive || linkActive
                      ? 'bg-primary-600 text-white shadow-apple-sm'
                      : 'text-secondary-600 hover:bg-black/[0.045] hover:text-secondary-900 dark:text-secondary-300 dark:hover:bg-white/[0.07] dark:hover:text-white'
                  )
                }
              >
                {({ isActive: linkActive }) => {
                  const active = isActive || linkActive
                  return (
                    <>
                      <item.icon
                        className={cn(
                          'h-[18px] w-[18px] shrink-0 transition-colors duration-200',
                          active
                            ? 'text-white'
                            : 'text-secondary-400 group-hover:text-secondary-600 dark:text-secondary-500 dark:group-hover:text-secondary-300'
                        )}
                        strokeWidth={2}
                      />
                      <span className="truncate">{item.name}</span>
                    </>
                  )
                }}
              </NavLink>
            )
          })}

          <div className="mt-2 h-px bg-black/[0.06] dark:bg-white/10" />
          <NavLink
            to="/help"
            onClick={onClose}
            className={({ isActive }) =>
              cn(
                'group flex items-center gap-3 rounded-xl px-3 py-2 text-[13.5px] font-medium tracking-tight transition-all duration-200 ease-apple',
                isActive
                  ? 'bg-primary-600 text-white shadow-apple-sm'
                  : 'text-secondary-600 hover:bg-black/[0.045] hover:text-secondary-900 dark:text-secondary-300 dark:hover:bg-white/[0.07] dark:hover:text-white'
              )
            }
          >
            <HelpCircle className="h-[18px] w-[18px] shrink-0 text-secondary-400 group-hover:text-secondary-600 dark:text-secondary-500 dark:group-hover:text-secondary-300" strokeWidth={2} />
            <span className="truncate">Aide</span>
          </NavLink>
        </nav>

        {/* Sélecteur de thème */}
        <div className="px-3 pb-4">
          <div className="flex items-center gap-1 rounded-xl border border-black/[0.06] bg-white/60 p-1 dark:border-white/10 dark:bg-white/[0.06]">
            {themeItems.map((themeItem) => (
              <button
                key={themeItem.value}
                onClick={() => setTheme(themeItem.value)}
                title={themeItem.label}
                className={cn(
                  'flex h-8 flex-1 items-center justify-center rounded-lg transition-all duration-200 ease-apple',
                  theme === themeItem.value
                    ? 'bg-white text-secondary-900 shadow-apple-sm dark:bg-white/15 dark:text-white'
                    : 'text-secondary-400 hover:text-secondary-600 dark:text-secondary-500 dark:hover:text-secondary-300'
                )}
              >
                <themeItem.icon className="h-4 w-4" />
              </button>
            ))}
          </div>
        </div>
      </aside>
    </>
  )
}

export default Sidebar
