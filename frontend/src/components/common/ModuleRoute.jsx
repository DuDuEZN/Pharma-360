import React from 'react'
import { Navigate } from 'react-router-dom'
import { useAuth } from '../../hooks/useAuth'
import { canAccessModule } from '@/config/modules'

/**
 * Garde d'accès d'un module.
 *
 * L'authentification est déjà vérifiée par ProtectedRoute. Cette garde
 * empêche un rôle d'ouvrir un module auquel il n'a pas droit, même par URL.
 */
function ModuleRoute({ module: moduleKey, children }) {
  const { user } = useAuth()

  if (!canAccessModule(moduleKey, user?.role)) {
    return <Navigate to="/" replace />
  }

  return children
}

export default ModuleRoute
