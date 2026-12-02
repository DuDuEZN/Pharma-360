import React, { useState, useEffect, useCallback, useMemo, useRef } from 'react'
import { createPortal } from 'react-dom'
import { CreditCard, Clock, Check, Printer, Wifi, WifiOff, DollarSign, CreditCard as CreditCardIcon, Banknote, Receipt, ArrowLeft, Barcode, ScanLine, CheckCircle2, Circle, MapPin, Lock, Unlock, Wallet, AlertTriangle, TrendingUp, ShieldCheck, RefreshCw } from 'lucide-react'
import { useAuth } from '@/hooks/useAuth'
import { useWebSocket } from '@/hooks/useWebSocket'
import { usePharmacy } from '@/providers/PharmacyProvider'
import { useDisclosure } from '@/hooks/useDisclosure'
import { salesApi } from '@/features/sales'
import cashApi from '../api'
import { useToast } from '@/components/common/Toast'
import { getPaymentMethodLabel, printReceipt } from '../receiptPrint'
import emecefApi from '../emecefApi'
import { enqueueEmecefIssue, completeEmecefIssue, listEmecefQueue, syncEmecefQueue } from '../emecefQueue'
import {
  createOfflineReference,
  enqueueOfflineSale,
  listOfflineSales,
  syncOfflineSales,
} from '../offlineSaleQueue'
import { Card, CardHeader, CardTitle, CardDescription, CardContent, CardFooter } from '@/components/ui/card.jsx'
import { Button } from '@/components/ui/button.jsx'
import { Input } from '@/components/ui/input.jsx'
import { Badge } from '@/components/ui/badge.jsx'
import { Table, TableHeader, TableBody, TableHead, TableRow, TableCell } from '@/components/ui/table.jsx'
import { Modal, ModalHeader, ModalBody, ModalFooter } from '@/components/ui/Modal'
import { Select } from '@/components/ui/Select/Select'
import { Separator } from '@/components/ui/Separator'
import { Skeleton } from '@/components/ui/Skeleton'
import { Alert } from '@/components/ui/Alert'
import { cn, formatCurrency, formatDate } from '@/lib/utils'

const PENDING_SALES_CACHE_KEY = 'pharma360.cash.pendingSales.v1'

function readPendingSalesCache() {
  try {
    const cached = JSON.parse(localStorage.getItem(PENDING_SALES_CACHE_KEY) || '[]')
    return Array.isArray(cached) ? cached : []
  } catch {
    return []
  }
}

function writePendingSalesCache(sales) {
  try {
    localStorage.setItem(PENDING_SALES_CACHE_KEY, JSON.stringify(sales))
  } catch {
    // Cache indisponible : la caisse continue avec les données en mémoire.
  }
}

/**
 * Cashier Page for Pharma 360
 * Point of sale cashier interface for processing payments
 * 
 * FRNT-006: Session Caisse (File d'attente + encaissement)
 */
function CashierPage() {
  const { user } = useAuth()
  const { pharmacy } = usePharmacy()
  const { addToast } = useToast()
  const {
    isConnected,
    isConnecting,
    lastMessage,
    sendMessage: send
  } = useWebSocket()
  
  const [pendingSales, setPendingSales] = useState([])
  const [selectedSale, setSelectedSale] = useState(null)
  const [paymentMethod, setPaymentMethod] = useState('cash')
  const [amountPaid, setAmountPaid] = useState('')
  const [isLoading, setIsLoading] = useState(false)
  const [receipt, setReceipt] = useState(null)
  const [isPrinting, setIsPrinting] = useState(false)
  const [isIssuingEmecef, setIsIssuingEmecef] = useState(false)
  const [emecefQueueItems, setEmecefQueueItems] = useState([])
  const [offlineSaleCount, setOfflineSaleCount] = useState(0)
  const emecefQueueCount = useMemo(
    () => emecefQueueItems.filter((item) => item.status !== 'synced').length,
    [emecefQueueItems]
  )

  // Contrôle des produits par code-barres avant encaissement
  const [scanCode, setScanCode] = useState('')
  const [scannedByProduct, setScannedByProduct] = useState({})
  const [scanFeedback, setScanFeedback] = useState(null)
  const [lastScanned, setLastScanned] = useState(null)
  const scanInputRef = useRef(null)

  // Session de caisse : ouverture obligatoire avant tout encaissement
  const [cashState, setCashState] = useState({
    session: null,
    has_open_session: false
  })
  const [isCashLoading, setIsCashLoading] = useState(true)
  const [openingAmount, setOpeningAmount] = useState('')
  const [closingAmount, setClosingAmount] = useState('')
  const [isOpeningCash, setIsOpeningCash] = useState(false)
  const [isClosingCash, setIsClosingCash] = useState(false)
  const [cashReport, setCashReport] = useState(null)

  const {
    isOpen: isReceiptModalOpen,
    onOpen: openReceiptModal,
    onClose: closeReceiptModal
  } = useDisclosure()

  const {
    isOpen: isCloseCashOpen,
    onOpen: openCloseCashModal,
    onClose: closeCloseCashModal
  } = useDisclosure()

  const {
    isOpen: isCashReportOpen,
    onOpen: openCashReportModal,
    onClose: closeCashReportModal
  } = useDisclosure()

  const paymentMethods = [
    { value: 'cash', label: 'Espèces', icon: Banknote },
    { value: 'card', label: 'Carte', icon: CreditCardIcon },
    { value: 'mobile', label: 'Mobile Money', icon: DollarSign },
  ]

  const getInvoiceTotal = (sale) => Number(sale?.total ?? sale?.total_amount ?? 0)

  // Une vente assurance est facturée à l'assureur : la caisse n'encaisse que
  // la part client. `amount_due` est fourni par l'API ; les replays gardent la
  // compatibilité avec les réponses plus anciennes.
  const getAmountDue = (sale) => {
    if (!sale) return 0
    const explicit = Number(sale.amount_due)
    if (sale.amount_due !== undefined && sale.amount_due !== null && Number.isFinite(explicit)) {
      return explicit
    }
    if (sale.is_insurance_sale) {
      const patientAmount = Number(sale.patient_amount)
      if (sale.patient_amount !== undefined && sale.patient_amount !== null && Number.isFinite(patientAmount)) {
        return patientAmount
      }
    }
    return getInvoiceTotal(sale)
  }

  const saleItems = selectedSale?.items || []

  // Quantité attendue par produit (un produit peut apparaître sur plusieurs lots)
  const requiredByProduct = useMemo(() => {
    const map = {}
    saleItems.forEach((item) => {
      const key = String(item.product_id ?? item.id)
      map[key] = (map[key] || 0) + Number(item.quantity || 0)
    })
    return map
  }, [saleItems])

  const totalRequired = useMemo(
    () => Object.values(requiredByProduct).reduce((sum, qty) => sum + qty, 0),
    [requiredByProduct]
  )

  const totalScanned = useMemo(
    () => Object.entries(requiredByProduct).reduce(
      (sum, [key, qty]) => sum + Math.min(scannedByProduct[key] || 0, qty),
      0
    ),
    [requiredByProduct, scannedByProduct]
  )

  // Tous les produits doivent être vérifiés (scan ou validation manuelle)
  const isScanComplete =
    saleItems.length > 0 && totalRequired > 0 && totalScanned >= totalRequired

  const resetScanState = useCallback(() => {
    setScanCode('')
    setScannedByProduct({})
    setScanFeedback(null)
    setLastScanned(null)
  }, [])

  const findSaleItemForCode = useCallback((rawCode) => {
    // Les lecteurs peuvent restituer ou non le tiret de l'étiquette
    // (code produit + '-' + numéro de lot) : on compare sans séparateur.
    const normalize = (value) =>
      String(value || '').trim().toLowerCase().replace(/[^a-z0-9]/g, '')
    const code = normalize(rawCode)
    if (!code) return null
    const matches = (value) => normalize(value) === code

    // 1. Code-barres du lot (celui imprimé sur l'étiquette).
    const byBatchBarcode = saleItems.find((item) => matches(item.batch_barcode))
    if (byBatchBarcode) return byBatchBarcode

    // 2. Code-barres produit ou code interne (rétrocompatibilité).
    const byProductCode = saleItems.find((item) =>
      [item.product_barcode, item.product_code].filter(Boolean).some(matches)
    )
    if (byProductCode) return byProductCode

    // 3. Numéro de lot seul.
    return saleItems.find((item) => matches(item.batch_number)) || null
  }, [saleItems])

  const markProductScanned = useCallback((item, quantityToAdd = 1) => {
    const key = String(item.product_id ?? item.id)
    const required = requiredByProduct[key] || Number(item.quantity || 1)
    const already = scannedByProduct[key] || 0
    const nextCount = Math.min(already + quantityToAdd, required)
    const next = { ...scannedByProduct, [key]: nextCount }

    setScannedByProduct(next)
    setLastScanned({
      name: item.product_name,
      barcode: item.batch_barcode || item.product_barcode || item.product_code || null,
      batchNumber: item.batch_number,
      location: item.batch_location
    })

    const complete = Object.entries(requiredByProduct).every(
      ([productKey, qty]) => (next[productKey] || 0) >= qty
    )
    if (complete) {
      addToast({
        type: 'success',
        title: 'Contrôle terminé',
        message: 'Tous les produits de la vente ont été vérifiés. Vous pouvez encaisser.'
      })
    }

    return { required, nextCount, complete }
  }, [requiredByProduct, scannedByProduct, addToast])

  const handleScanSubmit = (event) => {
    if (event?.preventDefault) event.preventDefault()

    const code = scanCode.trim()
    if (!code) return

    const item = findSaleItemForCode(code)
    if (!item) {
      setScanFeedback({
        type: 'error',
        message: `Code « ${code} » introuvable dans cette vente. Vérifiez le produit scanné.`
      })
      setScanCode('')
      scanInputRef.current?.focus()
      return
    }

    const key = String(item.product_id ?? item.id)
    const required = requiredByProduct[key] || Number(item.quantity || 1)
    if ((scannedByProduct[key] || 0) >= required) {
      setScanFeedback({
        type: 'warning',
        message: `${item.product_name} : quantité déjà contrôlée (${required}/${required}).`
      })
      setScanCode('')
      scanInputRef.current?.focus()
      return
    }

    const result = markProductScanned(item, Math.max(required - (scannedByProduct[key] || 0), 1))
    setScanFeedback({
      type: 'success',
      message: `${item.product_name} validé : ${result.nextCount}/${result.required} unité(s) contrôlée(s).`
    })
    setScanCode('')
    scanInputRef.current?.focus()
  }

  const handleValidateItemManually = (item) => {
    const key = String(item.product_id ?? item.id)
    const required = requiredByProduct[key] || Number(item.quantity || 1)
    const already = scannedByProduct[key] || 0
    const result = markProductScanned(item, Math.max(required - already, 1))
    setScanFeedback({
      type: 'info',
      message: `${item.product_name} : validation manuelle enregistrée (${result.nextCount}/${result.required}).`
    })
  }

  const fetchPendingSales = useCallback(async () => {
    try {
      const response = await salesApi.list({ status: 'pending', page_size: 50 })
      const sales = response.data.sales || []
      setPendingSales(sales)
      writePendingSalesCache(sales)
    } catch (error) {
      console.error('Error fetching sales:', error)
      const cached = readPendingSalesCache()
      if (typeof navigator !== 'undefined' && navigator.onLine === false && cached.length) {
        setPendingSales(cached)
        addToast({
          type: 'warning',
          title: 'Mode hors ligne',
          message: `${cached.length} vente(s) en attente chargée(s) depuis le cache local.`
        })
        return
      }
      addToast({
        type: 'error',
        title: 'Erreur',
        message: 'Impossible de charger les ventes en attente'
      })
    }
  }, [addToast])

  // État de la caisse (session ouverte ou dernière session clôturée)
  const fetchCashState = useCallback(async () => {
    try {
      const response = await cashApi.current()
      setCashState({
        session: response.data.session || null,
        has_open_session: Boolean(response.data.has_open_session)
      })
    } catch (error) {
      const detail = error.response?.data?.detail
      addToast({
        type: 'error',
        title: 'Caisse indisponible',
        message: typeof detail === 'string' ? detail : 'Impossible de charger l\'état de la caisse'
      })
    } finally {
      setIsCashLoading(false)
    }
  }, [addToast])

  useEffect(() => {
    fetchCashState()
  }, [fetchCashState])

  // Chargement initial de la file d'attente
  useEffect(() => {
    fetchPendingSales()
  }, [fetchPendingSales])

  // Rafraîchissement périodique lorsque le WebSocket n'est pas disponible
  useEffect(() => {
    if (isConnected || isConnecting) return undefined

    const interval = setInterval(fetchPendingSales, 5000)
    return () => clearInterval(interval)
  }, [isConnected, isConnecting, fetchPendingSales])

  // Une nouvelle vente reçue en temps réel rafraîchit la file
  useEffect(() => {
    if (lastMessage) fetchPendingSales()
  }, [lastMessage, fetchPendingSales])

  // Certification e-MECeF : le code fiscal et le QR proviennent uniquement
  // de la DGI. Hors ligne, on conserve une référence idempotente et on
  // réessaie dès que le navigateur annonce le retour du réseau.
  const applyEmecefResult = useCallback((saleId, data) => {
    setReceipt((prev) => {
      if (!prev || Number(prev.id) !== Number(saleId)) return prev
      return {
        ...prev,
        emecef: {
          ...(prev.emecef || {}),
          ...(data || {}),
          id: data?.sale_id || prev.id,
        },
      }
    })
  }, [])

  const markReceiptEmecefPending = useCallback((sale, reference, detail) => {
    setReceipt((prev) => {
      if (!prev || Number(prev.id) !== Number(sale?.id)) return prev
      return {
        ...prev,
        emecef: {
          ...(prev.emecef || {}),
          reference,
          status: 'pending',
          error_desc: detail,
        },
      }
    })
  }, [])

  const refreshEmecefQueues = useCallback(() => {
    setEmecefQueueItems(listEmecefQueue())
    setOfflineSaleCount(
      listOfflineSales().filter((item) => item.status !== 'reconciled').length
    )
  }, [])

  const issueAndCertifySale = useCallback(async (sale, reference) => {
    if (!sale?.id || !reference) return null
    setIsIssuingEmecef(true)
    try {
      const response = await emecefApi.issueSale(sale.id, reference)
      const data = response.data || {}
      completeEmecefIssue(reference, data)
      applyEmecefResult(sale.id, { ...data, status: 'synced' })
      return data
    } catch (error) {
      const detail = typeof error.response?.data?.detail === 'string'
        ? error.response.data.detail
        : 'Certification e-MECeF indisponible'
      const status = error.response?.status
      // Les erreurs 4xx sont configuration/données : les remettre en file ne
      // ferait que générer des tentatives inutiles. Les coupures réseau et
      // erreurs serveur restent en attente d'une synchronisation.
      if (!status || status >= 500) {
        enqueueEmecefIssue({
          saleId: sale.id,
          saleNumber: sale.sale_number,
          reference,
          receipt: sale,
        })
      }
      markReceiptEmecefPending(sale, reference, detail)
      return null
    } finally {
      refreshEmecefQueues()
      setIsIssuingEmecef(false)
    }
  }, [applyEmecefResult, markReceiptEmecefPending, refreshEmecefQueues])

  const syncPendingEmecef = useCallback(async ({ notify = false } = {}) => {
    if (typeof navigator !== 'undefined' && navigator.onLine === false) return 0
    let reconciled = 0
    try {
      // Les encaissements hors ligne doivent être réconciliés avant la DGI :
      // le backend refuse de certifier une vente encore « pending ».
      await syncOfflineSales({
        reconcile: (item) => salesApi.reconcilePayment({
          local_reference: item.localReference,
          sale_id: item.saleId,
          payment_method: item.paymentMethod,
          amount_paid: item.amountPaid,
          payment_date: item.paymentDate,
        }),
        onReconciled: ({ result }) => {
          reconciled += 1
          applyEmecefResult(result.sale_id, {
            payment_date: result.payment_date,
            status: 'pending',
          })
        },
      })

      const synced = await syncEmecefQueue({
        issue: emecefApi.issueSale,
        onSynced: ({ item, security }) => {
          applyEmecefResult(item.saleId, { ...security, status: 'synced' })
        },
      })
      if ((synced || reconciled) && notify) {
        addToast({
          type: 'success',
          title: 'Synchronisation terminée',
          message: `${reconciled} encaissement(s) hors ligne réconcilié(s), ${synced} facture(s) certifiée(s) par la DGI.`
        })
      }
      return synced
    } finally {
      refreshEmecefQueues()
    }
  }, [addToast, applyEmecefResult, refreshEmecefQueues])

  useEffect(() => {
    refreshEmecefQueues()
    syncPendingEmecef()
    const handleOnline = () => syncPendingEmecef({ notify: true })
    window.addEventListener('online', handleOnline)
    return () => window.removeEventListener('online', handleOnline)
  }, [refreshEmecefQueues, syncPendingEmecef])

  // Ouvre la caisse avec le fonds initial saisi
  const handleOpenCash = async () => {
    const amount = parseFloat(openingAmount)
    if (openingAmount === '' || Number.isNaN(amount) || amount < 0) {
      addToast({
        type: 'error',
        title: 'Fonds initial requis',
        message: 'Saisissez le fonds de caisse initial avant d\'ouvrir la caisse.'
      })
      return
    }

    setIsOpeningCash(true)
    try {
      const response = await cashApi.open({ opening_amount: amount })
      setCashState({ session: response.data, has_open_session: true })
      setOpeningAmount('')
      addToast({
        type: 'success',
        title: 'Caisse ouverte',
        message: `Fonds initial : ${formatCurrency(amount)}`
      })
    } catch (error) {
      const detail = error.response?.data?.detail
      addToast({
        type: 'error',
        title: 'Ouverture impossible',
        message: typeof detail === 'string' ? detail : 'Impossible d\'ouvrir la caisse'
      })
    } finally {
      setIsOpeningCash(false)
    }
  }

  const handleOpenCloseCashModal = async () => {
    setClosingAmount('')
    await fetchCashState()
    openCloseCashModal()
  }

  // Clôture : le caissier saisit uniquement le montant compté
  const handleCloseCash = async () => {
    const amount = parseFloat(closingAmount)
    if (closingAmount === '' || Number.isNaN(amount) || amount < 0) {
      addToast({
        type: 'error',
        title: 'Montant compté requis',
        message: 'Saisissez le montant final réellement compté en caisse.'
      })
      return
    }

    setIsClosingCash(true)
    try {
      const response = await cashApi.close({ closing_amount: amount })
      setCashReport(response.data)
      setCashState({ session: response.data, has_open_session: false })
      setClosingAmount('')
      closeCloseCashModal()
      openCashReportModal()
      addToast({
        type: 'success',
        title: 'Caisse clôturée',
        message: `Rapport généré à ${formatDateTime(response.data.closing_at)}`
      })
    } catch (error) {
      const detail = error.response?.data?.detail
      addToast({
        type: 'error',
        title: 'Clôture impossible',
        message: typeof detail === 'string' ? detail : 'Impossible de clôturer la caisse'
      })
    } finally {
      setIsClosingCash(false)
    }
  }

  // Process payment
  const handleProcessPayment = async () => {
    if (!selectedSale) return

    if (!hasOpenCashSession) {
      addToast({
        type: 'warning',
        title: 'Caisse fermée',
        message: 'Ouvrez la caisse avec un fonds initial avant d\'encaisser une vente.'
      })
      return
    }

    if (saleItems.length === 0) {
      addToast({
        type: 'error',
        title: 'Détail indisponible',
        message: 'Impossible de contrôler les produits de cette vente. Réessayez ou reconnectez-vous.'
      })
      return
    }

    if (!isScanComplete) {
      addToast({
        type: 'warning',
        title: 'Contrôle incomplet',
        message: 'Scannez le code-barres de chaque produit avant de valider le paiement.'
      })
      scanInputRef.current?.focus()
      return
    }
    
    const isCreditSale = Boolean(selectedSale?.is_credit) || selectedSale?.payment_method === 'credit'
    const effectivePaymentMethod = isCreditSale ? 'credit' : paymentMethod
    const paidAmount = isCreditSale ? getAmountDue(selectedSale) : (parseFloat(amountPaid) || 0)
    const totalAmount = getAmountDue(selectedSale)
    
    if (!isCreditSale && paidAmount < totalAmount) {
      addToast({
        type: 'error',
        title: 'Montant insuffisant',
        message: `Le montant payé doit être au moins ${formatCurrency(totalAmount)}`
      })
      return
    }
    
    setIsLoading(true)
    
    try {
      const isOffline = typeof navigator !== 'undefined' && navigator.onLine === false
      let payload = {}

      if (!isOffline) {
        // L'API n'accepte que le mode de paiement et une référence.
        const response = await salesApi.paySale(selectedSale.id, {
          payment_method: effectivePaymentMethod,
          payment_reference: null
        })
        payload = response.data || {}

        if (payload.success === false) {
          addToast({
            type: 'error',
            title: 'Paiement refusé',
            message: payload.error || 'Impossible de valider le paiement'
          })
          return
        }
      }

      // Référence stable : elle sert à la fois à la réconciliation du
      // paiement hors ligne et à l'idempotence de la facture DGI.
      const localReference = isOffline
        ? createOfflineReference()
        : `sale-${selectedSale.id}-${selectedSale.sale_number}`

      // La réponse ne contient pas les lignes : on construit le ticket localement.
      const paidSale = {
        ...selectedSale,
        sale_number: payload.sale_number || selectedSale.sale_number,
        payment_method: effectivePaymentMethod,
        payment_reference: localReference,
        payment_date: payload.payment_date || selectedSale.payment_date || new Date().toISOString(),
        cashier: user?.username || user?.full_name,
        amount_paid: paidAmount,
        change: paidAmount - totalAmount,
        subtotal: Number(selectedSale.subtotal ?? totalAmount),
        tax_amount: Number(selectedSale.tax_amount ?? 0),
        discount_amount: Number(selectedSale.discount ?? 0),
        total_amount: totalAmount,
        invoice_total: getInvoiceTotal(selectedSale),
        insurance_amount: Number(selectedSale.insurance_amount ?? 0),
        patient_amount: Number(selectedSale.patient_amount ?? totalAmount),
        is_insurance_sale: Boolean(selectedSale.is_insurance_sale),
        customer_name: selectedSale.customer_name || selectedSale.customer?.name || 'Anonyme',
        items: selectedSale.items || []
      }

      setReceipt(paidSale)
      openReceiptModal()
      setAmountPaid('')
      setPaymentMethod('cash')
      resetScanState()

      if (isOffline) {
        enqueueOfflineSale({
          localReference,
          saleId: paidSale.id,
          saleNumber: paidSale.sale_number,
          paymentMethod: effectivePaymentMethod,
          amountPaid: paidAmount,
          paymentDate: paidSale.payment_date,
          receipt: paidSale,
        })
        enqueueEmecefIssue({
          saleId: paidSale.id,
          saleNumber: paidSale.sale_number,
          reference: localReference,
          receipt: paidSale,
        })
        markReceiptEmecefPending(
          paidSale,
          localReference,
          'Vente validée hors ligne : ticket provisoire, certification DGI en attente'
        )
        refreshEmecefQueues()
        addToast({
          type: 'warning',
          title: 'Vente validée hors ligne',
          message: 'Imprimez le ticket provisoire ; le code MECeF et le QR seront ajoutés au retour en ligne.'
        })
      } else {
        const certified = await issueAndCertifySale(paidSale, localReference)
        if (certified?.code_mecef_dgi) {
          addToast({
            type: 'success',
            title: 'Facture certifiée par la DGI',
            message: `Code MECeF ${certified.code_mecef_dgi}`
          })
        } else {
          addToast({
            type: 'warning',
            title: 'Certification e-MECeF en attente',
            message: 'Le ticket reste provisoire jusqu’à la confirmation DGI.'
          })
        }
      }
      
      // Remove from pending list
      const paidSaleId = selectedSale.id
      setPendingSales(prev => prev.filter(s => s.id !== paidSaleId))
      setSelectedSale(null)

      // Resynchronise la file et les totaux de caisse (source de vérité).
      fetchPendingSales()
      fetchCashState()
      
      // Send WebSocket notification (format attendu par le backend)
      send({
        type: 'payment_validated',
        data: {
          sale_id: selectedSale.id,
          sale_number: paidSale.sale_number,
          amount: totalAmount,
          cashier: user?.username
        }
      })
      
      addToast({
        type: 'success',
        title: 'Paiement validé',
        message: `Vente ${paidSale.sale_number || selectedSale.id} - ${formatCurrency(totalAmount)}`
      })
    } catch (error) {
      const detail = error.response?.data?.detail
      addToast({
        type: 'error',
        title: 'Erreur de paiement',
        message: typeof detail === 'string' ? detail : 'Impossible de traiter le paiement'
      })
    } finally {
      setIsLoading(false)
    }
  }

  const handleSelectSale = async (sale) => {
    setSelectedSale(sale)
    resetScanState()

    // La liste ne contient pas les lignes d'articles : on charge le détail
    // pour connaître les codes-barres et les rayons à contrôler.
    try {
      const response = await salesApi.getSale(sale.id)
      setSelectedSale(response.data)
      window.setTimeout(() => scanInputRef.current?.focus(), 150)
    } catch (error) {
      addToast({
        type: 'warning',
        title: 'Détail indisponible',
        message: 'Impossible de charger les articles de cette vente : le contrôle par code-barres est indisponible.'
      })
    }
  }

  const handlePrintReceipt = useCallback(() => {
    if (!receipt) return

    setIsPrinting(true)
    try {
      printReceipt(receipt, pharmacy, user?.username || user?.full_name)
      addToast({
        type: 'success',
        title: 'Impression ouverte',
        message: `Ticket ${receipt.sale_number} envoyé à l’imprimante`
      })
    } catch (error) {
      addToast({
        type: 'error',
        title: 'Erreur d’impression',
        message: error?.message || 'Impossible d’imprimer le ticket'
      })
    } finally {
      setIsPrinting(false)
    }
  }, [receipt, pharmacy, user, addToast])

  const handleRetryEmecef = useCallback(async () => {
    if (!receipt?.id) return
    const reference = receipt.emecef?.reference || `sale-${receipt.id}-${receipt.sale_number}`
    const certified = await issueAndCertifySale(receipt, reference)
    if (certified?.code_mecef_dgi) {
      addToast({
        type: 'success',
        title: 'Ticket certifié',
        message: `Code MECeF ${certified.code_mecef_dgi} — réimprimez le ticket.`
      })
    } else {
      addToast({
        type: 'warning',
        title: 'Certification toujours en attente',
        message: 'Vérifiez la connexion et la configuration e-MECeF.'
      })
    }
  }, [addToast, issueAndCertifySale, receipt])

  const handlePrintQueuedReceipt = useCallback((item) => {
    const baseReceipt = item.receipt || {}
    const fiscal = {
      ...(baseReceipt.emecef || {}),
      reference: item.reference,
      status: item.status,
      code_mecef_dgi: item.codeMecefDgi || baseReceipt.emecef?.code_mecef_dgi,
      nim: item.nim || baseReceipt.emecef?.nim,
      counters: item.counters || baseReceipt.emecef?.counters,
      date_time: item.dateTime || baseReceipt.emecef?.date_time,
      qr_code: item.qrCode || baseReceipt.emecef?.qr_code,
    }
    try {
      printReceipt(
        { ...baseReceipt, id: item.saleId, sale_number: item.saleNumber, emecef: fiscal },
        pharmacy,
        user?.username || user?.full_name
      )
    } catch (error) {
      addToast({
        type: 'error',
        title: 'Erreur d’impression',
        message: error?.message || 'Impossible d’imprimer le ticket'
      })
    }
  }, [addToast, pharmacy, user])

  // Impression du rapport de clôture : seule la version imprimable est rendue.
  const handlePrintCashReport = useCallback(() => {
    if (!cashReport) return
    window.print()
  }, [cashReport])

  const calculateChange = () => {
    const paidAmount = parseFloat(amountPaid) || 0
    const totalAmount = getAmountDue(selectedSale)
    return paidAmount - totalAmount
  }

  const connectionStatus = {
    connected: {
      icon: Wifi,
      color: 'success',
      text: 'Connecté en temps réel'
    },
    connecting: {
      icon: Wifi,
      color: 'warning',
      text: 'Connexion en cours...'
    },
    disconnected: {
      icon: WifiOff,
      color: 'danger',
      text: 'Mode hors ligne (rafraîchissement toutes les 5s)'
    }
  }

  const getStatusConfig = () => {
    if (isConnecting) return connectionStatus.connecting
    if (isConnected) return connectionStatus.connected
    return connectionStatus.disconnected
  }

  const statusConfig = getStatusConfig()
  const saleTotal = getAmountDue(selectedSale)

  const cashSession = cashState.session
  const hasOpenCashSession = Boolean(cashState.has_open_session)

  const formatDateTime = (value) => (
    value
      ? new Date(value).toLocaleString('fr-FR', {
          dateStyle: 'short',
          timeStyle: 'short'
        })
      : '—'
  )

  const countedAmount = parseFloat(closingAmount)
  const countedValid = closingAmount !== '' && !Number.isNaN(countedAmount) && countedAmount >= 0

  return (
    <div className="space-y-6">
      {/* Header */}
      <Card>
        <CardHeader className="flex flex-row items-start justify-between gap-3">
          <div>
            <CardTitle>Session Caisse</CardTitle>
            <CardDescription>
              Ouverture, encaissement et clôture de la caisse
            </CardDescription>
          </div>
          <Badge variant={hasOpenCashSession ? 'success' : 'danger'}>
            {hasOpenCashSession ? 'Caisse ouverte' : 'Caisse fermée'}
          </Badge>
        </CardHeader>
        <CardContent className="space-y-4">
          <Alert
            variant={statusConfig.color}
            className="flex items-center gap-3"
          >
            <statusConfig.icon className="w-5 h-5" />
            <span>{statusConfig.text}</span>
          </Alert>

          {(emecefQueueCount > 0 || offlineSaleCount > 0) && (
            <Alert variant="warning" className="flex items-center justify-between gap-3">
              <div className="flex items-center gap-3">
                <ShieldCheck className="w-5 h-5" />
                <span>
                  {offlineSaleCount > 0 && `${offlineSaleCount} encaissement(s) hors ligne à réconcilier. `}
                  {emecefQueueCount > 0 && `${emecefQueueCount} certificat(s) e-MECeF en attente DGI.`}
                </span>
              </div>
              <Button
                variant="outline"
                size="sm"
                onClick={() => syncPendingEmecef({ notify: true })}
              >
                <RefreshCw className="w-4 h-4 mr-2" />
                Synchroniser
              </Button>
            </Alert>
          )}

          {emecefQueueItems.length > 0 && (
            <Card>
              <CardHeader>
                <CardTitle>Tickets fiscaux e-MECeF</CardTitle>
                <CardDescription>
                  Réimprimez un ticket certifié ou le ticket provisoire en attente de la DGI.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-2">
                {emecefQueueItems.map((item) => (
                  <div
                    key={item.reference}
                    className="flex flex-wrap items-center justify-between gap-3 rounded-lg border p-3 text-sm"
                  >
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-medium">{item.saleNumber || `Vente ${item.saleId}`}</span>
                        <Badge variant={item.status === 'synced' ? 'success' : 'warning'}>
                          {item.status === 'synced' ? 'Certifié DGI' : 'En attente'}
                        </Badge>
                      </div>
                      {item.codeMecefDgi && (
                        <p className="font-mono text-xs text-gray-500 dark:text-gray-400">
                          Code MECeF/DGI : {item.codeMecefDgi}
                        </p>
                      )}
                      {item.createdAt && (
                        <p className="text-xs text-gray-500 dark:text-gray-400">
                          {formatDateTime(item.createdAt)}
                        </p>
                      )}
                    </div>
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => handlePrintQueuedReceipt(item)}
                    >
                      <Printer className="w-4 h-4 mr-2" />
                      {item.status === 'synced' ? 'Imprimer le ticket certifié' : 'Imprimer le ticket provisoire'}
                    </Button>
                  </div>
                ))}
              </CardContent>
            </Card>
          )}

          {isCashLoading ? (
            <Skeleton className="h-28 w-full" />
          ) : hasOpenCashSession && cashSession ? (
            <div className="space-y-4">
              <div className="rounded-lg border border-gray-200 dark:border-gray-700 p-4 space-y-1 text-sm">
                <p className="font-medium">Session de caisse ouverte</p>
                <p className="text-gray-600 dark:text-gray-400">
                  <Unlock className="w-4 h-4 inline mr-1" />
                  Ouverte le {formatDateTime(cashSession.opening_at)} · Caissier : {cashSession.user_name}
                </p>
                <p className="text-xs text-gray-500 dark:text-gray-400">
                  Les montants de contrôle (fonds initial, ventes théoriques, attendu,
                  écart) figurent uniquement dans le rapport de clôture.
                </p>
              </div>

              <div className="flex justify-end">
                <Button variant="danger" onClick={handleOpenCloseCashModal}>
                  <Lock className="w-4 h-4 mr-2" />
                  Clôturer la caisse
                </Button>
              </div>
            </div>
          ) : (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              <div className="space-y-2">
                <label className="text-sm font-medium">
                  Fonds de caisse initial <span className="text-danger-600">*</span>
                </label>
                <Input
                  type="number"
                  min="0"
                  step="0.01"
                  value={openingAmount}
                  onChange={(e) => setOpeningAmount(e.target.value)}
                  placeholder="Montant en espèces à l'ouverture"
                  leftIcon={<Wallet className="w-4 h-4" />}
                />
                <p className="text-xs text-gray-500 dark:text-gray-400">
                  Montant réellement présent dans le tiroir-caisse à l'ouverture.
                </p>
                <Button
                  className="w-full"
                  onClick={handleOpenCash}
                  disabled={openingAmount === '' || isOpeningCash}
                  isLoading={isOpeningCash}
                >
                  <Unlock className="w-4 h-4 mr-2" />
                  Ouvrir la caisse
                </Button>
              </div>

              <div className="space-y-2">
                <Alert variant="warning" className="flex items-start gap-2">
                  <AlertTriangle className="w-5 h-5 shrink-0" />
                  <span>
                    L'encaissement est bloqué tant que la caisse n'est pas ouverte.
                  </span>
                </Alert>
                {cashSession && (
                  <div className="rounded-lg border border-gray-200 dark:border-gray-700 p-3 text-sm space-y-2">
                    <p className="font-medium">Dernière session clôturée</p>
                    <p className="text-gray-500 dark:text-gray-400">
                      {formatDateTime(cashSession.closing_at)}
                    </p>
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => {
                        setCashReport(cashSession)
                        openCashReportModal()
                      }}
                    >
                      <Receipt className="w-4 h-4 mr-2" />
                      Voir le rapport
                    </Button>
                  </div>
                )}
              </div>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Main Content */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Pending Sales Queue */}
        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <CardTitle>Ventes en Attente ({pendingSales.length})</CardTitle>
            <Button
              variant="outline"
              size="sm"
              onClick={fetchPendingSales}
            >
              <ArrowLeft className="w-4 h-4 mr-2" />
              Rafraîchir
            </Button>
          </CardHeader>
          <CardContent>
            {pendingSales.length === 0 ? (
              <div className="text-center py-12">
                <Clock className="w-16 h-16 mx-auto text-gray-300 mb-4" />
                <p className="text-gray-500">Aucune vente en attente</p>
                <p className="text-sm text-gray-400 mt-2">
                  Les ventes apparaîtront ici lorsqu'elles seront envoyées
                </p>
              </div>
            ) : (
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>N° Vente</TableHead>
                    <TableHead>Date</TableHead>
                    <TableHead>Produits</TableHead>
                    <TableHead>À encaisser</TableHead>
                    <TableHead className="text-right">Actions</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {pendingSales.map((sale) => (
                    <TableRow
                      key={sale.id}
                      className="cursor-pointer hover:bg-gray-50 dark:hover:bg-gray-800"
                      onClick={() => handleSelectSale(sale)}
                    >
                      <TableCell>
                        <Badge variant="primary" className="font-mono">
                          {sale.sale_number || `SALE-${sale.id}`}
                        </Badge>
                      </TableCell>
                      <TableCell>
                        {formatDate(sale.created_at || sale.date)}
                      </TableCell>
                      <TableCell>
                        {sale.item_count ?? sale.items?.length ?? 0}
                      </TableCell>
                      <TableCell>
                        <span className="font-medium text-primary-600 dark:text-primary-400">
                          {formatCurrency(getAmountDue(sale))}
                        </span>
                      </TableCell>
                      <TableCell className="text-right">
                        <Button
                          variant="outline"
                          size="sm"
                          disabled={!hasOpenCashSession}
                          title={!hasOpenCashSession ? 'Ouvrez la caisse pour encaisser' : undefined}
                        >
                          <CreditCard className="w-4 h-4 mr-2" />
                          Encaisser
                        </Button>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            )}
          </CardContent>
        </Card>

        {/* Selected Sale Details / Cashier Panel */}
        <Card>
          <CardHeader>
            <CardTitle>
              {selectedSale ? `Vente #${selectedSale.sale_number || selectedSale.id}` : 'Sélectionnez une vente'}
            </CardTitle>
            {selectedSale && (
              <CardDescription>
                {selectedSale.items?.length || selectedSale.item_count || 0} produit(s) - à encaisser {formatCurrency(saleTotal)}
              </CardDescription>
            )}
          </CardHeader>
          <CardContent>
            {selectedSale ? (
              <div className="space-y-4">
                {/* Sale Items */}
                <div>
                  <h4 className="text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
                    Détails de la vente
                  </h4>
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>Produit</TableHead>
                        <TableHead>Qté</TableHead>
                        <TableHead>Prix</TableHead>
                        <TableHead className="text-right">Total</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {selectedSale.items?.map((item, index) => {
                        const key = String(item.product_id ?? item.id ?? index)
                        const required = requiredByProduct[key] || Number(item.quantity || 0)
                        const checked = required > 0 && (scannedByProduct[key] || 0) >= required
                        return (
                          <TableRow key={item.id ?? index}>
                            <TableCell>
                              <div className="flex items-start gap-2">
                                {checked ? (
                                  <CheckCircle2 className="w-4 h-4 text-success-600 mt-0.5 shrink-0" />
                                ) : (
                                  <Circle className="w-4 h-4 text-gray-300 mt-0.5 shrink-0" />
                                )}
                                <div className="flex flex-col">
                                  <span className="font-medium text-sm">
                                    {item.product_name || item.name}
                                    {item.sale_unit === 'bulk' && (
                                      <Badge variant="primary" size="xs" className="ml-2">Vrac</Badge>
                                    )}
                                  </span>
                                  <span className="text-xs text-gray-500">
                                    Code-barres: {item.batch_barcode || item.product_barcode || '—'}
                                  </span>
                                  <span className="text-xs text-gray-500">
                                    Lot: {item.batch_number || '—'} · Rayon: {item.batch_location || '—'}
                                  </span>
                                </div>
                              </div>
                            </TableCell>
                            <TableCell>{item.quantity}</TableCell>
                            <TableCell>
                              {formatCurrency(item.unit_price || 0)}
                            </TableCell>
                            <TableCell className="text-right">
                              {formatCurrency((item.unit_price || 0) * (item.quantity || 1))}
                            </TableCell>
                          </TableRow>
                        )
                      })}
                    </TableBody>
                  </Table>
                </div>

                {/* Contrôle des produits par code-barres */}
                <div className="rounded-lg border border-gray-200 dark:border-gray-700 p-3 space-y-3">
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <ScanLine className="w-4 h-4 text-primary-600" />
                      <h4 className="text-sm font-medium text-gray-700 dark:text-gray-300">
                        Contrôle des produits
                      </h4>
                    </div>
                    <Badge variant={isScanComplete ? 'success' : 'warning'}>
                      {totalScanned}/{totalRequired}
                    </Badge>
                  </div>

                  <p className="text-xs text-gray-500 dark:text-gray-400">
                    Scannez ou saisissez le code-barres du lot (code produit + numéro
                    de lot, tel qu'imprimé sur l'étiquette) pour vérifier que les
                    articles sortis correspondent bien à la vente.
                  </p>

                  <form onSubmit={handleScanSubmit} className="flex gap-2">
                    <Input
                      ref={scanInputRef}
                      value={scanCode}
                      onChange={(e) => setScanCode(e.target.value)}
                      placeholder="Scanner ou saisir le code-barres..."
                      leftIcon={<Barcode className="w-4 h-4" />}
                      autoComplete="off"
                      autoFocus
                    />
                    <Button type="submit" variant="outline" disabled={!scanCode.trim()}>
                      Valider
                    </Button>
                  </form>

                  {scanFeedback && (
                    <p className={cn(
                      'text-xs',
                      scanFeedback.type === 'error' && 'text-danger-600 dark:text-danger-400',
                      scanFeedback.type === 'warning' && 'text-warning-600 dark:text-warning-400',
                      scanFeedback.type === 'success' && 'text-success-600 dark:text-success-400',
                      scanFeedback.type === 'info' && 'text-primary-600 dark:text-primary-400'
                    )}>
                      {scanFeedback.message}
                    </p>
                  )}

                  {lastScanned && (
                    <div className="rounded-md bg-gray-50 dark:bg-gray-800 p-2 text-xs text-gray-600 dark:text-gray-300">
                      <span className="font-medium">Dernier produit :</span> {lastScanned.name}
                      {lastScanned.barcode ? ` · Code-barres: ${lastScanned.barcode}` : ''}
                      {lastScanned.batchNumber ? ` · Lot: ${lastScanned.batchNumber}` : ''}
                      {' · '}
                      <span className="inline-flex items-center gap-1 font-medium">
                        <MapPin className="w-3 h-3" />
                        Rayon: {lastScanned.location || '—'}
                      </span>
                    </div>
                  )}

                  <div className="space-y-2">
                    {(selectedSale.items || []).map((item, index) => {
                      const key = String(item.product_id ?? item.id ?? index)
                      const required = requiredByProduct[key] || Number(item.quantity || 0)
                      const scanned = Math.min(scannedByProduct[key] || 0, required)
                      const checked = required > 0 && scanned >= required
                      return (
                        <div
                          key={`scan-${key}-${index}`}
                          className={cn(
                            'flex items-start justify-between gap-3 rounded-md border p-2',
                            checked
                              ? 'border-success-300 bg-success-50/60 dark:bg-success-900/10'
                              : 'border-gray-200 dark:border-gray-700'
                          )}
                        >
                          <div className="flex items-start gap-2 min-w-0">
                            {checked ? (
                              <CheckCircle2 className="w-4 h-4 text-success-600 mt-0.5 shrink-0" />
                            ) : (
                              <Circle className="w-4 h-4 text-gray-400 mt-0.5 shrink-0" />
                            )}
                            <div className="min-w-0">
                              <p className="text-sm font-medium truncate">
                                {item.product_name || item.name}
                                {item.sale_unit === 'bulk' && (
                                  <Badge variant="primary" size="xs" className="ml-2">Vrac</Badge>
                                )}
                              </p>
                              <p className="text-xs text-gray-500 dark:text-gray-400">
                                Code-barres: {item.product_barcode || '—'}
                              </p>
                              <p className="text-xs text-gray-500 dark:text-gray-400">
                                Lot: {item.batch_number || '—'} · Rayon: {item.batch_location || '—'}
                              </p>
                            </div>
                          </div>
                          <div className="flex items-center gap-2 shrink-0">
                            <span className="text-xs font-medium">{scanned}/{required}</span>
                            {!checked && !item.product_barcode && (
                              <Button
                                variant="outline"
                                size="sm"
                                className="h-7 px-2"
                                onClick={() => handleValidateItemManually(item)}
                              >
                                Valider
                              </Button>
                            )}
                          </div>
                        </div>
                      )
                    })}
                  </div>

                  {selectedSale.items?.length === 0 && (
                    <Alert variant="warning">
                      <span className="text-sm">
                        Détail des articles indisponible : impossible de contrôler les produits.
                      </span>
                    </Alert>
                  )}

                  {!isScanComplete && selectedSale.items?.length > 0 && (
                    <p className="text-xs text-gray-500 dark:text-gray-400">
                      Le paiement sera débloqué lorsque tous les produits auront été contrôlés.
                    </p>
                  )}
                </div>

                <Separator />

                {/* Totals */}
                <div className="space-y-2">
                  <div className="flex items-center justify-between text-sm">
                    <span>Sous-total:</span>
                    <span>{formatCurrency(Number(selectedSale.subtotal ?? saleTotal))}</span>
                  </div>
                  {selectedSale.tax_amount && (
                    <div className="flex items-center justify-between text-sm">
                      <span>TVA:</span>
                      <span>{formatCurrency(selectedSale.tax_amount)}</span>
                    </div>
                  )}
                  {Number(selectedSale.discount ?? 0) > 0 && (
                    <div className="flex items-center justify-between text-sm">
                      <span>Remise:</span>
                      <span className="text-danger-600 dark:text-danger-400">
                        -{formatCurrency(Number(selectedSale.discount))}
                      </span>
                    </div>
                  )}
                  {selectedSale.is_insurance_sale && (
                    <>
                      <div className="flex items-center justify-between text-sm">
                        <span>Facture (total):</span>
                        <span>{formatCurrency(getInvoiceTotal(selectedSale))}</span>
                      </div>
                      <div className="flex items-center justify-between text-sm">
                        <span>Part assureur:</span>
                        <span>{formatCurrency(Number(selectedSale.insurance_amount ?? 0))}</span>
                      </div>
                      <div className="flex items-center justify-between text-sm">
                        <span>Reste à charge client:</span>
                        <span>{formatCurrency(Number(selectedSale.patient_amount ?? saleTotal))}</span>
                      </div>
                    </>
                  )}
                  <div className="flex items-center justify-between font-bold text-lg">
                    <span>{selectedSale.is_insurance_sale ? 'À encaisser:' : 'Total:'}</span>
                    <span className="text-primary-600 dark:text-primary-400">
                      {formatCurrency(saleTotal)}
                    </span>
                  </div>
                </div>

                <Separator />

                {/* Payment Form */}
                <div className="space-y-4">
                  <h4 className="text-sm font-medium text-gray-700 dark:text-gray-300">
                    Paiement
                  </h4>
                  
                  <Select
                    value={paymentMethod}
                    onChange={setPaymentMethod}
                    options={paymentMethods.map(method => ({
                      value: method.value,
                      label: method.label,
                      icon: method.icon
                    }))}
                    placeholder="Sélectionnez un mode de paiement"
                  />

                  <div className="space-y-2">
                    <div className="flex items-center justify-between">
                      <label className="text-sm font-medium">
                        Montant payé
                      </label>
                      <span className="text-sm text-gray-500">
                        {selectedSale.is_insurance_sale ? 'À encaisser' : 'Total'}: {formatCurrency(saleTotal)}
                      </span>
                    </div>
                    <Input
                      type="number"
                      value={amountPaid}
                      onChange={(e) => setAmountPaid(e.target.value)}
                      placeholder="Montant payé"
                      leftIcon={<Banknote className="w-4 h-4" />}
                    />
                  </div>

                  {amountPaid && (
                    <div className="flex items-center justify-between text-sm">
                      <span>Monnaie à rendre:</span>
                      <span className={cn(
                        calculateChange() >= 0 
                          ? 'text-success-600 dark:text-success-400' 
                          : 'text-danger-600 dark:text-danger-400'
                      )}>
                        {formatCurrency(Math.abs(calculateChange()))}
                      </span>
                    </div>
                  )}

                  <Button
                    className="w-full"
                    onClick={handleProcessPayment}
                    disabled={isLoading || !amountPaid || !isScanComplete || !hasOpenCashSession}
                    isLoading={isLoading}
                  >
                    <Check className="w-4 h-4 mr-2" />
                    Valider le Paiement
                  </Button>
                  {!hasOpenCashSession && (
                    <p className="text-xs text-center text-danger-600 dark:text-danger-400">
                      Ouvrez la caisse avec un fonds initial pour débloquer l'encaissement.
                    </p>
                  )}
                  {hasOpenCashSession && !isScanComplete && (
                    <p className="text-xs text-center text-gray-500 dark:text-gray-400">
                      Contrôlez d'abord tous les produits par code-barres pour débloquer le paiement.
                    </p>
                  )}
                </div>
              </div>
            ) : (
              <div className="text-center py-8">
                <CreditCard className="w-12 h-12 mx-auto text-gray-300 mb-2" />
                <p className="text-sm text-gray-500">
                  Sélectionnez une vente pour commencer l'encaissement
                </p>
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Close Cash Modal : rapport de synthèse avant clôture */}
      <Modal isOpen={isCloseCashOpen} onClose={closeCloseCashModal} size="lg">
        <ModalHeader>
          <div className="flex items-center gap-2">
            <Lock className="w-5 h-5 text-danger-600" />
            <span>Clôture de caisse</span>
          </div>
        </ModalHeader>
        <ModalBody>
          {cashSession && (
            <div className="space-y-4">
              <div className="rounded-lg bg-gray-50 dark:bg-gray-800 p-4 space-y-2 text-sm">
                <div className="flex items-center justify-between">
                  <span className="text-gray-500">Ouverture</span>
                  <span className="font-medium">{formatDateTime(cashSession.opening_at)}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-gray-500">Caissier</span>
                  <span className="font-medium">{cashSession.user_name}</span>
                </div>
              </div>

              <div className="space-y-2">
                <label className="text-sm font-medium">
                  Montant final compté <span className="text-danger-600">*</span>
                </label>
                <Input
                  type="number"
                  min="0"
                  step="0.01"
                  value={closingAmount}
                  onChange={(e) => setClosingAmount(e.target.value)}
                  placeholder="Montant réellement compté en caisse"
                  leftIcon={<Banknote className="w-4 h-4" />}
                />
                <p className="text-xs text-gray-500 dark:text-gray-400">
                  Saisissez uniquement le montant total compté. Les montants de contrôle
                  (fonds initial, ventes théoriques, attendu, recette et écart) seront
                  calculés dans le rapport de clôture.
                </p>
              </div>

              <Alert variant="warning" className="flex items-start gap-2">
                <AlertTriangle className="w-5 h-5 shrink-0" />
                <span>
                  Une fois clôturée, cette session ne pourra plus recevoir de ventes.
                </span>
              </Alert>
            </div>
          )}
        </ModalBody>
        <ModalFooter>
          <Button variant="outline" onClick={closeCloseCashModal}>
            Annuler
          </Button>
          <Button
            variant="danger"
            onClick={handleCloseCash}
            disabled={!countedValid || isClosingCash}
            isLoading={isClosingCash}
          >
            <Lock className="w-4 h-4 mr-2" />
            Clôturer et générer le rapport
          </Button>
        </ModalFooter>
      </Modal>

      {/* Cash Closing Report Modal */}
      <Modal isOpen={isCashReportOpen} onClose={closeCashReportModal} size="lg">
        <ModalHeader>
          <div className="flex items-center gap-2">
            <Receipt className="w-5 h-5 text-primary-600" />
            <span>Rapport de clôture de caisse</span>
          </div>
        </ModalHeader>
        <ModalBody>
          {cashReport && (
            <div className="space-y-4">
              <div className="text-center space-y-1">
                <CheckCircle2 className="w-12 h-12 mx-auto text-success-600" />
                <h3 className="text-lg font-semibold">Caisse clôturée</h3>
                <p className="text-sm text-gray-500 dark:text-gray-400">
                  Session #{cashReport.id} · {cashReport.user_name}
                </p>
              </div>

              <div className="rounded-lg bg-gray-50 dark:bg-gray-800 p-4 space-y-2 text-sm">
                <div className="flex items-center justify-between">
                  <span className="text-gray-500">Ouverture horodatée</span>
                  <span className="font-medium">{formatDateTime(cashReport.opening_at)}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-gray-500">Clôture horodatée</span>
                  <span className="font-medium">{formatDateTime(cashReport.closing_at)}</span>
                </div>
                <Separator />
                <div className="flex items-center justify-between">
                  <span className="text-gray-500">Fonds de caisse initial</span>
                  <span className="font-medium">{formatCurrency(cashReport.opening_amount)}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-gray-500">Montant final compté</span>
                  <span className="font-medium">{formatCurrency(cashReport.closing_amount)}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-gray-500">
                    Ventes théoriques espèces ({cashReport.cash_sales_count})
                  </span>
                  <span className="font-medium">{formatCurrency(cashReport.cash_sales)}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-gray-500">
                    Ventes tous modes ({cashReport.sales_count})
                  </span>
                  <span className="font-medium">{formatCurrency(cashReport.total_sales)}</span>
                </div>
                <Separator />
                <div className="flex items-center justify-between">
                  <span className="text-gray-500">Attendu en caisse</span>
                  <span className="font-medium">{formatCurrency(cashReport.expected_cash)}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-gray-500">Recette réelle (compté − fonds)</span>
                  <span className="font-semibold">{formatCurrency(cashReport.actual_revenue)}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="font-medium">Écart constaté</span>
                  <span className={cn(
                    'font-semibold',
                    Number(cashReport.difference || 0) === 0
                      ? 'text-success-600 dark:text-success-400'
                      : 'text-danger-600 dark:text-danger-400'
                  )}>
                    {formatCurrency(cashReport.difference || 0)}
                  </span>
                </div>
              </div>

              <Alert
                variant={Number(cashReport.difference || 0) === 0 ? 'success' : 'danger'}
                className="flex items-start gap-2"
              >
                {Number(cashReport.difference || 0) === 0 ? (
                  <CheckCircle2 className="w-5 h-5 shrink-0" />
                ) : (
                  <AlertTriangle className="w-5 h-5 shrink-0" />
                )}
                <span>
                  {Number(cashReport.difference || 0) === 0
                    ? 'Caisse équilibrée : aucun écart constaté.'
                    : Number(cashReport.difference || 0) > 0
                      ? `Excédent de ${formatCurrency(cashReport.difference)} en caisse.`
                      : `Manquant de ${formatCurrency(Math.abs(Number(cashReport.difference || 0)))} en caisse.`}
                </span>
              </Alert>
            </div>
          )}
        </ModalBody>
        <ModalFooter>
          <Button variant="outline" onClick={closeCashReportModal}>
            Fermer
          </Button>
          <Button onClick={handlePrintCashReport}>
            <Printer className="w-4 h-4 mr-2" />
            Imprimer le rapport
          </Button>
        </ModalFooter>
      </Modal>

      {/* Version imprimable du rapport de clôture (masquée à l'écran) */}
      {cashReport && createPortal(
        <div id="cash-report-print" className="cash-report-print">
          <div className="report-header">
            <h1>{pharmacy.name}</h1>
            <h2>Rapport de clôture de caisse</h2>
            {pharmacy.address && <p>{pharmacy.address}</p>}
            {pharmacy.phone && <p>Tél. {pharmacy.phone}</p>}
            <p>
              Session #{cashReport.id} · {cashReport.user_name}
            </p>
            <p>
              Généré le {formatDateTime(new Date().toISOString())}
            </p>
          </div>

          <table>
            <tbody>
              <tr>
                <th>Ouverture horodatée</th>
                <td>{formatDateTime(cashReport.opening_at)}</td>
              </tr>
              <tr>
                <th>Clôture horodatée</th>
                <td>{formatDateTime(cashReport.closing_at)}</td>
              </tr>
              <tr>
                <th>Fonds de caisse initial</th>
                <td className="amount">{formatCurrency(cashReport.opening_amount)}</td>
              </tr>
              <tr>
                <th>Montant final compté</th>
                <td className="amount">{formatCurrency(cashReport.closing_amount)}</td>
              </tr>
              <tr>
                <th>Ventes théoriques espèces ({cashReport.cash_sales_count})</th>
                <td className="amount">{formatCurrency(cashReport.cash_sales)}</td>
              </tr>
              <tr>
                <th>Ventes tous modes ({cashReport.sales_count})</th>
                <td className="amount">{formatCurrency(cashReport.total_sales)}</td>
              </tr>
              <tr>
                <th>Attendu en caisse</th>
                <td className="amount">{formatCurrency(cashReport.expected_cash)}</td>
              </tr>
              <tr>
                <th>Recette réelle (compté − fonds)</th>
                <td className="amount">{formatCurrency(cashReport.actual_revenue)}</td>
              </tr>
              <tr>
                <th>Écart constaté</th>
                <td className="amount">{formatCurrency(cashReport.difference || 0)}</td>
              </tr>
            </tbody>
          </table>

          <p className="report-footer">
            {Number(cashReport.difference || 0) === 0
              ? 'Caisse équilibrée : aucun écart constaté.'
              : Number(cashReport.difference || 0) > 0
                ? `Excédent de ${formatCurrency(cashReport.difference)} en caisse.`
                : `Manquant de ${formatCurrency(Math.abs(Number(cashReport.difference || 0)))} en caisse.`}
          </p>
        </div>,
        document.body
      )}

      {/* Receipt Modal */}
      <Modal isOpen={isReceiptModalOpen} onClose={closeReceiptModal} size="lg">
        <ModalHeader>
          <div className="flex items-center gap-2">
            <Receipt className="w-5 h-5 text-primary-600" />
            <span>Ticket de Caisse</span>
          </div>
        </ModalHeader>
        <ModalBody>
          {receipt && (
            <div className="space-y-4">
              {/* Receipt Header */}
              <div className="text-center">
                <h3 className="font-bold text-lg">{pharmacy.name}</h3>
                {pharmacy.address && (
                  <p className="text-xs text-gray-500">{pharmacy.address}</p>
                )}
                {pharmacy.phone && (
                  <p className="text-xs text-gray-500">Tél. {pharmacy.phone}</p>
                )}
                <p className="text-sm text-gray-500">
                  Ticket de caisse
                </p>
                <p className="text-xs text-gray-400">
                  {formatDateTime(receipt.payment_date || receipt.created_at || new Date())}
                </p>
              </div>

              {receipt.emecef?.code_mecef_dgi ? (
                <Alert variant="success" className="space-y-1">
                  <div className="flex items-center gap-2 font-medium">
                    <ShieldCheck className="w-4 h-4" />
                    Facture normalisée certifiée par la DGI
                  </div>
                  <p className="font-mono text-xs">
                    Code MECeF/DGI : {receipt.emecef.code_mecef_dgi}
                  </p>
                  {receipt.emecef.nim && (
                    <p className="text-xs">NIM : {receipt.emecef.nim}</p>
                  )}
                  {receipt.emecef.counters && (
                    <p className="text-xs">Compteurs : {receipt.emecef.counters}</p>
                  )}
                  {receipt.emecef.date_time && (
                    <p className="text-xs">Date DGI : {receipt.emecef.date_time}</p>
                  )}
                </Alert>
              ) : (
                <Alert variant="warning">
                  <div className="space-y-1">
                    <p className="font-medium">Certification e-MECeF en attente</p>
                    <p className="text-xs">
                      Le ticket imprimé est provisoire : il ne comporte ni code MECeF/DGI ni QR code
                      officiel tant que la DGI n’a pas confirmé la facture.
                    </p>
                    {receipt.emecef?.error_desc && (
                      <p className="text-xs italic">{receipt.emecef.error_desc}</p>
                    )}
                  </div>
                </Alert>
              )}

              <Separator />

              {/* Receipt Details */}
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-sm">N° Vente:</span>
                  <span className="font-mono text-sm">{receipt.sale_number}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-sm">Caissier:</span>
                  <span className="text-sm">{receipt.cashier || user?.username}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-sm">Client:</span>
                  <span className="text-sm">{receipt.customer_name || 'Anonyme'}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-sm">Mode de paiement:</span>
                  <span className="text-sm">
                    {getPaymentMethodLabel(receipt.payment_method)}
                  </span>
                </div>
              </div>

              <Separator />

              {/* Items */}
              <div>
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead className="text-sm">Produit</TableHead>
                      <TableHead className="text-sm text-center">Qté</TableHead>
                      <TableHead className="text-sm text-right">Prix</TableHead>
                      <TableHead className="text-sm text-right">Total</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {receipt.items?.map((item, index) => (
                      <TableRow key={index}>
                        <TableCell className="text-sm">
                          <div className="flex flex-col">
                            <span>
                              {item.product_name || item.name}
                              {item.sale_unit === 'bulk' && ' (vrac)'}
                            </span>
                            {item.batch_number && (
                              <span className="text-xs text-gray-500">
                                Lot: {item.batch_number}
                              </span>
                            )}
                          </div>
                        </TableCell>
                        <TableCell className="text-sm text-center">{item.quantity}</TableCell>
                        <TableCell className="text-sm text-right">
                          {formatCurrency(item.unit_price || 0)}
                        </TableCell>
                        <TableCell className="text-sm text-right">
                          {formatCurrency((item.unit_price || 0) * (item.quantity || 1))}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>

              <Separator />

              {/* Totals */}
              <div className="space-y-1">
                <div className="flex items-center justify-between">
                  <span className="text-sm">Sous-total:</span>
                  <span className="text-sm">{formatCurrency(receipt.subtotal || receipt.total_amount || 0)}</span>
                </div>
                {Number(receipt.tax_amount ?? 0) > 0 && (
                  <div className="flex items-center justify-between">
                    <span className="text-sm">TVA:</span>
                    <span className="text-sm">{formatCurrency(receipt.tax_amount)}</span>
                  </div>
                )}
                {Number(receipt.discount_amount ?? 0) > 0 && (
                  <div className="flex items-center justify-between">
                    <span className="text-sm">Remise:</span>
                    <span className="text-sm text-danger-600 dark:text-danger-400">
                      -{formatCurrency(receipt.discount_amount)}
                    </span>
                  </div>
                )}
                {receipt.is_insurance_sale && (
                  <>
                    <div className="flex items-center justify-between">
                      <span className="text-sm">Facture (total):</span>
                      <span className="text-sm">{formatCurrency(receipt.invoice_total || 0)}</span>
                    </div>
                    <div className="flex items-center justify-between">
                      <span className="text-sm">Part assureur:</span>
                      <span className="text-sm">{formatCurrency(receipt.insurance_amount || 0)}</span>
                    </div>
                  </>
                )}
                <div className="flex items-center justify-between font-bold">
                  <span>{receipt.is_insurance_sale ? 'Encaissé (part client):' : 'Total:'}</span>
                  <span>{formatCurrency(receipt.total_amount || 0)}</span>
                </div>
                {receipt.change != null && (
                  <div className="flex items-center justify-between">
                    <span className="text-sm">Monnaie rendue:</span>
                    <span className="text-sm text-success-600 dark:text-success-400">
                      {formatCurrency(receipt.change)}
                    </span>
                  </div>
                )}
              </div>
            </div>
          )}
        </ModalBody>
        <ModalFooter>
          <Button variant="outline" onClick={closeReceiptModal}>
            Fermer
          </Button>
          {!receipt?.emecef?.code_mecef_dgi && (
            <Button
              variant="outline"
              onClick={handleRetryEmecef}
              isLoading={isIssuingEmecef}
            >
              <RefreshCw className="w-4 h-4 mr-2" />
              Certifier auprès de la DGI
            </Button>
          )}
          <Button
            onClick={handlePrintReceipt}
            isLoading={isPrinting}
          >
            <Printer className="w-4 h-4 mr-2" />
            Imprimer
          </Button>
        </ModalFooter>
      </Modal>
    </div>
  )
}

export default CashierPage
