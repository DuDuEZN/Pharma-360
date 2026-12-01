/**
 * Module frontend Gestion Financière & Trésorerie.
 *
 * API publique : pages, navigation et couche d'accès au domaine. Les autres
 * modules ne doivent pas importer les fichiers internes du module.
 */

import {
  Banknote,
  FileText,
  LayoutDashboard,
  Receipt,
  ShoppingCart,
  Wallet,
} from 'lucide-react'

import FinanceDashboardPage from './pages/FinanceDashboardPage'
import FinanceSalesPage from './pages/FinanceSalesPage'
import ReceivablesPage from './pages/ReceivablesPage'
import ExpensesPage from './pages/ExpensesPage'
import SupplierInvoicesPage from './pages/SupplierInvoicesPage'
import financeApi from './api'

const FINANCE_ROLES = ['admin', 'manager']

export const financeSalesNavigation = {
  name: 'Ventes',
  href: '/finance/sales',
  icon: ShoppingCart,
  roles: FINANCE_ROLES,
}

export const financeReceivablesNavigation = {
  name: 'Crédits clients & assureurs',
  href: '/finance/receivables',
  icon: Receipt,
  roles: FINANCE_ROLES,
}

export const financeExpensesNavigation = {
  name: 'Dépenses',
  href: '/finance/expenses',
  icon: Banknote,
  roles: FINANCE_ROLES,
}

export const financeSupplierInvoicesNavigation = {
  name: 'Factures fournisseurs',
  href: '/finance/supplier-invoices',
  icon: FileText,
  roles: FINANCE_ROLES,
}

/**
 * Entrée unique de la sidebar : tous les écrans financiers sont des enfants de
 * « Gestion financière » et ne polluent plus le menu principal.
 */
export const financeNavigation = {
  name: 'Gestion financière',
  href: '/finance',
  icon: Wallet,
  roles: FINANCE_ROLES,
  children: [
    {
      name: "Vue d'ensemble",
      href: '/finance',
      icon: LayoutDashboard,
      roles: FINANCE_ROLES,
    },
    financeSalesNavigation,
    financeReceivablesNavigation,
    financeExpensesNavigation,
    financeSupplierInvoicesNavigation,
  ],
}

export const financeModule = {
  name: 'finance',
  licenseFeature: 'finance',
  navigation: financeNavigation,
  pages: {
    FinanceDashboardPage,
    FinanceSalesPage,
    ReceivablesPage,
    ExpensesPage,
    SupplierInvoicesPage,
  },
  api: financeApi,
}

export {
  FinanceDashboardPage,
  FinanceSalesPage,
  ReceivablesPage,
  ExpensesPage,
  SupplierInvoicesPage,
}
export default financeModule
