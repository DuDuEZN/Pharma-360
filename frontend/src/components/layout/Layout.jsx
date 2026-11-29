import React, { useState } from 'react'
import { Outlet, useLocation } from 'react-router-dom'
import Sidebar from './Sidebar'
import Header from './Header'
import { getModuleForPath } from '@/config/modules'

/**
 * Coquille commune aux modules.
 *
 * Le module actif est déduit du chemin : le menu latéral, l'en-tête et le
 * sélecteur de modules affichent uniquement le périmètre du module courant.
 * Chaque module possède ainsi son propre menu et ses propres routes.
 */
function Layout() {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)
  const location = useLocation()
  const moduleKey = getModuleForPath(location.pathname)

  return (
    <div className="min-h-screen bg-transparent text-secondary-900 dark:bg-transparent dark:text-white">
      <Sidebar
        moduleKey={moduleKey}
        mobileOpen={mobileMenuOpen}
        onClose={() => setMobileMenuOpen(false)}
      />
      <div className="lg:pl-[264px]">
        <Header moduleKey={moduleKey} onMenuClick={() => setMobileMenuOpen(true)} />
        <main className="mx-auto w-full max-w-[1440px] animate-fade-in px-4 pb-12 pt-6 sm:px-6 lg:px-8">
          <Outlet />
        </main>
      </div>
    </div>
  )
}

export default Layout
