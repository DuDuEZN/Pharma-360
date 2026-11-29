import React from 'react'
import SearchSelect from './SearchSelect'

/**
 * ProductSearchSelect
 *
 * Sélecteur de produit recherche serveur. Conservé pour les écrans existants
 * (reporting, analytics) ; il repose désormais sur SearchSelect.
 */
export default function ProductSearchSelect({
  value = 'all',
  onChange,
  includeAll = true,
  allLabel = 'Tous les produits',
  emptyValue,
  fallbackOptions = [],
  ...props
}) {
  const resolvedEmpty = emptyValue ?? (includeAll ? 'all' : '')
  return (
    <SearchSelect
      {...props}
      endpoint="/products/search"
      queryParam="query"
      responseKey="products"
      minQueryLength={1}
      entityLabel="Produit"
      value={value ?? resolvedEmpty}
      emptyValue={resolvedEmpty}
      emptyLabel={allLabel}
      allowEmpty={includeAll}
      fallbackOptions={fallbackOptions}
      mapOption={(product) => ({
        value: product.id,
        label: product.name,
        hint: product.code || product.barcode,
      })}
      onChange={(next) => {
        onChange?.(
          next === resolvedEmpty || next === undefined || next === null
            ? resolvedEmpty
            : String(next)
        )
      }}
    />
  )
}
