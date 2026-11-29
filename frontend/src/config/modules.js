/**
 * Registre des modules de l'application Pharma 360.
 *
 * Quatre modules métier distincts, chacun avec son propre menu :
 *  - Vente          : ventes, caisse, précommandes, catalogue, clients ;
 *  - Ordonnances    : ordonnancier et référentiels (prescripteurs, structures, patients) ;
 *  - Assurance      : assureurs, assurés, employeurs, ventes et facturation ;
 *  - Gestionnaire   : approvisionnement, stock, fournisseurs, rapports.
 *
 * L'administration est un espace technique séparé.
 *
 * Les pages ne doivent jamais importer la navigation d'un autre module :
 * le menu affiché est calculé ici à partir du chemin courant et du rôle.
 */

import {
  ArrowLeftRight,
  BarChart3,
  Building2,
  ClipboardList,
  CreditCard,
  Database,
  FileText,
  HelpCircle,
  LayoutDashboard,
  Package,
  Receipt,
  RotateCcw,
  Settings,
  Shield,
  ShoppingCart,
  Stethoscope,
  TrendingUp,
  Truck,
  UserRound,
  Users,
  Wallet,
} from 'lucide-react'

export const MODULE_KEYS = {
  SALES: 'sales',
  PRESCRIPTIONS: 'prescriptions',
  INSURANCE: 'insurance',
  MANAGER: 'manager',
  ADMIN: 'admin',
}

export const MODULES = {
  [MODULE_KEYS.SALES]: {
    key: MODULE_KEYS.SALES,
    name: 'Vente',
    shortName: 'Vente',
    description: 'Ventes, caisse, précommandes, catalogue et clients',
    icon: ShoppingCart,
    home: '/sales',
    roles: ['admin', 'manager', 'seller', 'cashier'],
    navigation: [
      { name: 'Ventes', href: '/sales', icon: ShoppingCart, roles: ['admin', 'manager', 'seller'] },
      { name: 'Nouvelle vente', href: '/sales/new', icon: Receipt, roles: ['admin', 'manager', 'seller'] },
      { name: 'Précommandes', href: '/sales/preorders', icon: Package, roles: ['admin', 'manager', 'seller'] },
      { name: 'Caisse', href: '/cashier', icon: CreditCard, roles: ['admin', 'cashier'] },
      { name: 'Produits', href: '/products', icon: Package, roles: ['admin', 'manager', 'seller'] },
      { name: 'Clients', href: '/customers', icon: UserRound, roles: ['admin', 'manager', 'seller'] },
      { name: 'Tableau de bord', href: '/', icon: LayoutDashboard, roles: ['admin', 'manager'] },
    ],
  },
  [MODULE_KEYS.PRESCRIPTIONS]: {
    key: MODULE_KEYS.PRESCRIPTIONS,
    name: 'Ordonnances',
    shortName: 'Ordonnances',
    description: 'Ordonnancier et référentiels de prescription',
    icon: FileText,
    home: '/prescriptions',
    roles: ['admin', 'manager', 'seller'],
    navigation: [
      { name: 'Ordonnancier', href: '/prescriptions', icon: FileText, roles: ['admin', 'manager', 'seller'] },
      { name: 'Prescripteurs', href: '/prescriptions/prescribers', icon: Stethoscope, roles: ['admin', 'manager', 'seller'] },
      { name: 'Structures sanitaires', href: '/prescriptions/structures', icon: Building2, roles: ['admin', 'manager', 'seller'] },
      { name: 'Patients', href: '/prescriptions/patients', icon: UserRound, roles: ['admin', 'manager', 'seller'] },
    ],
  },
  [MODULE_KEYS.INSURANCE]: {
    key: MODULE_KEYS.INSURANCE,
    name: 'Assurance',
    shortName: 'Assurance',
    description: 'Assureurs, assurés, employeurs, facturation et recouvrement',
    icon: Shield,
    home: '/insurance',
    roles: ['admin', 'manager', 'seller'],
    navigation: [
      { name: "Vue d'ensemble", href: '/insurance', icon: LayoutDashboard, roles: ['admin', 'manager', 'seller'] },
      { name: 'Assureurs', href: '/insurance/insurers', icon: Shield, roles: ['admin', 'manager', 'seller'] },
      { name: 'Assurés', href: '/insurance/insured', icon: UserRound, roles: ['admin', 'manager', 'seller'] },
      { name: 'Employeurs', href: '/insurance/employers', icon: Building2, roles: ['admin', 'manager', 'seller'] },
      { name: 'Ventes assurance', href: '/insurance/sales', icon: Receipt, roles: ['admin', 'manager', 'seller'] },
      { name: 'Facturation', href: '/insurance/invoices', icon: FileText, roles: ['admin', 'manager', 'seller'] },
      { name: 'Recouvrement', href: '/insurance/payments', icon: Wallet, roles: ['admin', 'manager', 'seller'] },
    ],
  },
  [MODULE_KEYS.MANAGER]: {
    key: MODULE_KEYS.MANAGER,
    name: 'Gestionnaire',
    shortName: 'Gestion',
    description: 'Approvisionnement, stock, fournisseurs et rapports',
    icon: BarChart3,
    home: '/manager/dashboard',
    roles: ['admin', 'manager', 'seller'],
    navigation: [
      { name: 'Tableau de bord', href: '/manager/dashboard', icon: LayoutDashboard, roles: ['admin', 'manager'] },
      { name: 'Inventaire', href: '/manager/inventory', icon: Package, roles: ['admin', 'manager'] },
      { name: 'Fournisseurs', href: '/manager/suppliers', icon: Users, roles: ['admin', 'manager'] },
      { name: 'Commandes', href: '/manager/orders', icon: ClipboardList, roles: ['admin', 'manager', 'seller'] },
      { name: 'Livraisons', href: '/manager/deliveries', icon: Truck, roles: ['admin', 'manager', 'seller'] },
      { name: 'Rapports', href: '/manager/reports', icon: FileText, roles: ['admin', 'manager'] },
      { name: 'Analytics', href: '/manager/analytics', icon: TrendingUp, roles: ['admin', 'manager'] },
      { name: 'Paramètres', href: '/manager/settings', icon: Settings, roles: ['admin', 'manager'] },
      { name: 'Sauvegarde', href: '/manager/backup', icon: Database, roles: ['admin', 'manager'] },
      { name: 'Restauration', href: '/manager/restore', icon: RotateCcw, roles: ['admin', 'manager'] },
    ],
  },
  [MODULE_KEYS.ADMIN]: {
    key: MODULE_KEYS.ADMIN,
    name: 'Administration',
    shortName: 'Admin',
    description: 'Utilisateurs, rôles, permissions et audit',
    icon: Settings,
    home: '/admin/users',
    roles: ['admin'],
    navigation: [
      { name: 'Utilisateurs', href: '/admin/users', icon: Users, roles: ['admin'] },
      { name: 'Rôles', href: '/admin/roles', icon: Shield, roles: ['admin'] },
      { name: 'Permissions', href: '/admin/permissions', icon: Shield, roles: ['admin'] },
      { name: 'Paramètres', href: '/admin/settings', icon: Settings, roles: ['admin'] },
      { name: 'Rapports', href: '/admin/reports', icon: FileText, roles: ['admin'] },
      { name: 'Analytics', href: '/admin/analytics', icon: TrendingUp, roles: ['admin'] },
      { name: "Journal d'audit", href: '/admin/audit', icon: ArrowLeftRight, roles: ['admin'] },
    ],
  },
}

/** Ordre d'affichage du sélecteur de modules. */
export const MODULE_ORDER = [
  MODULE_KEYS.SALES,
  MODULE_KEYS.PRESCRIPTIONS,
  MODULE_KEYS.INSURANCE,
  MODULE_KEYS.MANAGER,
  MODULE_KEYS.ADMIN,
]

/**
 * Module auquel appartient un chemin.
 * Les écrans de support (produits, clients, caisse, aide) sont rattachés
 * au module Vente ; l'administration reste isolée.
 */
export function getModuleForPath(pathname = '/') {
  if (pathname === '/manager' || pathname.startsWith('/manager/')) {
    return MODULE_KEYS.MANAGER
  }
  if (pathname === '/prescriptions' || pathname.startsWith('/prescriptions/')) {
    return MODULE_KEYS.PRESCRIPTIONS
  }
  if (pathname === '/insurance' || pathname.startsWith('/insurance/')) {
    return MODULE_KEYS.INSURANCE
  }
  if (
    pathname === '/admin' ||
    pathname.startsWith('/admin/') ||
    pathname === '/settings' ||
    pathname === '/reports'
  ) {
    return MODULE_KEYS.ADMIN
  }
  return MODULE_KEYS.SALES
}

export function getModule(key) {
  return MODULES[key] || MODULES[MODULE_KEYS.SALES]
}

/** Modules visibles pour un rôle. */
export function accessibleModules(role) {
  return MODULE_ORDER.map((key) => MODULES[key]).filter(
    (module) => module.roles.includes(role)
  )
}

/** Navigation filtrée par rôle pour un module donné. */
export function navigationForModule(key, role) {
  const module = getModule(key)
  return module.navigation.filter(
    (item) => !item.roles || item.roles.includes(role)
  )
}

export function canAccessModule(key, role) {
  const module = getModule(key)
  return Boolean(role && module.roles.includes(role))
}
