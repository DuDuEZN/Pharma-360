/**
 * Module frontend Gestion Financière & Trésorerie.
 *
 * API publique : pages, navigation et couche d'accès au domaine. Les autres
 * modules ne doivent pas importer les fichiers internes du module.
 */

import { Wallet } from 'lucide-react'

import FinanceDashboardPage from './pages/FinanceDashboardPage'
import financeApi from './api'

export const financeNavigation = {
  name: 'Gestion financière',
  href: '/finance',
  icon: Wallet,
  roles: ['admin', 'manager'],
}

export const financeModule = {
  name: 'finance',
  licenseFeature: 'finance',
  navigation: financeNavigation,
  pages: { FinanceDashboardPage },
  api: financeApi,
}

export { FinanceDashboardPage }
export default financeModule
