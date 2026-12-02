/**
 * Module frontend Ventes — bloc autonome du monolithe modulaire.
 *
 * API publique du module :
 * - `SalesPage`, `BulkLabelSheet` : les écrans ;
 * - `salesApi` : la couche d'accès au domaine ;
 * - `salesNavigation` : l'entrée de navigation déclarée par le module.
 *
 * Les autres domaines doivent consommer ce manifeste et non les fichiers
 * internes (`pages/`, `components/`, `api.js`).
 */

import { ShoppingCart } from 'lucide-react'

import SalesPage from './pages/SalesPage'
import SalesHistoryPage from './pages/SalesHistoryPage'
import BulkLabelSheet from './components/BulkLabelSheet'
import SaleDetailsModal from './components/SaleDetailsModal'
import salesApi from './api'

export const salesNavigation = {
  name: 'Ventes',
  href: '/sales',
  icon: ShoppingCart,
  roles: ['admin', 'manager', 'seller'],
}

export const salesModule = {
  name: 'sales',
  licenseFeature: 'sales',
  navigation: salesNavigation,
  pages: { SalesPage, SalesHistoryPage },
  components: { BulkLabelSheet, SaleDetailsModal },
  api: salesApi,
}

export { SalesPage, SalesHistoryPage, BulkLabelSheet, SaleDetailsModal, salesApi }
export default salesModule
