/** Utilitaires pour les fichiers servis par l'API (scans d'ordonnances). */

export function scanUrl(path) {
  if (!path) return null
  const value = String(path)
  if (/^https?:\/\//i.test(value)) return value
  return `/${value.replace(/^\/+/, '')}`
}

export function scanFileName(path, fallback = 'ordonnance') {
  if (!path) return fallback
  return String(path).split(/[\\/]/).pop() || fallback
}

export function downloadScan(path, fallbackName = 'ordonnance') {
  const url = scanUrl(path)
  if (!url) return
  const link = document.createElement('a')
  link.href = url
  link.download = scanFileName(path, fallbackName)
  document.body.appendChild(link)
  link.click()
  link.remove()
}

export function isImageScan(path) {
  return /\.(png|jpe?g|webp)$/i.test(String(path || '').split('?')[0])
}
