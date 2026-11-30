/**
 * Module frontend Gestion Financière & Trésorerie.
 *
 * API publique : pages, navigation et couche d'accès au domaine. Les autres
 * modules ne doivent pas importer les fichiers internes du module.
 */

import { Banknote, Receipt, Wallet } from 'lucide-react'

import FinanceDashboardPage from './pages/FinanceDashboardPage'
import ReceivablesPage from './pages/ReceivablesPage'
import ExpensesPage from './pages/ExpensesPage'
import financeApi from './api'

export const financeNavigation = {
  name: 'Gestion financière',
  href: '/finance',
  icon: Wallet,
  roles: ['admin', 'manager'],
}

export const financeReceivablesNavigation = {
  name: 'Créances',
  href: '/finance/receivables',
  icon: Receipt,
  roles: ['admin', 'manager'],
}

export const financeExpensesNavigation = {
  name: 'Dépenses',
  href: '/finance/expenses',
  icon: Banknote,
  roles: ['admin', 'manager'],
}

export const financeModule = {
  name: 'finance',
  licenseFeature: 'finance',
  navigation: financeNavigation,
  pages: { FinanceDashboardPage, ReceivablesPage, ExpensesPage },
  api: financeApi,
}

export { FinanceDashboardPage, ReceivablesPage, ExpensesPage }
export default financeModule
