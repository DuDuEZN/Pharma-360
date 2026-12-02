import React, { useEffect, useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { Search, X, Loader2 } from 'lucide-react'
import api from '@/lib/api'
import { cn } from '@/lib/utils'
import { Input } from '@/components/ui/input.jsx'

/**
 * SearchSelect
 *
 * Barre de recherche avec suggestions, destinée aux listes d'entités
 * (produits, fournisseurs, clients, commandes, assureurs…). Le filtrage est
 * fait côté serveur avec un debounce : aucune liste complète n'est chargée.
 *
 * Les listes de valeurs finies (statut, priorité, unité, mode de paiement…)
 * doivent rester des <Select>.
 */
export default function SearchSelect({
  value = '',
  onChange,
  endpoint,
  queryParam = 'query',
  responseKey,
  extraParams = {},
  limitParam = 'limit',
  limit = 20,
  labelKey = 'name',
  valueKey = 'id',
  optionHintKey,
  mapOption,
  fallbackOptions = [],
  placeholder = 'Rechercher...',
  className,
  emptyValue = '',
  emptyLabel = 'Tous',
  allowEmpty = true,
  minQueryLength = 0,
  clientOnly = false,
  entityLabel = 'Élément',
  ariaLabel,
  inputId,
  disabled = false,
  onSelectOption,
}) {
  const [query, setQuery] = useState('')
  const [results, setResults] = useState([])
  const [isOpen, setIsOpen] = useState(false)
  const [isLoading, setIsLoading] = useState(false)
  const [dropdownRect, setDropdownRect] = useState(null)
  const containerRef = useRef(null)
  const inputRef = useRef(null)
  const requestIdRef = useRef(0)
  // Les appelants passent souvent un objet littéral : on dépend de sa valeur,
  // pas de son identité, pour éviter une boucle de requêtes à chaque rendu.
  const extraParamsKey = JSON.stringify(extraParams || {})

  const normalize = React.useCallback(
    (item) => {
      if (!item) return null
      if (mapOption) return mapOption(item)
      return {
        value: item[valueKey],
        label: item[labelKey] ?? item.name ?? item.reference ?? '',
        hint: optionHintKey ? item[optionHintKey] : undefined,
      }
    },
    [mapOption, valueKey, labelKey, optionHintKey]
  )

  const fallback = useMemo(
    () => (fallbackOptions || []).map(normalize).filter(Boolean),
    [fallbackOptions, normalize]
  )

  const normalizedResults = useMemo(
    () => results.map(normalize).filter(Boolean),
    [results, normalize]
  )

  const selected = useMemo(() => {
    if (value === emptyValue || value === undefined || value === null || value === '') {
      return null
    }
    const match =
      normalizedResults.find((item) => String(item.value) === String(value)) ||
      fallback.find((item) => String(item.value) === String(value))
    return match || { value, label: `${entityLabel} #${value}` }
  }, [value, emptyValue, normalizedResults, fallback, entityLabel])

  // Fermeture au clic extérieur.
  useEffect(() => {
    const handleClickOutside = (event) => {
      const inContainer = containerRef.current?.contains(event.target)
      const inDropdown = event.target?.closest?.('[data-search-select-dropdown="true"]')
      if (!inContainer && !inDropdown) {
        setIsOpen(false)
        setQuery('')
      }
    }
    document.addEventListener('mousedown', handleClickOutside)
    return () => document.removeEventListener('mousedown', handleClickOutside)
  }, [])

  useEffect(() => {
    if (!isOpen) return undefined
    const updateRect = () => {
      const el = inputRef.current || containerRef.current
      if (!el) return
      const rect = el.getBoundingClientRect()
      setDropdownRect({
        top: rect.bottom + 4,
        left: rect.left,
        width: rect.width,
      })
    }
    updateRect()
    window.addEventListener('resize', updateRect)
    window.addEventListener('scroll', updateRect, true)
    return () => {
      window.removeEventListener('resize', updateRect)
      window.removeEventListener('scroll', updateRect, true)
    }
  }, [isOpen, query, normalizedResults.length, isLoading])

  // Filtrage local pour les petites listes déjà chargées (ex. commandes
  // en attente de livraison). On conserve les objets bruts : `normalize`
  // sera appliqué une seule fois, comme pour les résultats serveur.
  useEffect(() => {
    if (!clientOnly) return
    const text = query.trim().toLowerCase()
    const next = text
      ? (fallbackOptions || []).filter((item, index) => {
          const option = fallback[index]
          return `${option?.label || ''} ${option?.hint || ''}`
            .toLowerCase()
            .includes(text)
        })
      : fallbackOptions || []
    const signature = (list) =>
      list
        .map((item) => String(item?.id ?? item?.value ?? item?.reference ?? ''))
        .join('|')
    setResults((prev) => (signature(prev) === signature(next) ? prev : next))
  }, [clientOnly, query, fallbackOptions, fallback])

  // Recherche distante avec debounce. Une requête vide n'est envoyée que si
  // l'endpoint la accepte (minQueryLength = 0).
  useEffect(() => {
    if (!isOpen || disabled || clientOnly) return undefined
    const text = query.trim()
    if (text.length < minQueryLength) {
      setResults([])
      setIsLoading(false)
      return undefined
    }

    const requestId = requestIdRef.current + 1
    requestIdRef.current = requestId
    setIsLoading(true)

    const params = { ...JSON.parse(extraParamsKey), [queryParam]: text }
    if (limitParam) params[limitParam] = limit

    const timer = setTimeout(async () => {
      try {
        const response = await api.get(endpoint, { params })
        if (requestIdRef.current !== requestId) return
        const data = response.data
        const list = responseKey
          ? data?.[responseKey]
          : Array.isArray(data)
            ? data
            : data?.items || data?.results || []
        setResults(Array.isArray(list) ? list : [])
      } catch (error) {
        if (requestIdRef.current !== requestId) return
        setResults([])
      } finally {
        if (requestIdRef.current === requestId) setIsLoading(false)
      }
    }, 300)

    return () => clearTimeout(timer)
  }, [query, isOpen, disabled, clientOnly, minQueryLength, endpoint, queryParam, responseKey, limitParam, limit, extraParamsKey])

  const handleSelect = (option, rawItem) => {
    onChange?.(option.value)
    onSelectOption?.(option, rawItem)
    setIsOpen(false)
    setQuery('')
  }

  const handleClear = () => {
    onChange?.(emptyValue)
    setQuery('')
    setIsOpen(false)
  }

  const handleKeyDown = (event) => {
    if (event.key === 'Escape') {
      setIsOpen(false)
      setQuery('')
      return
    }
    if (event.key === 'Enter' && normalizedResults.length > 0) {
      event.preventDefault()
      handleSelect(normalizedResults[0], results[0])
    }
  }

  const options = [
    ...(allowEmpty && !query ? [{ value: emptyValue, label: emptyLabel }] : []),
    ...normalizedResults,
  ]

  return (
    <div ref={containerRef} className={cn('relative', className)}>
      <div className="relative">
        <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-gray-400" />
        <Input
          ref={inputRef}
          id={inputId}
          type="text"
          value={isOpen ? query : selected?.label || ''}
          placeholder={placeholder}
          disabled={disabled}
          onFocus={() => setIsOpen(true)}
          onChange={(event) => {
            setQuery(event.target.value)
            if (!isOpen) setIsOpen(true)
          }}
          onKeyDown={handleKeyDown}
          className="pl-9 pr-9"
          aria-label={ariaLabel || placeholder}
          autoComplete="off"
        />
        {isLoading ? (
          <Loader2 className="absolute right-3 top-1/2 h-4 w-4 -translate-y-1/2 animate-spin text-gray-400" />
        ) : (
          selected && !disabled && (
            <button
              type="button"
              onClick={handleClear}
              className="absolute right-2 top-1/2 -translate-y-1/2 rounded-full p-1 text-gray-400 hover:bg-gray-100 hover:text-gray-600 dark:hover:bg-white/10"
              title="Effacer la sélection"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          )
        )}
      </div>

      {isOpen &&
        dropdownRect &&
        createPortal(
          <div
            data-search-select-dropdown="true"
            style={{
              position: 'fixed',
              top: dropdownRect.top,
              left: dropdownRect.left,
              width: Math.max(dropdownRect.width, 256),
              zIndex: 1000,
            }}
            className="max-h-64 overflow-y-auto rounded-xl border border-black/10 bg-white py-1 shadow-lg dark:border-white/10 dark:bg-secondary-900"
          >
            {query.trim().length < minQueryLength ? (
              <p className="px-3 py-2 text-sm text-gray-500">
                Saisissez au moins {minQueryLength} caractère{minQueryLength > 1 ? 's' : ''}
              </p>
            ) : options.length === 0 && !isLoading ? (
              <p className="px-3 py-2 text-sm text-gray-500">Aucun résultat</p>
            ) : (
              options.map((option, index) => {
                const isSelected = String(option.value) === String(value)
                const rawItem = results.find(
                  (item) => String(normalize(item)?.value) === String(option.value)
                )
                return (
                  <button
                    key={`${option.value}-${index}`}
                    type="button"
                    onClick={() => handleSelect(option, rawItem)}
                    className={cn(
                      'flex w-full items-center justify-between gap-3 px-3 py-2 text-left text-sm transition-colors',
                      'hover:bg-gray-100 dark:hover:bg-white/10',
                      isSelected &&
                        'bg-primary-50 font-medium text-primary-700 dark:bg-primary-500/10 dark:text-primary-300'
                    )}
                  >
                    <span className="truncate">{option.label}</span>
                    {option.hint && (
                      <span className="shrink-0 font-mono text-xs text-gray-400">
                        {option.hint}
                      </span>
                    )}
                  </button>
                )
              })
            )}
          </div>,
          document.body
        )}
    </div>
  )
}
