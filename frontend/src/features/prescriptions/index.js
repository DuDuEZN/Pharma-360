import PrescriptionsPage from './pages/PrescriptionsPage'
import prescriptionsApi from './api'
export { PrescriptionsPage }
export { default as prescriptionsApi } from './api'
export const prescriptionsNavigation = { name: 'Ordonnances', href: '/prescriptions', roles: ['admin', 'manager', 'seller'] }
export const prescriptionsModule = {
  name: 'prescriptions',
  licenseFeature: 'prescriptions',
  navigation: prescriptionsNavigation,
  pages: { PrescriptionsPage },
  api: prescriptionsApi,
}
export default prescriptionsModule