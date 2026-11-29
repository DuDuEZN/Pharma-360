import InsurancePage from './pages/InsurancePage'
export { InsurancePage }
export { default as insuranceApi } from './api'
export const insuranceNavigation = { name: 'Assurance', href: '/insurance', roles: ['admin', 'manager', 'seller'] }