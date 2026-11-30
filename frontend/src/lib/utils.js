import { clsx } from 'clsx'
import { twMerge } from 'tailwind-merge'

/**
 * Utility function to merge Tailwind CSS classes
 * @param {import('react').ClassValue[]} inputs - Class values to merge
 * @returns {string} Merged class string
 */
export function cn(...inputs) {
  return twMerge(clsx(inputs))
}

/**
 * Format currency in XOF (West African CFA Franc)
 */
export function formatCurrency(amount, currency = 'XOF') {
  return new Intl.NumberFormat('fr-FR', {
    style: 'currency',
    currency: currency,
    minimumFractionDigits: 0,
    maximumFractionDigits: 0
  }).format(amount)
}

/**
 * Parse date string to Date object.
 *
 * Une date sans heure (`YYYY-MM-DD`) est interprétée en heure locale :
 * `new Date('2026-11-30')` la traite en UTC et décale d'un jour en UTC-1/-2.
 */
export function parseDate(dateString) {
  if (!dateString) return null
  if (typeof dateString === 'string') {
    const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(dateString)
    if (match) {
      return new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3]))
    }
  }
  const date = new Date(dateString)
  return isNaN(date.getTime()) ? null : date
}

/**
 * Date (locale) -> YYYY-MM-DD pour les paramètres API.
 */
export function toDateParam(value) {
  if (!value) return ''
  if (typeof value === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(value)) return value
  const date = value instanceof Date ? value : new Date(value)
  if (isNaN(date.getTime())) return ''
  const year = date.getFullYear()
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  return `${year}-${month}-${day}`
}

/**
 * Format date for display
 */
export function formatDate(dateString, locale = 'fr-FR') {
  const date = parseDate(dateString)
  if (!date) return '—'
  return date.toLocaleDateString(locale, {
    year: 'numeric',
    month: 'long',
    day: 'numeric'
  })
}

/**
 * Format a date as day + short month (ex: "12 nov.")
 */
export function formatDateShort(dateString, locale = 'fr-FR') {
  const date = parseDate(dateString)
  if (!date) return '—'
  return date.toLocaleDateString(locale, {
    day: '2-digit',
    month: 'short'
  })
}

/**
 * Format a YYYY-MM-DD date as dd/mm without UTC shift.
 */
export function formatDayMonth(dateString, locale = 'fr-FR') {
  const date = parseDate(dateString)
  if (!date) return '—'
  return date.toLocaleDateString(locale, {
    day: '2-digit',
    month: '2-digit'
  })
}

/**
 * Format date with time
 */
export function formatDateTime(dateString, locale = 'fr-FR') {
  const date = parseDate(dateString)
  if (!date) return '—'
  return date.toLocaleString(locale, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit'
  })
}

/**
 * Truncate text with ellipsis
 */
export function truncate(text, maxLength) {
  if (!text) return ''
  if (text.length <= maxLength) return text
  return text.slice(0, maxLength) + '...'
}

/**
 * Generate unique ID
 */
export function generateId() {
  return Math.random().toString(36).substring(2, 9) + Date.now().toString(36)
}

/**
 * Debounce function for performance optimization
 */
export function debounce(func, wait) {
  let timeout
  return function executedFunction(...args) {
    const later = () => {
      clearTimeout(timeout)
      func(...args)
    }
    clearTimeout(timeout)
    timeout = setTimeout(later, wait)
  }
}

/**
 * Sleep function for async operations
 */
export function sleep(ms) {
  return new Promise(resolve => setTimeout(resolve, ms))
}

/**
 * Format percentage value for display
 * @param {number} value - The percentage value (e.g., 0.25 for 25% or 25 for 25%)
 * @param {number} [decimals=1] - Number of decimal places
 * @returns {string} Formatted percentage string
 */
export function formatPercentage(value, decimals = 1) {
  if (value === null || value === undefined) return '0%'
  const num = typeof value === 'number' ? value : parseFloat(value)
  const formatted = (num * 100).toFixed(decimals)
  return `${formatted}%`
}
