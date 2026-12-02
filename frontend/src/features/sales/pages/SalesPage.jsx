import React, { useState, useEffect, useCallback, useMemo } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import {
  ShoppingCart,
  Search,
  Barcode,
  Trash2,
  Check,
  Package,
  ArrowRight,
  Minus,
  Plus as PlusIcon,
  UserRound,
  UserPlus,
  X,
  Percent,
  Receipt,
  Camera,
  FileText,
} from 'lucide-react'
import { useAuth } from '@/hooks/useAuth'
import { useCart, getItemUnitPrice } from '@/providers/CartProvider'
import { useBarcodeScanner } from '@/hooks/useBarcodeScanner'
import { useDisclosure } from '@/hooks/useDisclosure'
import api from '@/lib/api'
import salesApi from '../api'
import { useToast } from '@/components/common/Toast'
import { SearchSelect } from '@/components/common'
import { Card, CardHeader, CardTitle, CardDescription, CardContent, CardFooter } from '@/components/ui/card.jsx'
import { Button } from '@/components/ui/button.jsx'
import { Input } from '@/components/ui/input.jsx'
import { Label } from '@/components/ui/label.jsx'
import { Badge } from '@/components/ui/badge.jsx'
import { Modal, ModalHeader, ModalBody, ModalFooter } from '@/components/ui/Modal'
import { Table, TableBody, TableRow, TableCell } from '@/components/ui/table.jsx'
import { Select, SelectTrigger, SelectValue, SelectContent, SelectItem } from '@/components/ui/select.jsx'
import { Skeleton } from '@/components/ui/Skeleton'
import { Separator } from '@/components/ui/Separator'
import BulkLabelSheet from '../components/BulkLabelSheet'
import { cn, formatCurrency, formatDate } from '@/lib/utils'

/**
 * Sales Page for Pharma 360
 * Point of sale interface with barcode scanning and FEFO selection.
 *
 * - Client anonyme par défaut, ou client enregistré recherché/ajouté.
 * - Ajout de produits par recherche ou scan (aucune liste complète affichée).
 * - Panier avec remise (% ou montant fixe) et bouton « Vider ».
 */
const normalizeAutocomplete = (items) =>
  (items || [])
    .map((item) =>
      typeof item === 'string'
        ? { value: item, registration: null, prescriber_name: null }
        : {
            value: String(item?.value || ''),
            registration: item?.registration ? String(item.registration) : null,
            prescriber_name: item?.prescriber_name ? String(item.prescriber_name) : null,
          }
    )
    .filter((item) => item.value)

function SalesPage() {
  const { user } = useAuth()
  const { addToast } = useToast()
  const navigate = useNavigate()

  const {
    items: cartItems,
    addItem,
    removeItem,
    updateItemQuantity,
    clearCart,
    cartTotal,
    cartCount,
  } = useCart()

  const { scanBarcode, isScanning } = useBarcodeScanner()

  const [products, setProducts] = useState([])
  const [searchQuery, setSearchQuery] = useState('')
  const [barcode, setBarcode] = useState('')
  const [isLoading, setIsLoading] = useState(false)
  const [selectedProduct, setSelectedProduct] = useState(null)
  const [selectedBatch, setSelectedBatch] = useState(null)
  const [isLoadingBatches, setIsLoadingBatches] = useState(false)
  const [quantity, setQuantity] = useState(1)
  const [saleUnit, setSaleUnit] = useState('box')
  const [bulkLabels, setBulkLabels] = useState([])
  const [pendingSaleId, setPendingSaleId] = useState(null)
  const [isSubmitting, setIsSubmitting] = useState(false)

  // Client
  const [customerQuery, setCustomerQuery] = useState('')
  const [customerResults, setCustomerResults] = useState([])
  const [isSearchingCustomers, setIsSearchingCustomers] = useState(false)
  const [selectedCustomer, setSelectedCustomer] = useState(null)
  // Type de vente
  const [saleType, setSaleType] = useState('simple') // simple | ordonnance | assurance
  const [prescriptionForm, setPrescriptionForm] = useState({
    prescriber_name: '',
    prescriber_registration: '',
    health_structure: '',
    patient_name: '',
    patient_phone: '',
  })
  const [insuredClients, setInsuredClients] = useState([])
  const [selectedInsured, setSelectedInsured] = useState(null)
  const [prescriberSuggestions, setPrescriberSuggestions] = useState([])
  const [structureSuggestions, setStructureSuggestions] = useState([])
  const [patientQuery, setPatientQuery] = useState('')
  const [patientResults, setPatientResults] = useState([])
  const [scanFile, setScanFile] = useState(null)
  const [scanPreview, setScanPreview] = useState('')
  const [selectedPatientClient, setSelectedPatientClient] = useState(null)
  // Précommande
  const [allowPreorder, setAllowPreorder] = useState(false)
  const [asPreorder, setAsPreorder] = useState(false)
  const [quote, setQuote] = useState(null)
  const [isQuoting, setIsQuoting] = useState(false)
  const [isCredit, setIsCredit] = useState(false)
  const [preorderName, setPreorderName] = useState('')
  const [preorderPhone, setPreorderPhone] = useState('')
  const [newCustomer, setNewCustomer] = useState({ name: '', phone: '', email: '' })
  const [isSavingCustomer, setIsSavingCustomer] = useState(false)

  // Remise
  const [discountType, setDiscountType] = useState('percentage')
  const [discountValue, setDiscountValue] = useState('')

  const {
    isOpen: isProductModalOpen,
    onOpen: openProductModal,
    onClose: closeProductModal,
  } = useDisclosure()

  const {
    isOpen: isConfirmOpen,
    onOpen: openConfirm,
    onClose: closeConfirm,
  } = useDisclosure()

  const {
    isOpen: isCustomerModalOpen,
    onOpen: openCustomerModal,
    onClose: closeCustomerModal,
  } = useDisclosure()

  // --- Chargement des clients assurés (pour la vente sous assurance) ---
  useEffect(() => {
    const loadInsured = async () => {
      try {
        const res = await api.get('/insurance/clients')
        setInsuredClients(res.data || [])
      } catch (e) {
        setInsuredClients([])
      }
    }
    loadInsured()
  }, [])

  // --- Auto-complétion prescripteur / structure (ventes sous ordonnance) ---
  useEffect(() => {
    if (saleType === 'simple') return undefined
    let cancelled = false
    const timer = setTimeout(async () => {
      try {
        const registration = prescriptionForm.prescriber_registration.trim()
        const [byPrescriber, byStructure] = await Promise.all([
          api.get('/prescriptions/autocomplete', {
            params: {
              field: registration ? 'registration' : 'prescriber',
              q: registration || prescriptionForm.prescriber_name.trim(),
              limit: 6,
            },
          }),
          api.get('/prescriptions/autocomplete', {
            params: {
              field: 'structure',
              q: prescriptionForm.health_structure.trim(),
              limit: 6,
            },
          }),
        ])
        if (!cancelled) {
          setPrescriberSuggestions(normalizeAutocomplete(byPrescriber.data?.items))
          setStructureSuggestions(normalizeAutocomplete(byStructure.data?.items))
        }
      } catch (e) {
        if (!cancelled) {
          setPrescriberSuggestions([])
          setStructureSuggestions([])
        }
      }
    }, 250)
    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [
    saleType,
    prescriptionForm.prescriber_name,
    prescriptionForm.prescriber_registration,
    prescriptionForm.health_structure,
  ])

  // --- Recherche du patient (client déjà enregistré) ---------------------
  useEffect(() => {
    const trimmed = patientQuery.trim()
    if (saleType === 'simple' || !trimmed) {
      setPatientResults([])
      return undefined
    }
    let cancelled = false
    const timer = setTimeout(async () => {
      try {
        const response = await api.get('/customers/', {
          params: { name: trimmed, limit: 6 },
        })
        if (!cancelled) {
          const data = response.data
          setPatientResults(Array.isArray(data) ? data : data?.customers || [])
        }
      } catch (e) {
        if (!cancelled) setPatientResults([])
      }
    }, 300)
    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [patientQuery, saleType])

  useEffect(() => () => {
    if (scanPreview) URL.revokeObjectURL(scanPreview)
  }, [scanPreview])

  const handleScanFileChange = (event) => {
    const file = event.target.files?.[0] || null
    setScanFile(file)
    setScanPreview(file ? URL.createObjectURL(file) : '')
  }

  const fetchProducts = useCallback(async (query = '') => {
    const trimmed = query.trim()
    if (!trimmed) {
      setProducts([])
      return
    }
    setIsLoading(true)
    try {
      const response = await api.get('/products/', {
        params: {
          search: trimmed,
          page_size: 12,
        },
      })
      setProducts(response.data.products || [])
    } catch (error) {
      addToast({
        type: 'error',
        title: 'Erreur',
        message: 'Impossible de charger les produits',
      })
    } finally {
      setIsLoading(false)
    }
  }, [addToast])

  useEffect(() => {
    const timer = setTimeout(() => fetchProducts(searchQuery), 300)
    return () => clearTimeout(timer)
  }, [searchQuery, fetchProducts])

  // --- Recherche clients --------------------------------------------------
  useEffect(() => {
    const trimmed = customerQuery.trim()
    if (!trimmed) {
      setCustomerResults([])
      return
    }
    let cancelled = false
    const timer = setTimeout(async () => {
      setIsSearchingCustomers(true)
      try {
        const response = await api.get('/customers/', {
          params: { name: trimmed, limit: 8 },
        })
        if (!cancelled) {
          const data = response.data
          setCustomerResults(Array.isArray(data) ? data : data?.customers || [])
        }
      } catch (error) {
        if (!cancelled) setCustomerResults([])
      } finally {
        if (!cancelled) setIsSearchingCustomers(false)
      }
    }, 300)
    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [customerQuery])

  const handleSelectCustomer = (customer) => {
    setSelectedCustomer(customer)
    setCustomerQuery('')
    setCustomerResults([])
  }

  const handleClearCustomer = () => {
    setSelectedCustomer(null)
    setCustomerQuery('')
    setCustomerResults([])
  }

  const handleCreateCustomer = async (e) => {
    e.preventDefault()
    if (!newCustomer.name.trim()) return
    setIsSavingCustomer(true)
    try {
      const response = await api.post('/customers/', {
        name: newCustomer.name.trim(),
        phone: newCustomer.phone.trim() || null,
        email: newCustomer.email.trim() || null,
      })
      setSelectedCustomer(response.data)
      setNewCustomer({ name: '', phone: '', email: '' })
      closeCustomerModal()
      addToast({
        type: 'success',
        title: 'Client enregistré',
        message: `${response.data.name} a été ajouté et sélectionné`,
      })
    } catch (error) {
      addToast({
        type: 'error',
        title: 'Erreur',
        message: 'Impossible d\'enregistrer le client',
      })
    } finally {
      setIsSavingCustomer(false)
    }
  }

  // --- Lots / FEFO --------------------------------------------------------
  const openProduct = useCallback(async (product) => {
    if (!product?.id) return

    setSelectedProduct(product)
    setSelectedBatch(null)
    setQuantity(1)
    setSaleUnit('box')
    setIsLoadingBatches(true)
    openProductModal()

    try {
      const response = await api.get(`/products/${product.id}`)
      const detail = response.data

      setSelectedProduct(detail)

      const availableBatches = (detail.batches || []).filter(
        (batch) => batch.is_available !== false
      )
      const fefoOf = (list) =>
        [...list].sort(
          (a, b) => new Date(a.expiry_date) - new Date(b.expiry_date)
        )[0] || null

      let fefoBatch = fefoOf(
        availableBatches.filter((batch) => Number(batch.quantity) > 0)
      )

      if (!fefoBatch && detail.is_bulk) {
        fefoBatch = fefoOf(
          availableBatches.filter(
            (batch) => Number(batch.bulk_quantity || 0) > 0
          )
        )
        if (fefoBatch) setSaleUnit('bulk')
      }

      setSelectedBatch(fefoBatch)
    } catch (error) {
      addToast({
        type: 'error',
        title: 'Erreur',
        message: 'Impossible de charger les lots de ce produit',
      })
    } finally {
      setIsLoadingBatches(false)
    }
  }, [openProductModal, addToast])

  const handleBarcodeScan = useCallback(async (scannedBarcode) => {
    if (!scannedBarcode.trim()) return

    const result = await scanBarcode(scannedBarcode.trim())

    if (result?.product) {
      if (result.batch) {
        addItem(result.product, result.batch, 1)
        addToast({
          type: 'success',
          title: 'Produit ajouté',
          message: `${result.product.name} - Lot ${result.batch.batch_number}${
            result.batch.location ? ` - Rayon ${result.batch.location}` : ''
          }`,
        })
      } else {
        await openProduct(result.product)
      }
    }

    setBarcode('')
    setSearchQuery('')
  }, [scanBarcode, addItem, addToast, openProduct])

  const handleBarcodeInput = (e) => {
    if (e.key === 'Enter' && barcode.trim()) {
      handleBarcodeScan(barcode.trim())
    }
  }

  const handleSelectBatch = (batch) => {
    if (
      selectedProduct &&
      saleUnit === 'box' &&
      Number(batch.quantity || 0) === 0 &&
      Number(batch.bulk_quantity || 0) > 0
    ) {
      setSaleUnit('bulk')
    }
    setSelectedBatch(batch)
  }

  const getUnitsPerBox = (product) => {
    const units = Number(product?.units_per_box || 1)
    return units > 0 ? units : 1
  }

  const getSaleUnitPrice = (product, batch, unit = saleUnit) => {
    if (unit === 'bulk') {
      const bulkPrice = Number(product?.bulk_price || 0)
      if (bulkPrice > 0) return bulkPrice
      return Number(product?.price || 0) / getUnitsPerBox(product)
    }
    // Sans lot sélectionné (précommande), on reprend le prix du dernier lot
    // connu du produit : c'est celui appliqué quand il est en stock.
    const pricedBatch = batch || (Array.isArray(product?.batches)
      ? product.batches
          .filter((b) => Number(b.selling_price) > 0)
          .sort((a, b) => Number(b.id || 0) - Number(a.id || 0))[0]
      : null)
    const batchPrice = Number(pricedBatch?.selling_price ?? 0)
    if (batchPrice > 0) return batchPrice
    return Number(product?.price || 0)
  }

  const getMaxQuantity = (product, batch, unit = saleUnit) => {
    if (!batch) return 0
    if (unit === 'bulk') {
      return Number(batch.bulk_quantity || 0) +
        Number(batch.quantity || 0) * getUnitsPerBox(product)
    }
    return Number(batch.quantity || 0)
  }

  const handleSaleUnitChange = (unit) => {
    setSaleUnit(unit)
    setQuantity(1)
    if (selectedProduct && selectedBatch) {
      if (getMaxQuantity(selectedProduct, selectedBatch, unit) <= 0) {
        setSelectedBatch(null)
      }
    }
  }

  const handleAddToCart = () => {
    if (!selectedProduct) return

    if (!selectedBatch && !asPreorder) {
      addToast({
        type: 'warning',
        title: 'Aucun lot disponible',
        message: 'Sélectionnez un lot ou cochez « Précommander »',
      })
      return
    }

    const maxQuantity = selectedBatch
      ? getMaxQuantity(selectedProduct, selectedBatch, saleUnit)
      : 0
    // Prix de vente du produit en stock : la ligne précommandée utilise
    // exactement le même tarif que la ligne disponible immédiatement.
    const stockUnitPrice = getSaleUnitPrice(selectedProduct, selectedBatch, saleUnit)

    if (asPreorder) {
      // Deux lignes : disponible en stock immédiat + manquant à précommander.
      if (quantity > maxQuantity && maxQuantity > 0) {
        addItem(selectedProduct, selectedBatch, maxQuantity, saleUnit, false)
        addItem(selectedProduct, null, quantity - maxQuantity, saleUnit, true, stockUnitPrice)
        addToast({
          type: 'warning',
          title: 'Précommande ajoutée',
          message: `${maxQuantity} en stock · ${quantity - maxQuantity} à précommander`,
        })
      } else {
        addItem(selectedProduct, null, quantity, saleUnit, true, stockUnitPrice)
        addToast({
          type: 'info',
          title: 'Précommande ajoutée',
          message: `${selectedProduct.name} x${quantity} — sans décrémentation du stock`,
        })
      }
    } else if (quantity > maxQuantity) {
      if (canPreorder) {
        const available = Math.max(0, maxQuantity)
        if (available > 0) {
          addItem(selectedProduct, selectedBatch, available, saleUnit, false)
        }
        addItem(selectedProduct, null, quantity - available, saleUnit, true, stockUnitPrice)
        addToast({
          type: 'warning',
          title: 'Précommande automatique',
          message: `${available} en stock · ${quantity - available} à précommander`,
        })
      } else {
        addToast({
          type: 'warning',
          title: 'Stock insuffisant',
          message: saleUnit === 'bulk'
            ? `Il reste ${maxQuantity} unité(s) de vrac disponible(s)`
            : `Il reste ${maxQuantity} unité(s) dans ce lot`,
        })
        return
      }
    } else {
      addItem(selectedProduct, selectedBatch, quantity, saleUnit, false)
      addToast({
        type: 'success',
        title: 'Produit ajouté',
        message: `${selectedProduct.name} x${quantity}${
          saleUnit === 'bulk' ? ' (vrac)' : ''
        }`,
      })
    }
    closeProductModal()
    setQuantity(1)
    setSelectedBatch(null)
    setSelectedProduct(null)
    setSaleUnit('box')
    setAsPreorder(false)
    setSearchQuery('')
  }

  const handleUpdateQuantity = (productId, batchId, unit, delta, isPreorder = false) => {
    const currentItem = cartItems.find(
      (item) =>
        item.product.id === productId &&
        Boolean(item.isPreorder) === Boolean(isPreorder) &&
        item.batch?.id === batchId &&
        (item.saleUnit || 'box') === unit
    )
    if (!currentItem) return

    const newQuantity = currentItem.quantity + delta
    if (newQuantity > 0) {
      updateItemQuantity(productId, batchId, unit, newQuantity)
    } else {
      removeItem(productId, batchId, unit)
    }
  }

  const handleClearCart = () => {
    clearCart()
    setDiscountValue('')
    setDiscountType('percentage')
    addToast({
      type: 'info',
      title: 'Panier vidé',
      message: 'Tous les articles ont été retirés du panier',
    })
  }

  // --- Remise -------------------------------------------------------------
  const discountAmount = useMemo(() => {
    const value = parseFloat(discountValue) || 0
    if (value <= 0) return 0
    if (discountType === 'percentage') {
      const percent = Math.min(value, 100)
      return Math.round(cartTotal * percent) / 100
    }
    return Math.min(value, cartTotal)
  }, [cartTotal, discountValue, discountType])

  const netTotal = Math.max(0, cartTotal - discountAmount)

  // TVA calculée par produit (taux propre à chaque produit, exonérations
  // possibles), puis proratisée sur le net après remise.
  const taxAmount = useMemo(() => {
    const grossTotal = cartItems.reduce(
      (sum, item) => sum + getItemUnitPrice(item) * item.quantity,
      0
    )
    if (grossTotal <= 0) return 0
    const grossTax = cartItems.reduce((sum, item) => {
      const product = item.product || {}
      if (product.apply_tax === false) return sum
      const rate = Number(product.tax_rate ?? 18)
      if (!Number.isFinite(rate) || rate <= 0) return sum
      return sum + getItemUnitPrice(item) * item.quantity * (rate / 100)
    }, 0)
    const ratio = Math.max(0, Math.min(1, netTotal / grossTotal))
    return Math.round(grossTax * ratio * 100) / 100
  }, [cartItems, netTotal])

  const grandTotal = Math.max(0, netTotal + taxAmount)

  // Le devis serveur est la source de vérité pour la part assurance : taux
  // du client assuré et catégories couvertes uniquement. Le calcul local
  // ci-dessus reste utilisé pour la vente simple (aucun appel réseau).
  useEffect(() => {
    if (saleType !== 'assurance') {
      setQuote(null)
      return undefined
    }
    if (cartItems.length === 0) {
      setQuote(null)
      return undefined
    }
    let cancelled = false
    const timer = setTimeout(async () => {
      setIsQuoting(true)
      try {
        const payload = {
          customer_id: selectedInsured?.id || null,
          insurance_structure_id: selectedInsured?.insurance_structure_id
            ? Number(selectedInsured.insurance_structure_id)
            : null,
          is_insurance_sale: true,
          insurance_rate: Number(selectedInsured?.coverage_rate || 0),
          discount: discountAmount,
          items: cartItems.map((item) => ({
            product_id: item.product.id,
            quantity: item.quantity,
            unit_price: getItemUnitPrice(item),
            sale_unit: item.saleUnit === 'bulk' ? 'bulk' : 'box',
            is_preorder: Boolean(item.isPreorder),
          })),
        }
        const response = await salesApi.quote(payload)
        if (!cancelled) setQuote(response.data || null)
      } catch (error) {
        if (!cancelled) setQuote(null)
      } finally {
        if (!cancelled) setIsQuoting(false)
      }
    }, 250)
    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [saleType, selectedInsured, cartItems, discountAmount])

  const insuranceGrandTotal = quote ? Number(quote.total || 0) : grandTotal
  const insuranceAmount = quote ? Number(quote.insurance_amount || 0) : 0
  const patientAmount = quote ? Number(quote.patient_amount || 0) : insuranceGrandTotal
  const uncoveredLines = quote
    ? (quote.lines || []).filter((line) => line.category_covered === false)
    : []

  const canPreorder = ['admin', 'manager'].includes(user?.role)

  const handleSendToCashier = async () => {
    if (saleType !== 'simple') {
      if (!prescriptionForm.prescriber_name.trim() || !prescriptionForm.prescriber_registration.trim() || !prescriptionForm.health_structure.trim() || !prescriptionForm.patient_name.trim()) {
        addToast({ type: 'error', title: 'Ordonnance incomplète', message: 'Prescripteur, numéro d\'enregistrement, structure sanitaire et patient sont obligatoires.' })
        return
      }
    }
    if (saleType === 'assurance' && !selectedInsured) {
      addToast({ type: 'error', title: 'Client assuré requis', message: 'Sélectionnez un client assuré pour une vente sous assurance.' })
      return
    }
    if (cartItems.length === 0) {
      addToast({
        type: 'warning',
        title: 'Panier vide',
        message: 'Ajoutez des produits avant d\'envoyer à la caisse',
      })
      return
    }

    if (!user?.id) {
      addToast({
        type: 'error',
        title: 'Session expirée',
        message: 'Reconnectez-vous pour envoyer la vente à la caisse',
      })
      return
    }

    if (cartItems.some((item) => !item.isPreorder && !item.batch?.id)) {
      addToast({
        type: 'error',
        title: 'Lot manquant',
        message: 'Chaque produit en stock doit être associé à un lot',
      })
      return
    }

    const hasPreorder =
      allowPreorder || cartItems.some((item) => item.isPreorder)
    if (hasPreorder) {
      if (!canPreorder) {
        addToast({
          type: 'error',
          title: 'Précommande refusée',
          message: 'La précommande est réservée au gestionnaire',
        })
        return
      }
      const effectiveCustomer = saleType === 'assurance' ? selectedInsured : selectedCustomer
      const name = (preorderName || effectiveCustomer?.name || '').trim()
      const phone = (preorderPhone || effectiveCustomer?.phone || '').trim()
      if (!name || !phone) {
        addToast({
          type: 'error',
          title: 'Coordonnées requises',
          message: 'Le nom et le téléphone du client sont obligatoires pour une précommande',
        })
        return
      }
    }

    // Le scan est envoyé séparément puis référencé sur l'ordonnance.
    let scanPath = null
    if (scanFile && saleType !== 'simple') {
      setIsSubmitting(true)
      try {
        const formData = new FormData()
        formData.append('file', scanFile)
        const uploaded = await api.post('/sales/prescription-scans', formData, {
          headers: { 'Content-Type': 'multipart/form-data' },
        })
        scanPath = uploaded.data?.path || null
      } catch (error) {
        addToast({
          type: 'error',
          title: 'Scan non envoyé',
          message: error.response?.data?.detail || 'Impossible de joindre le scan de l\'ordonnance',
        })
        setIsSubmitting(false)
        return
      } finally {
        setIsSubmitting(false)
      }
    }

    const effectiveCustomer = saleType === 'assurance' ? selectedInsured : selectedCustomer
    const saleData = {
      user_id: user.id,
      customer_id: effectiveCustomer?.id ?? null,
      status: 'pending',
      subtotal: cartTotal,
      tax_amount: taxAmount,
      discount: discountAmount,
      total: grandTotal,
      notes: effectiveCustomer
        ? `Client : ${effectiveCustomer.name}${effectiveCustomer.phone ? ` (${effectiveCustomer.phone})` : ''}`
        : 'Client anonyme',
      insurance_structure_id: saleType === 'assurance' && selectedInsured?.insurance_structure_id
        ? Number(selectedInsured.insurance_structure_id)
        : null,
      insurance_client_id: null,
      is_insurance_sale: saleType === 'assurance',
      insurance_rate: saleType === 'assurance' && selectedInsured
        ? Number(selectedInsured.coverage_rate || 0)
        : 0,
      allow_preorder: allowPreorder,
      is_credit: isCredit,
      preorder_customer_name: preorderName || effectiveCustomer?.name || '',
      preorder_customer_phone: preorderPhone || effectiveCustomer?.phone || '',
      prescription: saleType !== 'simple'
        ? {
            prescription_type: saleType === 'assurance' ? 'ASSURANCE' : 'SIMPLE',
            prescriber_name: prescriptionForm.prescriber_name.trim(),
            prescriber_registration: prescriptionForm.prescriber_registration.trim(),
            health_structure: prescriptionForm.health_structure.trim(),
            patient_name: prescriptionForm.patient_name.trim(),
            patient_client_id: selectedPatientClient?.id || null,
            patient_phone: prescriptionForm.patient_phone?.trim() || null,
            scan_path: scanPath,
          }
        : null,
      items: cartItems.map((item) => ({
        product_id: item.product.id,
        batch_id: item.isPreorder ? null : item.batch?.id,
        quantity: item.quantity,
        unit_price: getItemUnitPrice(item),
        sale_unit: item.saleUnit === 'bulk' ? 'bulk' : 'box',
        is_preorder: Boolean(item.isPreorder),
      })),
    }

    setIsSubmitting(true)
    try {
      const response = await salesApi.createSale(saleData)
      const payload = response.data || {}

      if (payload.success === false) {
        addToast({
          type: 'error',
          title: 'Vente refusée',
          message: (payload.errors || []).join(' · ') || 'La vente n\'a pas pu être créée',
        })
        return
      }

      const warnings = [
        ...(payload.warnings || []),
        ...uncoveredLines.map(
          (line) =>
            `${line.product_name} : catégorie ${line.category_name || 'non couverte'} non prise en charge par l'assuré`
        ),
      ]
      if (warnings.length > 0) {
        addToast({
          type: 'warning',
          title: 'Points d\'attention',
          message: warnings.join(' · '),
        })
      }

      clearCart()
      setDiscountValue('')
      setDiscountType('percentage')
      setSelectedCustomer(null)

      const labels = payload.bulk_labels || []
      if (labels.length > 0) {
        addToast({
          type: 'success',
          title: 'Vente préparée',
          message:
            `Les produits ont été envoyés à la caisse. ` +
            `${payload.reconditioned_boxes || 0} boîte(s) reconditionnée(s) : ` +
            `impression des étiquettes de vrac.`,
        })
        setBulkLabels(labels)
        setPendingSaleId(payload.sale_id)
        return
      }

      addToast({
        type: 'success',
        title: 'Vente préparée',
        message: 'Les produits ont été envoyés à la caisse',
      })

      navigate('/cashier', {
        state: { saleId: payload.sale_id },
      })
    } catch (error) {
      const detail = error.response?.data?.detail
      addToast({
        type: 'error',
        title: 'Erreur',
        message: typeof detail === 'string' ? detail : 'Impossible de préparer la vente',
      })
    } finally {
      setIsSubmitting(false)
      closeConfirm()
    }
  }

  const hasSearchQuery = Boolean(searchQuery.trim())

  return (
    <div className="space-y-6">
      {/* Header */}
      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <CardTitle className="flex items-center gap-2">
                <ShoppingCart className="h-5 w-5 text-primary-600" />
                Vente
              </CardTitle>
              <CardDescription>
                Choisissez le type de vente, le client si nécessaire, ajoutez les produits puis envoyez à la caisse.
              </CardDescription>
            </div>
            <Button variant="outline" asChild>
              <Link to="/sales/history">
                <FileText className="mr-2 h-4 w-4" />
                Historique des ventes
              </Link>
            </Button>
          </div>
        </CardHeader>
      </Card>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        {/* Colonne gauche : client + ajout produit */}
        <div className="space-y-6 lg:col-span-2">
          {/* Type de vente */}
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Receipt className="h-5 w-5 text-primary-600" />
                Type de vente
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-3">
              <Select value={saleType} onValueChange={setSaleType}>
                <SelectTrigger><SelectValue placeholder="Type de vente" /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="simple">Vente simple</SelectItem>
                  <SelectItem value="ordonnance">Vente sous ordonnance</SelectItem>
                  <SelectItem value="assurance">Vente sous assurance</SelectItem>
                </SelectContent>
              </Select>
              {saleType !== 'simple' && (
                <div className="space-y-3">
                  <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                    <div className="space-y-1">
                      <Label>Prescripteur</Label>
                      <Input
                        list="prescriber-suggestions"
                        placeholder="Nom du prescripteur"
                        value={prescriptionForm.prescriber_name}
                        onChange={(e) => {
                          const value = e.target.value
                          const match = prescriberSuggestions.find(
                            (item) =>
                              item.value === value ||
                              item.prescriber_name === value
                          )
                          setPrescriptionForm((form) => ({
                            ...form,
                            prescriber_name: value,
                            prescriber_registration:
                              match?.registration || form.prescriber_registration,
                          }))
                        }}
                      />
                      <datalist id="prescriber-suggestions">
                        {prescriberSuggestions.map((item, index) => (
                          <option
                            key={`${item.value}-${item.registration || index}`}
                            value={item.value}
                            label={item.registration ? `N° ${item.registration}` : undefined}
                          />
                        ))}
                      </datalist>
                    </div>
                    <div className="space-y-1">
                      <Label>Numéro d'enregistrement</Label>
                      <Input
                        list="registration-suggestions"
                        placeholder="N° unique"
                        value={prescriptionForm.prescriber_registration}
                        onChange={(e) => {
                          const value = e.target.value
                          const match = prescriberSuggestions.find(
                            (item) =>
                              item.value === value ||
                              item.registration === value
                          )
                          setPrescriptionForm((form) => ({
                            ...form,
                            prescriber_registration: value,
                            prescriber_name:
                              match?.prescriber_name || form.prescriber_name,
                          }))
                        }}
                      />
                      <datalist id="registration-suggestions">
                        {prescriberSuggestions.map((item, index) => (
                          <option
                            key={`${item.value}-${item.registration || index}`}
                            value={item.registration || item.value}
                            label={item.prescriber_name || undefined}
                          />
                        ))}
                      </datalist>
                    </div>
                    <div className="space-y-1 md:col-span-2">
                      <Label>Structure sanitaire</Label>
                      <Input
                        list="structure-suggestions"
                        placeholder="Hôpital, clinique, centre de santé, cabinet"
                        value={prescriptionForm.health_structure}
                        onChange={(e) => setPrescriptionForm({ ...prescriptionForm, health_structure: e.target.value })}
                      />
                      <datalist id="structure-suggestions">
                        {structureSuggestions.map((item, index) => (
                          <option key={`${item.value}-${index}`} value={item.value} />
                        ))}
                      </datalist>
                    </div>
                    <div className="space-y-1 md:col-span-2">
                      <Label>Patient</Label>
                      <Input
                        placeholder="Rechercher un client ou saisir un nouveau patient"
                        value={patientQuery}
                        onChange={(e) => {
                          const value = e.target.value
                          setPatientQuery(value)
                          if (!selectedPatientClient) {
                            setPrescriptionForm((prev) => ({ ...prev, patient_name: value }))
                          }
                        }}
                      />
                      {patientResults.length > 0 && !selectedPatientClient && (
                        <div className="max-h-32 overflow-auto rounded-xl border border-black/10 bg-white p-1 text-sm dark:border-white/15 dark:bg-secondary-900">
                          {patientResults.map((client) => (
                            <button
                              key={client.id}
                              type="button"
                              className="block w-full rounded-lg px-3 py-2 text-left hover:bg-primary-500/10"
                              onClick={() => {
                                setSelectedPatientClient(client)
                                setPrescriptionForm((prev) => ({ ...prev, patient_name: client.name }))
                                setPatientQuery(client.name)
                                setPatientResults([])
                              }}
                            >
                              {client.name} {client.phone ? `· ${client.phone}` : ''}
                            </button>
                          ))}
                        </div>
                      )}
                      {selectedPatientClient && (
                        <button
                          type="button"
                          className="text-xs text-primary-600 underline"
                          onClick={() => {
                            setSelectedPatientClient(null)
                            setPatientQuery('')
                            setPrescriptionForm((prev) => ({ ...prev, patient_name: '' }))
                          }}
                        >
                          Changer de patient
                        </button>
                      )}
                    </div>
                    <div className="space-y-1 md:col-span-2">
                      <Label>Téléphone du patient (nouveau patient)</Label>
                      <Input
                        placeholder="Facultatif pour un patient déjà enregistré"
                        value={prescriptionForm.patient_phone || ''}
                        onChange={(e) => setPrescriptionForm((prev) => ({ ...prev, patient_phone: e.target.value }))}
                      />
                    </div>
                  </div>
                  <div className="space-y-1">
                    <Label>Photo / scan de l'ordonnance</Label>
                    <Input
                      type="file"
                      accept="image/*,.pdf"
                      capture="environment"
                      onChange={handleScanFileChange}
                    />
                    {scanPreview && (
                      <img
                        src={scanPreview}
                        alt="Aperçu du scan de l'ordonnance"
                        className="h-32 w-auto rounded-lg border border-black/10 object-contain"
                      />
                    )}
                  </div>
                </div>
              )}
              {saleType === 'assurance' && (
                <div className="space-y-2">
                  <div className="flex items-center justify-between">
                    <Label>Client assuré</Label>
                    <a
                      href="/clients"
                      target="_blank"
                      rel="noreferrer"
                      className="text-xs text-primary-600 underline"
                    >
                      Créer / modifier un client
                    </a>
                  </div>
                  <SearchSelect
                    clientOnly
                    value={selectedInsured ? String(selectedInsured.id) : ''}
                    onChange={(value) => {
                      const found = insuredClients.find((c) => String(c.id) === String(value))
                      setSelectedInsured(found || null)
                    }}
                    fallbackOptions={insuredClients}
                    mapOption={(client) => ({
                      value: client.id,
                      label: `${client.name} — ${client.structure_name || 'assureur'} (${client.coverage_rate}%)`,
                      hint: client.phone,
                    })}
                    entityLabel="Client assuré"
                    placeholder="Rechercher un client assuré..."
                    emptyLabel="Sélectionner un client assuré…"
                  />
                  {selectedInsured && (
                    <div className="rounded-xl border border-black/[0.08] p-3 text-xs text-secondary-500">
                      Assureur : {selectedInsured.structure_name || '-'} · Employeur : {selectedInsured.employer_name || '-'} · Police : {selectedInsured.policy_number || '-'} · Adhérent : {selectedInsured.member_number || '-'} · Taux : {selectedInsured.coverage_rate}%
                    </div>
                  )}
                </div>
              )}
            </CardContent>
          </Card>

          {/* Cadre Client */}
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <UserRound className="h-5 w-5 text-primary-600" />
                Client
              </CardTitle>
              <CardDescription>
                Vente sous client anonyme par défaut, ou recherchez un client enregistré.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              {selectedCustomer ? (
                <div className="flex flex-col gap-3 rounded-xl border border-primary-500/20 bg-primary-500/[0.06] p-4 sm:flex-row sm:items-center sm:justify-between">
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <p className="truncate font-semibold text-secondary-900 dark:text-white">
                        {selectedCustomer.name}
                      </p>
                      <Badge variant="primary" size="xs">Client enregistré</Badge>
                    </div>
                    <p className="mt-1 text-sm text-secondary-500 dark:text-secondary-400">
                      {[selectedCustomer.phone, selectedCustomer.email]
                        .filter(Boolean)
                        .join(' · ') || 'Aucun contact renseigné'}
                    </p>
                    {Number(selectedCustomer.loyalty_points || 0) > 0 && (
                      <p className="mt-1 text-xs text-secondary-500 dark:text-secondary-400">
                        Points de fidélité : {selectedCustomer.loyalty_points}
                      </p>
                    )}
                  </div>
                  <div className="flex shrink-0 gap-2">
                    <Button type="button" variant="outline" size="sm" onClick={handleClearCustomer}>
                      <X className="mr-1 h-4 w-4" />
                      Changer
                    </Button>
                  </div>
                </div>
              ) : (
                <>
                  <div className="flex flex-col gap-2 sm:flex-row">
                    <div className="relative flex-1">
                      <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-gray-400" />
                      <Input
                        placeholder="Rechercher un client par nom..."
                        value={customerQuery}
                        onChange={(e) => setCustomerQuery(e.target.value)}
                        className="pl-10"
                      />
                    </div>
                    <Button type="button" variant="outline" onClick={openCustomerModal}>
                      <UserPlus className="mr-2 h-4 w-4" />
                      Nouveau client
                    </Button>
                  </div>

                  {isSearchingCustomers && (
                    <p className="text-sm text-gray-500 dark:text-gray-400">Recherche...</p>
                  )}

                  {!isSearchingCustomers && customerQuery.trim() && customerResults.length > 0 && (
                    <div className="max-h-56 overflow-y-auto rounded-xl border border-black/[0.08] dark:border-white/10">
                      {customerResults.map((customer) => (
                        <button
                          key={customer.id}
                          type="button"
                          onClick={() => handleSelectCustomer(customer)}
                          className="flex w-full items-center justify-between gap-3 border-b border-black/[0.05] px-4 py-3 text-left transition-colors last:border-0 hover:bg-black/[0.03] dark:border-white/[0.06] dark:hover:bg-white/[0.05]"
                        >
                          <div className="min-w-0">
                            <p className="truncate font-medium text-secondary-900 dark:text-white">
                              {customer.name}
                            </p>
                            <p className="text-xs text-secondary-500 dark:text-secondary-400">
                              {[customer.phone, customer.email].filter(Boolean).join(' · ') || '—'}
                            </p>
                          </div>
                          <Check className="h-4 w-4 shrink-0 text-primary-600" />
                        </button>
                      ))}
                    </div>
                  )}

                  {!isSearchingCustomers && customerQuery.trim() && customerResults.length === 0 && (
                    <p className="text-sm text-gray-500 dark:text-gray-400">
                      Aucun client trouvé. Vous pouvez créer un nouveau client.
                    </p>
                  )}

                  <div className="flex items-center gap-2 rounded-lg bg-black/[0.03] px-3 py-2 text-xs text-secondary-500 dark:bg-white/[0.05] dark:text-secondary-400">
                    <UserRound className="h-3.5 w-3.5" />
                    Client anonyme sélectionné : la vente ne sera rattachée à aucun compte client.
                  </div>
                </>
              )}
            </CardContent>
          </Card>

          {/* Cadre Ajouter un produit */}
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Package className="h-5 w-5 text-primary-600" />
                Ajouter un produit
              </CardTitle>
              <CardDescription>
                Scannez un code-barres ou recherchez un produit. Aucune liste complète n'est affichée.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="flex flex-col gap-2 sm:flex-row">
                <div className="relative flex-1">
                  <Barcode className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-gray-400" />
                  <Input
                    placeholder="Scanner le code-barres..."
                    value={barcode}
                    onChange={(e) => setBarcode(e.target.value)}
                    onKeyDown={handleBarcodeInput}
                    className="pl-10"
                    disabled={isScanning}
                  />
                </div>
                <div className="relative flex-1">
                  <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-gray-400" />
                  <Input
                    placeholder="Rechercher un produit à vendre..."
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    className="pl-10"
                  />
                </div>
              </div>

              {isScanning && (
                <p className="text-sm text-primary-600">Scan en cours...</p>
              )}

              {isLoading ? (
                <div className="space-y-2">
                  <Skeleton className="h-16 w-full" />
                  <Skeleton className="h-16 w-full" />
                </div>
              ) : hasSearchQuery && products.length > 0 ? (
                <div className="max-h-80 overflow-y-auto rounded-xl border border-black/[0.08] dark:border-white/10">
                  {products.map((product) => (
                    <button
                      key={product.id}
                      type="button"
                      onClick={() => openProduct(product)}
                      className="flex w-full items-center justify-between gap-4 border-b border-black/[0.05] px-4 py-3 text-left transition-colors last:border-0 hover:bg-black/[0.03] dark:border-white/[0.06] dark:hover:bg-white/[0.05]"
                    >
                      <div className="flex min-w-0 items-center gap-3">
                        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-black/[0.04] dark:bg-white/[0.08]">
                          <Package className="h-5 w-5 text-gray-400" />
                        </div>
                        <div className="min-w-0">
                          <p className="truncate font-medium text-secondary-900 dark:text-white">
                            {product.name}
                          </p>
                          <p className="truncate text-xs text-secondary-500 dark:text-secondary-400">
                            {product.barcode || 'Sans code-barres'}
                            {product.category_name ? ` · ${product.category_name}` : ''}
                          </p>
                        </div>
                      </div>
                      <div className="shrink-0 text-right">
                        <p className="font-semibold text-primary-600 dark:text-primary-400">
                          {formatCurrency(product.price || 0)}
                        </p>
                        <Badge
                          variant={(product.current_stock ?? 0) > 0 ? 'success' : 'danger'}
                          size="xs"
                        >
                          {product.current_stock ?? 0} en stock
                        </Badge>
                      </div>
                    </button>
                  ))}
                </div>
              ) : hasSearchQuery && !isLoading && products.length === 0 ? (
                <div className="py-8 text-center text-sm text-gray-500 dark:text-gray-400">
                  Aucun produit trouvé pour « {searchQuery} ».
                </div>
              ) : (
                <div className="py-8 text-center text-sm text-gray-500 dark:text-gray-400">
                  Saisissez un nom ou scannez un code-barres pour trouver un produit.
                </div>
              )}
            </CardContent>
          </Card>
        </div>

        {/* Panier */}
        <Card className="sticky top-6 h-fit">
          <CardHeader>
            <CardTitle className="flex items-center justify-between">
              <span>Panier</span>
              <Badge variant={cartCount > 0 ? 'primary' : 'secondary'}>{cartCount}</Badge>
            </CardTitle>
            <CardDescription>
              {cartItems.length} produit(s) · {formatCurrency(cartTotal)}
            </CardDescription>
          </CardHeader>
          <CardContent>
            {cartItems.length === 0 ? (
              <div className="py-8 text-center">
                <ShoppingCart className="mx-auto mb-2 h-12 w-12 text-gray-300" />
                <p className="text-sm text-gray-500">Panier vide</p>
              </div>
            ) : (
              <>
                <Table>
                  <TableBody>
                    {cartItems.map((item) => {
                      const quoteLine = quote?.lines?.find(
                        (line) =>
                          line.product_id === item.product.id &&
                          line.sale_unit === (item.saleUnit || 'box')
                      )
                      return (
                        <TableRow
                          key={`${item.product.id}-${item.batch?.id || 'preorder'}-${item.saleUnit || 'box'}-${item.isPreorder ? 'po' : 'stock'}`}
                        >
                          <TableCell>
                            <div className="flex items-center gap-1.5">
                              <Button
                                variant="ghost"
                                size="icon-xs"
                                onClick={() =>
                                  handleUpdateQuantity(
                                    item.product.id, item.batch?.id,
                                    item.saleUnit || 'box', -1, Boolean(item.isPreorder)
                                  )
                                }
                                className="h-6 w-6"
                              >
                                <Minus className="h-3 w-3" />
                              </Button>
                              <span className="min-w-[24px] text-center text-sm">{item.quantity}</span>
                              <Button
                                variant="ghost"
                                size="icon-xs"
                                onClick={() =>
                                  handleUpdateQuantity(
                                    item.product.id, item.batch?.id,
                                    item.saleUnit || 'box', 1, Boolean(item.isPreorder)
                                  )
                                }
                                className="h-6 w-6"
                              >
                                <PlusIcon className="h-3 w-3" />
                              </Button>
                            </div>
                          </TableCell>
                          <TableCell>
                            <div className="flex flex-col">
                              <span className="text-sm font-medium">
                                {item.product.name}
                                {item.saleUnit === 'bulk' && (
                                  <Badge variant="primary" size="xs" className="ml-2">Vrac</Badge>
                                )}
                                {item.isPreorder && (
                                  <Badge variant="warning" size="xs" className="ml-2">Précommandé</Badge>
                                )}
                              </span>
                              {item.batch ? (
                                <span className="text-xs text-gray-500">
                                  Lot: {item.batch.batch_number}
                                  {item.batch.location ? ` · ${item.batch.location}` : ''}
                                </span>
                              ) : (
                                <span className="text-xs text-gray-500">Stock à réserver à la réception</span>
                              )}
                              {saleType === 'assurance' && quoteLine && (
                                <span className="text-xs text-primary-600">
                                  Assureur {formatCurrency(quoteLine.insurance_amount)} · Client {formatCurrency(quoteLine.patient_amount)}
                                  {quoteLine.category_covered === false ? ' · hors catégorie' : ''}
                                </span>
                              )}
                            </div>
                          </TableCell>
                          <TableCell className="text-right text-sm">
                            {formatCurrency(getItemUnitPrice(item) * item.quantity)}
                          </TableCell>
                          <TableCell className="text-right">
                            <Button
                              variant="ghost"
                              size="icon-xs"
                              onClick={() =>
                                removeItem(
                                  item.product.id, item.batch?.id,
                                  item.saleUnit || 'box', Boolean(item.isPreorder)
                                )
                              }
                              className="h-6 w-6 text-danger-500 hover:text-danger-600"
                            >
                              <Trash2 className="h-3 w-3" />
                            </Button>
                          </TableCell>
                        </TableRow>
                      )
                    })}
                  </TableBody>
                </Table>

                <Separator className="my-4" />

                {/* Remise */}
                <div className="space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className="flex items-center gap-1.5 text-sm text-gray-600 dark:text-gray-300">
                      <Percent className="h-3.5 w-3.5" />
                      Remise
                    </span>
                    <div className="flex items-center gap-2">
                      <Select value={discountType} onValueChange={setDiscountType}>
                        <SelectTrigger className="h-8 w-20">
                          <SelectValue />
                        </SelectTrigger>
                        <SelectContent>
                          <SelectItem value="percentage">%</SelectItem>
                          <SelectItem value="fixed">F CFA</SelectItem>
                        </SelectContent>
                      </Select>
                      <Input
                        type="number"
                        min="0"
                        value={discountValue}
                        onChange={(e) => setDiscountValue(e.target.value)}
                        placeholder="0"
                        className="h-8 w-24 text-right"
                      />
                    </div>
                  </div>

                  <div className="flex items-center justify-between text-sm">
                    <span className="text-gray-600 dark:text-gray-300">Sous-total</span>
                    <span className="font-medium">{formatCurrency(cartTotal)}</span>
                  </div>
                  {discountAmount > 0 && (
                    <div className="flex items-center justify-between text-sm text-red-500">
                      <span>Remise appliquée</span>
                      <span>-{formatCurrency(discountAmount)}</span>
                    </div>
                  )}
                  {taxAmount > 0 && (
                    <div className="flex items-center justify-between text-sm text-gray-600 dark:text-gray-300">
                      <span>TVA</span>
                      <span>+{formatCurrency(taxAmount)}</span>
                    </div>
                  )}
                  <div className="flex items-center justify-between border-t pt-2 text-lg font-bold dark:border-white/10">
                    <span>Total</span>
                    <span className="text-primary-600 dark:text-primary-400">
                      {formatCurrency(insuranceGrandTotal)}
                    </span>
                  </div>

                  {saleType === 'assurance' && (
                    <div className="rounded-lg border border-black/[0.08] bg-black/[0.02] p-3 text-sm dark:border-white/10 dark:bg-white/[0.03]">
                      {isQuoting && (
                        <p className="mb-2 text-xs text-gray-500">Calcul assurance en cours…</p>
                      )}
                      <div className="flex items-center justify-between text-primary-700 dark:text-primary-300">
                        <span>Part assureur ({quote?.coverage_rate ?? selectedInsured?.coverage_rate ?? 0}%)</span>
                        <span className="font-semibold">{formatCurrency(insuranceAmount)}</span>
                      </div>
                      <div className="flex items-center justify-between font-semibold">
                        <span>À encaisser en caisse</span>
                        <span>{formatCurrency(patientAmount)}</span>
                      </div>
                      {uncoveredLines.length > 0 && (
                        <p className="mt-2 text-xs text-amber-600">
                          Non remboursé (catégorie non couverte) :{' '}
                          {uncoveredLines.map((line) => line.product_name).join(', ')}
                        </p>
                      )}
                    </div>
                  )}
                </div>
              </>
            )}
          </CardContent>
          <CardFooter className="flex flex-col gap-2">
            {canPreorder && (
              <label className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={allowPreorder}
                  onChange={(e) => setAllowPreorder(e.target.checked)}
                />
                Autoriser la précommande sur stock insuffisant (gestionnaire)
              </label>
            )}
            {(allowPreorder || cartItems.some((item) => item.isPreorder)) && (
              <div className="grid w-full grid-cols-1 gap-2 sm:grid-cols-2">
                <div className="space-y-1">
                  <Label htmlFor="preorder-name">Nom du client *</Label>
                  <Input
                    id="preorder-name"
                    value={preorderName}
                    onChange={(e) => setPreorderName(e.target.value)}
                    placeholder="Nom pour le retrait"
                  />
                </div>
                <div className="space-y-1">
                  <Label htmlFor="preorder-phone">Téléphone *</Label>
                  <Input
                    id="preorder-phone"
                    value={preorderPhone}
                    onChange={(e) => setPreorderPhone(e.target.value)}
                    placeholder="Numéro à appeler"
                  />
                </div>
              </div>
            )}
            {['admin','manager'].includes(user?.role) && (
              <label className="flex items-center gap-2 text-sm">
                <input type="checkbox" checked={isCredit} onChange={(e) => setIsCredit(e.target.checked)} />
                Vente à crédit (gestionnaire)
              </label>
            )}
            <Button
              className="w-full"
              onClick={openConfirm}
              disabled={cartItems.length === 0 || isSubmitting}
            >
              <ShoppingCart className="mr-2 h-4 w-4" />
              Envoyer à la caisse
              <ArrowRight className="ml-2 h-4 w-4" />
            </Button>
            <Button
              type="button"
              variant="outline"
              className="w-full"
              onClick={handleClearCart}
              disabled={cartItems.length === 0 || isSubmitting}
            >
              <Trash2 className="mr-2 h-4 w-4" />
              Vider le panier
            </Button>
          </CardFooter>
        </Card>
      </div>

      {/* Modale nouveau client */}
      <Modal isOpen={isCustomerModalOpen} onClose={closeCustomerModal}>
        <form onSubmit={handleCreateCustomer}>
          <ModalHeader>
            <div className="flex items-center gap-2">
              <UserPlus className="h-5 w-5 text-primary-600" />
              <span>Nouveau client</span>
            </div>
          </ModalHeader>
          <ModalBody className="space-y-4">
            <div className="space-y-2">
              <Label htmlFor="new-customer-name">Nom *</Label>
              <Input
                id="new-customer-name"
                value={newCustomer.name}
                onChange={(e) => setNewCustomer((prev) => ({ ...prev, name: e.target.value }))}
                placeholder="Nom complet du client"
                required
                autoFocus
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="new-customer-phone">Téléphone</Label>
              <Input
                id="new-customer-phone"
                value={newCustomer.phone}
                onChange={(e) => setNewCustomer((prev) => ({ ...prev, phone: e.target.value }))}
                placeholder="Numéro de téléphone"
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="new-customer-email">Email</Label>
              <Input
                id="new-customer-email"
                type="email"
                value={newCustomer.email}
                onChange={(e) => setNewCustomer((prev) => ({ ...prev, email: e.target.value }))}
                placeholder="Adresse email"
              />
            </div>
          </ModalBody>
          <ModalFooter>
            <Button type="button" variant="outline" onClick={closeCustomerModal}>
              Annuler
            </Button>
            <Button type="submit" disabled={isSavingCustomer || !newCustomer.name.trim()}>
              {isSavingCustomer ? 'Enregistrement...' : 'Enregistrer et sélectionner'}
            </Button>
          </ModalFooter>
        </form>
      </Modal>

      {/* Modale sélection de lot */}
      <Modal isOpen={isProductModalOpen} onClose={closeProductModal} size="lg">
        <ModalHeader>
          <div className="flex items-center gap-2">
            <Package className="h-5 w-5 text-primary-600" />
            <span>Sélectionner un lot</span>
          </div>
        </ModalHeader>
        <ModalBody>
          {selectedProduct && (
            <div className="space-y-4">
              <div className="flex items-start gap-4">
                {selectedProduct.image_url ? (
                  <img
                    src={selectedProduct.image_url}
                    alt={selectedProduct.name}
                    className="h-20 w-20 rounded-lg object-cover"
                  />
                ) : (
                  <div className="flex h-20 w-20 items-center justify-center rounded-lg bg-gray-100 dark:bg-gray-800">
                    <Package className="h-10 w-10 text-gray-400" />
                  </div>
                )}

                <div>
                  <h3 className="text-lg font-bold text-gray-900 dark:text-white">
                    {selectedProduct.name}
                  </h3>
                  <p className="text-sm text-gray-500 dark:text-gray-400">
                    Code-barres: {selectedBatch?.barcode || selectedProduct.barcode || '—'}
                  </p>
                  <p className="text-sm text-gray-500 dark:text-gray-400">
                    Catégorie: {selectedProduct.category_name || 'Sans catégorie'}
                  </p>
                  <p className="text-sm text-gray-500 dark:text-gray-400">
                    Prix boîte: {formatCurrency(selectedProduct.price || 0)}
                  </p>
                  {selectedProduct.is_bulk && (
                    <p className="text-sm text-gray-500 dark:text-gray-400">
                      Vrac: {formatCurrency(
                        Number(selectedProduct.bulk_price) > 0
                          ? selectedProduct.bulk_price
                          : (selectedProduct.price || 0) / getUnitsPerBox(selectedProduct)
                      )} / unité · {getUnitsPerBox(selectedProduct)} unités / boîte
                    </p>
                  )}
                </div>
              </div>

              {selectedProduct.is_bulk && (
                <div className="space-y-2">
                  <h4 className="text-sm font-medium text-gray-700 dark:text-gray-300">
                    Type de vente
                  </h4>
                  <div className="grid grid-cols-2 gap-2">
                    <Button
                      type="button"
                      variant={saleUnit === 'box' ? 'default' : 'outline'}
                      size="sm"
                      onClick={() => handleSaleUnitChange('box')}
                    >
                      Boîte
                    </Button>
                    <Button
                      type="button"
                      variant={saleUnit === 'bulk' ? 'default' : 'outline'}
                      size="sm"
                      onClick={() => handleSaleUnitChange('bulk')}
                    >
                      Vrac (à l'unité)
                    </Button>
                  </div>
                </div>
              )}

              <div className="space-y-2">
                <h4 className="text-sm font-medium text-gray-700 dark:text-gray-300">
                  Lots disponibles (sélection FEFO automatique)
                </h4>
                {isLoadingBatches ? (
                  <div className="space-y-2">
                    <Skeleton className="h-16 w-full" />
                    <Skeleton className="h-16 w-full" />
                  </div>
                ) : selectedProduct.batches && selectedProduct.batches.length > 0 ? (
                  <div className="grid grid-cols-1 gap-2">
                    {selectedProduct.batches
                      .filter((batch) => Number(batch.quantity) > 0 ||
                        (selectedProduct.is_bulk && Number(batch.bulk_quantity || 0) > 0))
                      .sort((a, b) => {
                        const dateA = new Date(a.expiry_date)
                        const dateB = new Date(b.expiry_date)
                        return dateA - dateB
                      })
                      .map((batch) => {
                        const expiryDate = new Date(batch.expiry_date)
                        const daysDiff = Math.ceil((expiryDate - Date.now()) / (1000 * 60 * 60 * 24))

                        return (
                          <Card
                            key={batch.id}
                            className={cn(
                              'cursor-pointer p-3 transition-all',
                              selectedBatch?.id === batch.id
                                ? 'border-primary-500 bg-primary-50 dark:bg-primary-900/20'
                                : 'hover:bg-gray-50 dark:hover:bg-gray-800'
                            )}
                            onClick={() => handleSelectBatch(batch)}
                          >
                            <div className="flex items-center justify-between">
                              <div>
                                <p className="text-sm font-medium">
                                  Lot: {batch.batch_number}
                                </p>
                                <p className="text-xs text-gray-500 dark:text-gray-400">
                                  Péremption: {formatDate(batch.expiry_date)}
                                </p>
                                <p className="text-xs text-gray-500 dark:text-gray-400">
                                  Rayon: {batch.location || '—'}
                                </p>
                                <p className="text-xs text-gray-500 dark:text-gray-400">
                                  Stock: {batch.quantity} boîte(s)
                                  {selectedProduct.is_bulk && Number(batch.bulk_quantity || 0) > 0
                                    ? ` · ${batch.bulk_quantity} unité(s) vrac`
                                    : ''}
                                </p>
                              </div>
                              <div className="text-right">
                                <p className="text-sm font-medium">
                                  {formatCurrency(getSaleUnitPrice(selectedProduct, batch))}
                                  {saleUnit === 'bulk' && selectedProduct.is_bulk && (
                                    <span className="text-xs text-gray-500"> / unité</span>
                                  )}
                                </p>
                                {daysDiff <= 30 && (
                                  <Badge variant={daysDiff < 0 ? 'danger' : 'warning'} size="xs" className="mt-1">
                                    {daysDiff < 0 ? 'Périmé' : `${daysDiff} jours`}
                                  </Badge>
                                )}
                              </div>
                            </div>
                          </Card>
                        )
                      })}
                  </div>
                ) : (
                  <p className="text-sm text-gray-500 dark:text-gray-400">
                    Aucun lot disponible
                  </p>
                )}
              </div>

              {canPreorder && (
                <label className="flex items-center gap-2 rounded-lg border border-black/[0.08] p-3 text-sm dark:border-white/10">
                  <input
                    type="checkbox"
                    checked={asPreorder}
                    onChange={(e) => setAsPreorder(e.target.checked)}
                  />
                  Précommander ce produit (stock non décrémenté, client à rappeler)
                </label>
              )}

              <div className="flex items-center gap-4">
                <div className="flex-1">
                  {selectedBatch && (
                    <div className="mb-2 text-xs text-gray-600 dark:text-gray-300">
                      Lot sélectionné: <span className="font-medium">{selectedBatch.batch_number}</span>
                      {' · '}Rayon: <span className="font-medium">{selectedBatch.location || '—'}</span>
                      {' · '}Expire le: <span className="font-medium">{formatDate(selectedBatch.expiry_date)}</span>
                    </div>
                  )}
                  <div className="flex items-center gap-2">
                    <Button
                      variant="outline"
                      size="icon"
                      onClick={() => setQuantity(Math.max(1, quantity - 1))}
                      disabled={quantity <= 1}
                    >
                      <Minus className="h-4 w-4" />
                    </Button>
                    <Input
                      type="number"
                      value={quantity}
                      onChange={(e) => setQuantity(Math.max(1, parseInt(e.target.value) || 1))}
                      className="w-16 text-center"
                      min={1}
                      max={selectedBatch ? getMaxQuantity(selectedProduct, selectedBatch) : undefined}
                    />
                    <Button
                      variant="outline"
                      size="icon"
                      onClick={() => setQuantity(quantity + 1)}
                      disabled={Boolean(selectedBatch) && quantity >= getMaxQuantity(selectedProduct, selectedBatch)}
                    >
                      <PlusIcon className="h-4 w-4" />
                    </Button>
                  </div>
                </div>
              </div>
            </div>
          )}
        </ModalBody>
        <ModalFooter>
          <Button variant="outline" onClick={closeProductModal}>
            Annuler
          </Button>
          <Button
            onClick={handleAddToCart}
            disabled={(!selectedBatch && !asPreorder) || isLoadingBatches}
          >
            <PlusIcon className="mr-2 h-4 w-4" />
            Ajouter au panier
          </Button>
        </ModalFooter>
      </Modal>

      {/* Modale confirmation */}
      <Modal isOpen={isConfirmOpen} onClose={closeConfirm}>
        <ModalHeader>
          <div className="flex items-center gap-2">
            <ShoppingCart className="h-5 w-5 text-primary-600" />
            <span>Confirmer l'envoi à la caisse</span>
          </div>
        </ModalHeader>
        <ModalBody className="space-y-3">
          <div className="rounded-lg bg-black/[0.03] p-3 text-sm dark:bg-white/[0.05]">
            <p className="text-gray-700 dark:text-gray-200">
              <span className="font-medium">Client :</span>{' '}
              {selectedCustomer ? selectedCustomer.name : 'Client anonyme'}
            </p>
            {saleType !== 'simple' && (
              <p className="mt-1 text-gray-700 dark:text-gray-200">
                <span className="font-medium">Prescripteur :</span>{' '}
                {prescriptionForm.prescriber_name || '-'}
                {prescriptionForm.prescriber_registration
                  ? ` — n° ${prescriptionForm.prescriber_registration}`
                  : ''}
              </p>
            )}
            <p className="mt-1 text-gray-700 dark:text-gray-200">
              <span className="font-medium">Articles :</span> {cartItems.length} produit(s)
            </p>
            <p className="mt-1 text-gray-700 dark:text-gray-200">
              <span className="font-medium">Sous-total :</span> {formatCurrency(cartTotal)}
            </p>
            {discountAmount > 0 && (
              <p className="mt-1 text-red-500">
                <span className="font-medium">Remise :</span> -{formatCurrency(discountAmount)}
              </p>
            )}
            {taxAmount > 0 && (
              <p className="mt-1 text-gray-700 dark:text-gray-200">
                <span className="font-medium">TVA :</span>{' '}
                +{formatCurrency(taxAmount)}
              </p>
            )}
            <p className="mt-1 font-semibold text-primary-600 dark:text-primary-400">
              <span className="font-medium text-gray-700 dark:text-gray-200">Total :</span>{' '}
              {formatCurrency(grandTotal)}
            </p>
          </div>
          <p className="text-sm text-gray-500 dark:text-gray-400">
            La sélection FEFO a été appliquée automatiquement pour chaque produit.
          </p>
        </ModalBody>
        <ModalFooter>
          <Button variant="outline" onClick={closeConfirm}>
            Annuler
          </Button>
          <Button onClick={handleSendToCashier} isLoading={isSubmitting}>
            <Check className="mr-2 h-4 w-4" />
            Confirmer
          </Button>
        </ModalFooter>
      </Modal>

      {bulkLabels.length > 0 && (
        <BulkLabelSheet
          labels={bulkLabels}
          onDone={() => {
            const saleId = pendingSaleId
            setBulkLabels([])
            setPendingSaleId(null)
            navigate('/cashier', { state: { saleId } })
          }}
        />
      )}
    </div>
  )
}

export default SalesPage
