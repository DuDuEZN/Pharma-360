import React from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '@/hooks/useAuth'
import { accessibleModules, getModule } from '@/config/modules'
import { cn } from '@/lib/utils'

/**
 * Sélecteur de modules.
 *
 * Chaque module possède son propre menu : ce sélecteur est le seul point de
 * passage d'un module à l'autre. Il ne liste que les modules autorisés pour
 * le rôle de l'utilisateur connecté.
 */
export default function ModuleSwitcher({ moduleKey }) {
  const navigate = useNavigate()
  const { user } = useAuth()
  const modules = accessibleModules(user?.role)
  const active = getModule(moduleKey)

  if (modules.length <= 1) {
    return (
      <div className="px-3 pb-2">
        <div className="flex items-center gap-2 rounded-xl bg-black/[0.045] px-3 py-2 dark:bg-white/[0.07]">
          <active.icon className="h-4 w-4 text-primary-600 dark:text-primary-300" />
          <span className="text-[12.5px] font-semibold tracking-tight text-secondary-800 dark:text-white">
            {active.name}
          </span>
        </div>
      </div>
    )
  }

  return (
    <div className="px-3 pb-2">
      <p className="px-1 pb-1.5 text-[10px] font-semibold uppercase tracking-[0.08em] text-secondary-400 dark:text-secondary-500">
        Module
      </p>
      <div className="grid grid-cols-2 gap-1">
        {modules.map((module) => {
          const isActive = module.key === moduleKey
          return (
            <button
              key={module.key}
              type="button"
              onClick={() => navigate(module.home)}
              title={module.description}
              className={cn(
                'flex items-center gap-1.5 rounded-lg px-2 py-1.5 text-left text-[11.5px] font-medium tracking-tight transition-all duration-200 ease-apple',
                isActive
                  ? 'bg-primary-600 text-white shadow-apple-sm'
                  : 'text-secondary-600 hover:bg-black/[0.05] dark:text-secondary-300 dark:hover:bg-white/[0.08]'
              )}
            >
              <module.icon className="h-3.5 w-3.5 shrink-0" />
              <span className="truncate">{module.shortName}</span>
            </button>
          )
        })}
      </div>
      <div className="mt-2 h-px bg-black/[0.06] dark:bg-white/10" />
    </div>
  )
}
