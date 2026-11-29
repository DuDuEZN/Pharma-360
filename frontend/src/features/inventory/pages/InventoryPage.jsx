import React, { useState, useEffect, useCallback, useMemo } from 'react'
import { Package, Search, Plus, Edit, Trash2, AlertTriangle, CheckCircle, XCircle, Filter, Calendar, ArrowUp, ArrowDown, Warehouse, RefreshCw, DollarSign, FileText, History } from 'lucide-react'
import { useAuth } from '@/hooks/useAuth'
import { useDisclosure } from '@/hooks/useDisclosure'
import { useTable } from '@/hooks/useTable'
import api from '@/lib/api'
import inventoryApi from '../api'
import { useToast } from '@/components/common/Toast'
import { SearchSelect } from '@/components/common'
import { Card, CardHeader, CardTitle, CardDescription, CardContent, CardFooter } from '@/components/ui/card.jsx'
import { Button } from '@/components/ui/button.jsx'
import { Input } from '@/components/ui/input.jsx'
import { Select } from '@/components/ui/Select/Select'
import { Badge } from '@/components/ui/badge.jsx'
import { Table, TableHeader, TableBody, TableHead, TableRow, TableCell } from '@/components/ui/table.jsx'
import { Modal, ModalHeader, ModalBody, ModalFooter } from '@/components/ui/Modal'
import { Separator } from '@/components/ui/Separator'
import { Skeleton } from '@/components/ui/Skeleton'
import { Alert } from '@/components/ui/Alert'
import { DatePickerInput } from '@/components/ui/DatePicker'
import { cn, formatCurrency, formatDate } from '@/lib/utils'

/**
 * Inventory Management Page for Manager
 * FRNT-008: Session Gestionnaire - Gestion des stocks
 */
function InventoryPage() {
  const { user } = useAuth()
  const { addToast } = useToast()
  
  const isStockManager = user && (user.role === 'admin' || user.role === 'manager')
  
  const [products, setProducts] = useState([])
  const [batches, setBatches] = useState([])
  const [categories, setCategories] = useState([])
  const [suppliers, setSuppliers] = useState([])
  const [loading, setLoading] = useState(true)
  const [searchTerm, setSearchTerm] = useState('')
  const [filterStatus, setFilterStatus] = useState('all')
  const [filterCategory, setFilterCategory] = useState('all')
  const [filterLocation, setFilterLocation] = useState('all')
  const [filterDateStart, setFilterDateStart] = useState('')
  const [filterDateEnd, setFilterDateEnd] = useState(new Date().toISOString().slice(0, 10))
  const [selectedBatch, setSelectedBatch] = useState(null)
  const [selectedProduct, setSelectedProduct] = useState(null)
  const [productLoading, setProductLoading] = useState(false)
  const [formData, setFormData] = useState({
    product_id: '',
    batch_number: '',
    expiry_date: '',
    quantity: '',
    cost_price: '',
    selling_price: '',
    location: '',
    supplier_id: ''
  })
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [deleteBatchId, setDeleteBatchId] = useState(null)
  const [importing, setImporting] = useState(false)
  const [expiredHistory, setExpiredHistory] = useState([])
  const [historyLoading, setHistoryLoading] = useState(false)
  const [isHistoryOpen, setIsHistoryOpen] = useState(false)

  const {
    isOpen: isBatchModalOpen,
    onOpen: openBatchModal,
    onClose: closeBatchModal
  } = useDisclosure()

  const {
    isOpen: isEditModalOpen,
    onOpen: openEditModal,
    onClose: closeEditModal
  } = useDisclosure()

  const {
    isOpen: isDeleteModalOpen,
    onOpen: openDeleteModal,
    onClose: closeDeleteModal
  } = useDisclosure()

  const {
    isOpen: isProductModalOpen,
    onOpen: openProductModal,
    onClose: closeProductModal
  } = useDisclosure()

  const statusOptions = [
    { value: 'all', label: 'Tous' },
    { value: 'low', label: 'Stock Faible' },
    { value: 'rupture', label: 'Rupture' },
    { value: 'expiring', label: 'Péremption Proche' },
    { value: 'expired', label: 'Périmé' },
  ]

  // Fetch products, batches and suppliers
  const fetchInventory = useCallback(async () => {
    try {
      setLoading(true)
      
      // Fetch products
      const productsResponse = await api.get('/products', {
        params: { 
          page: 1, 
          page_size: 100,
          is_active: true 
        }
      })
      setProducts(productsResponse.data.products || [])
      
      // Fetch categories (pour le filtre déroulant)
      try {
        const categoriesResponse = await api.get('/products/categories')
        setCategories(categoriesResponse.data.categories || [])
      } catch (e) {
        setCategories([])
      }
      
      // Fetch batches
      const batchesResponse = await api.get('/batches', {
        params: { 
          page: 1, 
          page_size: 100
        }
      })
      setBatches(batchesResponse.data.batches || [])
      
      // Fetch suppliers
      const suppliersResponse = await api.get('/suppliers', {
        params: { page: 1, page_size: 100 }
      })
      setSuppliers(suppliersResponse.data.suppliers || [])
      
    } catch (err) {
      addToast({
        type: 'error',
        title: 'Erreur',
        message: 'Échec du chargement de l\'inventaire'
      })
    } finally {
      setLoading(false)
    }
  }, [addToast])

  useEffect(() => {
    fetchInventory()
  }, [fetchInventory])

  // Filter batches based on search and status
  const filteredBatches = useMemo(() => {
    return batches.filter(batch => {
      const matchesSearch = !searchTerm || (
        (batch.product_name && batch.product_name.toLowerCase().includes(searchTerm.toLowerCase())) ||
        (batch.batch_number && batch.batch_number.toLowerCase().includes(searchTerm.toLowerCase())) ||
        (batch.location && batch.location.toLowerCase().includes(searchTerm.toLowerCase()))
      )

      const matchesStatus = filterStatus === 'all' ||
        (filterStatus === 'low' && batch.quantity < 10 && batch.quantity > 0) ||
        (filterStatus === 'rupture' && (batch.quantity === 0 || batch.quantity === null)) ||
        (filterStatus === 'expiring' && batch.is_expiring_soon) ||
        (filterStatus === 'expired' && batch.is_expired)

      const product = products.find(p => String(p.id) === String(batch.product_id))
      const matchesCategory = filterCategory === 'all' || String(product?.category_id) === String(filterCategory)

      const matchesLocation = filterLocation === 'all' || (batch.location || '') === filterLocation

      const batchDate = batch.received_date || batch.created_at
      const matchesDate = (!filterDateStart && !filterDateEnd) || !batchDate || (
        (!filterDateStart || new Date(batchDate) >= new Date(filterDateStart)) &&
        (!filterDateEnd || new Date(batchDate) <= new Date(filterDateEnd + 'T23:59:59'))
      )

      return matchesSearch && matchesStatus && matchesCategory && matchesLocation && matchesDate
    })
  }, [batches, products, searchTerm, filterStatus, filterCategory, filterLocation, filterDateStart, filterDateEnd])

  // Pagination sur la liste filtrée (pour que les filtres s'appliquent réellement).
  const {
    paginatedData: paginatedBatches,
    handleSearch,
    handlePageChange,
    totalPages,
    currentPage
  } = useTable(filteredBatches, {
    searchKeys: ['product_name', 'batch_number', 'location', 'supplier_name'],
    initialPageSize: 10
  })

  useEffect(() => {
    handleSearch()
  }, [searchTerm, filterStatus, filterCategory, filterLocation, filterDateStart, filterDateEnd])

  // Options de filtre dérivées
  const categoryOptions = useMemo(() => {
    if (categories.length > 0) {
      return [{ value: 'all', label: 'Toutes les catégories' }, ...categories.map(c => ({ value: String(c.id), label: c.name }))]
    }
    const map = new Map()
    products.forEach(p => {
      if (p.category_id && p.category?.name) map.set(String(p.category_id), p.category.name)
    })
    return [{ value: 'all', label: 'Toutes les catégories' }, ...Array.from(map, ([v,l]) => ({ value: v, label: l }))]
  }, [categories, products])

  const locationOptions = useMemo(() => {
    const set = new Set(batches.map(b => b.location).filter(Boolean))
    return [{ value: 'all', label: 'Tous les rayons' }, ...Array.from(set).map(l => ({ value: l, label: l }))]
  }, [batches])

  // Unités de vrac disponibles (lots reconditionnés à l'unité)
  const totalBulkUnits = useMemo(
    () => batches.reduce((sum, b) => sum + Number(b.bulk_quantity || 0), 0),
    [batches]
  )

  // Calculate stock status
  const getStockStatus = (batch) => {
    if (batch.is_expired) return { label: 'Périmé', variant: 'danger' }
    if (batch.is_expiring_soon) return { label: 'Péremption proche', variant: 'warning' }
    if (batch.quantity < 10) return { label: 'Stock faible', variant: 'warning' }
    if (batch.quantity === 0) return { label: 'Rupture', variant: 'danger' }
    return { label: 'OK', variant: 'success' }
  }

  // Calculate days until expiry
  const getDaysUntilExpiry = (expiryDate) => {
    if (!expiryDate) return null
    const expiry = new Date(expiryDate)
    const today = new Date()
    const diffTime = expiry - today
    const diffDays = Math.ceil(diffTime / (1000 * 60 * 60 * 24))
    return diffDays
  }

  const handleInputChange = (e) => {
    const { name, value } = e.target
    setFormData(prev => ({
      ...prev,
      [name]: value
    }))
  }

  const handleSelectChange = (name, value) => {
    setFormData(prev => ({
      ...prev,
      [name]: value
    }))
  }

  // Fiche produit : lots, quantités et prix de vente.
  const openProductDetails = async (productId) => {
    if (!productId) return
    setSelectedProduct(null)
    setProductLoading(true)
    openProductModal()
    try {
      const response = await api.get(`/products/${productId}`)
      setSelectedProduct(response.data)
    } catch (err) {
      addToast({
        type: 'error',
        title: 'Erreur',
        message: 'Impossible de charger la fiche produit'
      })
    } finally {
      setProductLoading(false)
    }
  }

  // Handle form submission
  const handleSubmit = async (e) => {
    e.preventDefault()
    if (!formData.product_id || !formData.batch_number || !formData.quantity) {
      addToast({
        type: 'error',
        title: 'Champs requis',
        message: 'Veuillez remplir tous les champs obligatoires'
      })
      return
    }
    
    setIsSubmitting(true)
    try {
      await api.post('/batches', formData)
      addToast({
        type: 'success',
        title: 'Lot ajouté',
        message: `Le lot ${formData.batch_number} a été ajouté avec succès`
      })
      closeBatchModal()
      setFormData({
        product_id: '',
        batch_number: '',
        expiry_date: '',
        quantity: '',
        cost_price: '',
        selling_price: '',
        location: '',
        supplier_id: ''
      })
      fetchInventory()
    } catch (err) {
      addToast({
        type: 'error',
        title: 'Erreur',
        message: err.response?.data?.message || 'Échec de l\'ajout du lot'
      })
    } finally {
      setIsSubmitting(false)
    }
  }

  // Handle update
  const handleUpdate = async (e) => {
    e.preventDefault()
    if (!selectedBatch || !formData.batch_number || !formData.quantity) return
    
    setIsSubmitting(true)
    try {
      await api.put(`/batches/${selectedBatch.id}`, formData)
      addToast({
        type: 'success',
        title: 'Lot mis à jour',
        message: `Le lot ${formData.batch_number} a été mis à jour`
      })
      closeEditModal()
      fetchInventory()
    } catch (err) {
      addToast({
        type: 'error',
        title: 'Erreur',
        message: err.response?.data?.message || 'Échec de la mise à jour'
      })
    } finally {
      setIsSubmitting(false)
    }
  }

  // Handle delete
  const handleDelete = async () => {
    if (!deleteBatchId) return
    
    setIsSubmitting(true)
    try {
      await api.delete(`/batches/${deleteBatchId}`)
      addToast({
        type: 'success',
        title: 'Lot supprimé',
        message: 'Le lot a été supprimé avec succès'
      })
      closeDeleteModal()
      setDeleteBatchId(null)
      fetchInventory()
    } catch (err) {
      addToast({
        type: 'error',
        title: 'Erreur',
        message: err.response?.data?.message || 'Échec de la suppression'
      })
    } finally {
      setIsSubmitting(false)
    }
  }

  // ============ Stock Management (Gestionnaire + Admin) ============

  const handleRemoveExpired = async () => {
    if (!isStockManager) {
      addToast({
        type: 'error',
        title: 'Accès refusé',
        message: 'Seul le gestionnaire de stock peut retirer les produits périmés'
      })
      return
    }
    if (!window.confirm('Voulez-vous retirer tous les lots périmés du stock ?')) return

    setIsSubmitting(true)
    try {
      const response = await inventoryApi.removeExpired()
      addToast({
        type: 'success',
        title: 'Périmés retirés',
        message: `${response.data.batches_removed} lot(s) retiré(s), ${response.data.quantity_removed} unité(s)`
      })
      fetchInventory()
    } catch (err) {
      addToast({
        type: 'error',
        title: 'Erreur',
        message: err.response?.data?.message || 'Échec du retrait des périmés'
      })
    } finally {
      setIsSubmitting(false)
    }
  }

  const handleOpenExpiredHistory = async () => {
    setIsHistoryOpen(true)
    setHistoryLoading(true)
    try {
      const response = await inventoryApi.expiredHistory({ limit: 200 })
      setExpiredHistory(response.data.logs || [])
    } catch (err) {
      addToast({
        type: 'error',
        title: 'Erreur',
        message: 'Impossible de charger l\'historique des périmés'
      })
    } finally {
      setHistoryLoading(false)
    }
  }

  const handlePrintInventorySheet = () => {
    const rows = filteredBatches.map(b => {
      const p = products.find(x => String(x.id) === String(b.product_id))
      const conforming = Math.max(0, Number(b.quantity || 0))
      return `<tr>
        <td>${p?.name || ''}</td>
        <td>${p?.barcode || ''}</td>
        <td>${p?.category?.name || ''}</td>
        <td>${b.batch_number || ''}</td>
        <td>${b.location || ''}</td>
        <td style="text-align:center">${b.quantity || 0}</td>
        <td style="text-align:center">${b.bulk_quantity || 0}</td>
        <td>${b.expiry_date ? new Date(b.expiry_date).toLocaleDateString('fr-FR') : ''}</td>
      </tr>`
    }).join('')
    const html = `<!doctype html><html lang="fr"><head><meta charset="utf-8"><title>Fiche d'inventaire</title>
<style>
body{font-family:-apple-system,Segoe UI,Roboto,sans-serif;margin:24px;color:#111}
h1{font-size:18px;margin:0 0 4px}
p{margin:0 0 12px;color:#555;font-size:12px}
table{width:100%;border-collapse:collapse;font-size:11px}
th,td{border:1px solid #999;padding:5px 7px;text-align:left}
th{background:#f2f2f2}
@media print{body{margin:0}}
</style></head><body onload="window.print()">
<h1>Fiche d'inventaire</h1>
<p>Générée le ${new Date().toLocaleDateString('fr-FR')} — ${filteredBatches.length} lot(s)</p>
<table><thead><tr><th>Produit</th><th>Code-barres</th><th>Catégorie</th><th>Lot</th><th>Emplacement</th><th>Boîtes</th><th>Vrac</th><th>Péremption</th></tr></thead><tbody>${rows || '<tr><td colspan="8" style="text-align:center">Aucun lot</td></tr>'}</tbody></table>
</body></html>`
    const w = window.open('', '_blank')
    if (w) { w.document.write(html); w.document.close() }
  }

  const handleAdjustStock = async () => {
    if (!adjustBatchId) return

    setIsSubmitting(true)
    try {
      await inventoryApi.adjust({
        batch_id: adjustBatchId,
        quantity: parseInt(adjustQuantity) || 0,
        movement_type: 'adjustment',
        reason: adjustReason || 'Réajustement stock',
        reference: `INV-${adjustBatchId}`
      })
      addToast({
        type: 'success',
        title: 'Stock réajusté',
        message: 'Le stock a été mis à jour avec succès'
      })
      setAdjustBatchId(null)
      setAdjustQuantity('')
      setAdjustReason('')
      fetchInventory()
    } catch (err) {
      addToast({
        type: 'error',
        title: 'Erreur',
        message: err.response?.data?.message || 'Échec du réajustement'
      })
    } finally {
      setIsSubmitting(false)
    }
  }

  const handleImportStock = async (e) => {
    if (!isStockManager) {
      addToast({
        type: 'error',
        title: 'Accès refusé',
        message: 'Seul le gestionnaire de stock peut importer un fichier'
      })
      return
    }
    const file = e.target.files[0]
    if (!file) return

    setImporting(true)
    try {
      const formData = new FormData()
      formData.append('file', file)
      const response = await inventoryApi.importCsv(formData)
      addToast({
        type: 'success',
        title: 'Import terminé',
        message: `${response.data.imported} lot(s) importé(s)` + (response.data.errors?.length ? `, ${response.data.errors.length} erreur(s)` : '')
      })
      if (response.data.errors?.length) {
        console.warn('Import errors:', response.data.errors)
      }
      fetchInventory()
    } catch (err) {
      addToast({
        type: 'error',
        title: 'Erreur',
        message: err.response?.data?.message || 'Échec de l\'import'
      })
    } finally {
      setImporting(false)
      e.target.value = ''
    }
  }

  const handleOpenEditModal = (batch) => {
    setSelectedBatch(batch)
    setFormData({
      product_id: batch.product_id || '',
      batch_number: batch.batch_number || '',
      expiry_date: batch.expiry_date || '',
      quantity: batch.quantity || '',
      cost_price: batch.cost_price || '',
      selling_price: batch.selling_price || '',
      location: batch.location || '',
      supplier_id: batch.supplier_id || ''
    })
    openEditModal()
  }

  const handleOpenDeleteModal = (batchId) => {
    setDeleteBatchId(batchId)
    openDeleteModal()
  }

  const productOptions = useMemo(() => {
    return products.map(p => ({
      value: p.id,
      label: `${p.name} (${p.barcode})${p.is_bulk ? ` · vrac ${p.units_per_box}/boîte` : ''}`
    }))
  }, [products])

  const supplierOptions = useMemo(() => {
    return suppliers.map(s => ({
      value: s.id,
      label: s.name
    }))
  }, [suppliers])

  return (
    <div className="space-y-6">
      {/* Header */}
      <Card>
        <CardHeader>
          <CardTitle>Gestion de l'Inventaire</CardTitle>
          <CardDescription>
            Suivi des stocks, lots et dates de péremption avec sélection FEFO
          </CardDescription>
        </CardHeader>
        <CardContent>
          {/* Search and Filters */}
          <div className="flex flex-col sm:flex-row gap-4 flex-wrap">
            <div className="flex-1 min-w-[200px]">
              <div className="relative">
                <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400" />
                <Input
                  placeholder="Rechercher un produit ou un lot..."
                  value={searchTerm}
                  onChange={(e) => setSearchTerm(e.target.value)}
                  className="pl-10"
                />
              </div>
            </div>
            <Select
              value={filterStatus}
              onChange={setFilterStatus}
              options={statusOptions}
              placeholder="Filtrer par statut"
              className="w-48"
            />
            <Select
              value={filterCategory}
              onChange={setFilterCategory}
              options={categoryOptions}
              placeholder="Filtrer par catégorie"
              className="w-52"
            />
            <Select
              value={filterLocation}
              onChange={setFilterLocation}
              options={locationOptions}
              placeholder="Filtrer par rayon"
              className="w-44"
            />
            <Input
              type="date"
              value={filterDateStart}
              onChange={(e) => setFilterDateStart(e.target.value)}
              className="w-40"
              title="Date de début"
            />
            <Input
              type="date"
              value={filterDateEnd}
              onChange={(e) => setFilterDateEnd(e.target.value)}
              className="w-40"
              title="Date de fin"
            />
            {isStockManager && (
              <div className="flex items-center gap-2">
                <Button
                  variant="outline"
                  size="sm"
                  onClick={handleRemoveExpired}
                  className="text-danger-600 hover:text-danger-700 border-danger-200"
                >
                  <AlertTriangle className="w-4 h-4 mr-2" />
                  Retirer Périmés
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => setFilterStatus('expired')}
                >
                  <Calendar className="w-4 h-4 mr-2" />
                  Voir Périmés
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={handleOpenExpiredHistory}
                >
                  <History className="w-4 h-4 mr-2" />
                  Historique Périmés
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => document.getElementById('import-stock-file')?.click()}
                >
                  <FileText className="w-4 h-4 mr-2" />
                  Importer CSV
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={handlePrintInventorySheet}
                >
                  <FileText className="w-4 h-4 mr-2" />
                  Fiche d'inventaire
                </Button>
                <input
                  id="import-stock-file"
                  type="file"
                  accept=".csv"
                  onChange={handleImportStock}
                  className="hidden"
                />
              </div>
            )}
            <Button onClick={openBatchModal}>
              <Plus className="w-4 h-4 mr-2" />
              Ajouter un Lot
            </Button>
          </div>
        </CardContent>
      </Card>

      {/* Stats Overview */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        {loading ? (
          [1, 2, 3, 4].map((i) => (
            <Card key={i}>
              <CardContent className="p-4">
                <Skeleton className="h-16 w-full" />
              </CardContent>
            </Card>
          ))
        ) : (
          <>
            <Card className="hover:shadow-md transition-shadow">
              <CardContent className="p-4">
                <div className="flex items-center gap-3">
                  <div className="p-2 bg-primary-100 dark:bg-primary-900/30 rounded-lg">
                    <Package className="w-5 h-5 text-primary-600 dark:text-primary-400" />
                  </div>
                  <div>
                    <p className="text-sm text-gray-500 dark:text-gray-400">
                      Total Lots
                    </p>
                    <p className="font-bold text-2xl text-gray-900 dark:text-white">
                      {batches.length}
                    </p>
                  </div>
                </div>
              </CardContent>
            </Card>

            <Card className="hover:shadow-md transition-shadow">
              <CardContent className="p-4">
                <div className="flex items-center gap-3">
                  <div className="p-2 bg-success-100 dark:bg-success-900/30 rounded-lg">
                    <CheckCircle className="w-5 h-5 text-success-600 dark:text-success-400" />
                  </div>
                  <div>
                    <p className="text-sm text-gray-500 dark:text-gray-400">
                      En Stock
                    </p>
                    <p className="font-bold text-2xl text-gray-900 dark:text-white">
                      {batches.filter(b => b.quantity > 0).length}
                    </p>
                    {totalBulkUnits > 0 && (
                      <p className="text-xs text-primary-600 dark:text-primary-400">
                        + {totalBulkUnits} unité(s) de vrac
                      </p>
                    )}
                  </div>
                </div>
              </CardContent>
            </Card>

            <Card className="hover:shadow-md transition-shadow">
              <CardContent className="p-4">
                <div className="flex items-center gap-3">
                  <div className="p-2 bg-warning-100 dark:bg-warning-900/30 rounded-lg">
                    <AlertTriangle className="w-5 h-5 text-warning-600 dark:text-warning-400" />
                  </div>
                  <div>
                    <p className="text-sm text-gray-500 dark:text-gray-400">
                      Stock Faible
                    </p>
                    <p className="font-bold text-2xl text-gray-900 dark:text-white">
                      {batches.filter(b => b.quantity < 10 && b.quantity > 0).length}
                    </p>
                  </div>
                </div>
              </CardContent>
            </Card>

            <Card className="hover:shadow-md transition-shadow">
              <CardContent className="p-4">
                <div className="flex items-center gap-3">
                  <div className="p-2 bg-danger-100 dark:bg-danger-900/30 rounded-lg">
                    <XCircle className="w-5 h-5 text-danger-600 dark:text-danger-400" />
                  </div>
                  <div>
                    <p className="text-sm text-gray-500 dark:text-gray-400">
                      Rupture/Périmé
                    </p>
                    <p className="font-bold text-2xl text-gray-900 dark:text-white">
                      {batches.filter(b => b.quantity === 0 || b.is_expired).length}
                    </p>
                  </div>
                </div>
              </CardContent>
            </Card>
          </>
        )}
      </div>

      {/* Inventory Table */}
      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <CardTitle>Liste des Lots ({filteredBatches.length})</CardTitle>
          <Button variant="outline" size="sm" onClick={fetchInventory}>
            <RefreshCw className="w-4 h-4 mr-2" />
            Rafraîchir
          </Button>
        </CardHeader>
        <CardContent>
          {loading ? (
            <div className="space-y-4">
              {[1, 2, 3, 4, 5].map((i) => (
                <Skeleton key={i} className="h-12 w-full" />
              ))}
            </div>
          ) : filteredBatches.length === 0 ? (
            <div className="text-center py-12">
              <Warehouse className="w-16 h-16 mx-auto text-gray-300 mb-4" />
              <p className="text-gray-500">Aucun lot trouvé</p>
            </div>
          ) : (
            <>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Produit</TableHead>
                    <TableHead>Lot</TableHead>
                    <TableHead>Quantité</TableHead>
                    <TableHead>Prix d'Achat</TableHead>
                    <TableHead>Prix de Vente</TableHead>
                    <TableHead>Péremption</TableHead>
                    <TableHead>Statut</TableHead>
                    <TableHead className="text-right">Actions</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {paginatedBatches.map((batch) => {
                    const status = getStockStatus(batch)
                    const daysUntilExpiry = getDaysUntilExpiry(batch.expiry_date)
                    
                    return (
                      <TableRow key={batch.id}>
                        <TableCell>
                          <div className="flex flex-col">
                            <button
                              type="button"
                              className="text-left font-medium text-primary-700 underline-offset-2 hover:underline dark:text-primary-300"
                              onClick={() => openProductDetails(batch.product_id)}
                              title="Voir les lots de ce produit"
                            >
                              {batch.product_name}
                            </button>
                            {batch.product_barcode && (
                              <span className="text-xs text-gray-500 font-mono">
                                {batch.product_barcode}
                              </span>
                            )}
                          </div>
                        </TableCell>
                        <TableCell>
                          <code className="text-sm">{batch.batch_number}</code>
                        </TableCell>
                        <TableCell>
                          <div className="flex items-center gap-2">
                            <div className="flex flex-col">
                              <span>{batch.quantity} boîte(s)</span>
                              {Number(batch.bulk_quantity || 0) > 0 && (
                                <span className="text-xs text-primary-600 dark:text-primary-400">
                                  + {batch.bulk_quantity} unité(s) vrac
                                </span>
                              )}
                            </div>
                            {batch.quantity > 0 && (
                              <Badge variant="success" size="xs">
                                {batch.quantity > 50 ? '↑' : batch.quantity > 20 ? '→' : '↓'}
                              </Badge>
                            )}
                          </div>
                        </TableCell>
                        <TableCell>
                          {formatCurrency(batch.cost_price || 0)}
                        </TableCell>
                        <TableCell>
                          {formatCurrency(batch.selling_price || 0)}
                        </TableCell>
                        <TableCell>
                          <div className="flex flex-col">
                            <span>{formatDate(batch.expiry_date)}</span>
                            {daysUntilExpiry !== null && (
                              <span className={cn(
                                'text-xs',
                                daysUntilExpiry <= 0 ? 'text-danger-600' :
                                daysUntilExpiry <= 30 ? 'text-warning-600' :
                                'text-success-600'
                              )}>
                                {daysUntilExpiry <= 0 ? 'Périmé' : `${daysUntilExpiry} jours`}
                              </span>
                            )}
                          </div>
                        </TableCell>
                        <TableCell>
                          <Badge variant={status.variant}>
                            {status.label}
                          </Badge>
                        </TableCell>
                        <TableCell className="text-right">
                          <div className="flex items-center justify-end gap-2">
                            <Button
                              variant="ghost"
                              size="icon"
                              onClick={() => handleOpenEditModal(batch)}
                            >
                              <Edit className="w-4 h-4" />
                            </Button>
                            {isStockManager && (
                              <Button
                                variant="ghost"
                                size="icon"
                                onClick={() => {
                                  const newQty = window.confirm(
                                    `Réajuster le stock du lot ${batch.batch_number} ?\nQuantité actuelle : ${batch.quantity}\nNouvelle quantité :`
                                  )
                                  if (newQty !== null) {
                                    const qty = prompt('Nouvelle quantité :', batch.quantity.toString())
                                    if (qty !== null) {
                                      setAdjustBatchId(batch.id)
                                      setAdjustQuantity(qty)
                                      setAdjustReason('Réajustement après inventaire')
                                      handleAdjustStock()
                                    }
                                  }
                                }}
                              >
                                <RefreshCw className="w-4 h-4 text-blue-600" />
                              </Button>
                            )}
                            <Button
                              variant="ghost"
                              size="icon"
                              onClick={() => handleOpenDeleteModal(batch.id)}
                              className="text-danger-500 hover:text-danger-600"
                              disabled={!isStockManager || (!batch.is_expired && Number(batch.quantity || 0) > 0)}
                              title={
                                !isStockManager
                                  ? 'Suppression réservée au gestionnaire'
                                  : batch.is_expired || Number(batch.quantity || 0) === 0
                                    ? 'Supprimer le lot'
                                    : 'Seuls les lots périmés ou vides peuvent être supprimés'
                              }
                            >
                              <Trash2 className="w-4 h-4" />
                            </Button>
                          </div>
                        </TableCell>
                      </TableRow>
                    )
                  })}
                </TableBody>
              </Table>

              {/* Pagination */}
              {totalPages > 1 && (
                <div className="flex items-center justify-between mt-4">
                  <div className="text-sm text-gray-500">
                    Page {currentPage} sur {totalPages}
                  </div>
                  <div className="flex items-center gap-2">
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => handlePageChange(currentPage - 1)}
                      disabled={currentPage <= 1}
                    >
                      Précédent
                    </Button>
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => handlePageChange(currentPage + 1)}
                      disabled={currentPage >= totalPages}
                    >
                      Suivant
                    </Button>
                  </div>
                </div>
              )}
            </>
          )}
        </CardContent>
      </Card>

      {/* Add/Edit Batch Modal */}
      <Modal isOpen={isBatchModalOpen || isEditModalOpen} onClose={isBatchModalOpen ? closeBatchModal : closeEditModal} size="lg">
        <ModalHeader>
          <div className="flex items-center gap-2">
            <Package className="w-5 h-5 text-primary-600" />
            <span>{isBatchModalOpen ? 'Ajouter un Lot' : 'Modifier le Lot'}</span>
          </div>
        </ModalHeader>
        <ModalBody>
          <form onSubmit={isBatchModalOpen ? handleSubmit : handleUpdate} className="space-y-4">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div className="space-y-2">
                <label className="text-sm font-medium">
                  Produit *
                </label>
                <SearchSelect
                  endpoint="/products/search"
                  queryParam="query"
                  responseKey="products"
                  minQueryLength={1}
                  value={formData.product_id}
                  onChange={(value) => handleSelectChange('product_id', value)}
                  fallbackOptions={products}
                  mapOption={(product) => ({
                    value: product.id,
                    label: product.name,
                    hint: product.code || product.barcode,
                  })}
                  entityLabel="Produit"
                  placeholder="Rechercher un produit..."
                  emptyLabel="Sélectionnez un produit"
                />
              </div>
              <div className="space-y-2">
                <label className="text-sm font-medium">
                  Numéro de Lot *
                </label>
                <Input
                  name="batch_number"
                  value={formData.batch_number}
                  onChange={handleInputChange}
                  placeholder="LOT-2024-001"
                  required
                />
              </div>
              <div className="space-y-2">
                <label className="text-sm font-medium">
                  Date de Péremption *
                </label>
                <Input
                  name="expiry_date"
                  type="date"
                  value={formData.expiry_date}
                  onChange={handleInputChange}
                  placeholder="Sélectionnez une date"
                  required
                />
              </div>
              <div className="space-y-2">
                <label className="text-sm font-medium">
                  Quantité *
                </label>
                <Input
                  name="quantity"
                  type="number"
                  value={formData.quantity}
                  onChange={handleInputChange}
                  placeholder="100"
                  min={0}
                  required
                />
              </div>
              <div className="space-y-2">
                <label className="text-sm font-medium">
                  Prix d'Achat (XOF)
                </label>
                <Input
                  name="cost_price"
                  type="number"
                  value={formData.cost_price}
                  onChange={handleInputChange}
                  placeholder="500"
                  leftIcon={DollarSign}
                />
              </div>
              <div className="space-y-2">
                <label className="text-sm font-medium">
                  Prix de Vente (XOF)
                </label>
                <Input
                  name="selling_price"
                  type="number"
                  value={formData.selling_price}
                  onChange={handleInputChange}
                  placeholder="800"
                  leftIcon={DollarSign}
                />
              </div>
              <div className="space-y-2">
                <label className="text-sm font-medium">
                  Emplacement
                </label>
                <Input
                  name="location"
                  value={formData.location}
                  onChange={handleInputChange}
                  placeholder="Étagère A, Rayon 1"
                />
              </div>
              <div className="space-y-2">
                <label className="text-sm font-medium">
                  Fournisseur
                </label>
                <SearchSelect
                  endpoint="/suppliers/"
                  queryParam="search"
                  responseKey="suppliers"
                  extraParams={{ page_size: 20 }}
                  limitParam={null}
                  value={formData.supplier_id}
                  onChange={(value) => handleSelectChange('supplier_id', value)}
                  fallbackOptions={suppliers}
                  mapOption={(supplier) => ({ value: supplier.id, label: supplier.name })}
                  entityLabel="Fournisseur"
                  placeholder="Rechercher un fournisseur..."
                  emptyLabel="Aucun fournisseur"
                />
              </div>
            </div>
          </form>
        </ModalBody>
        <ModalFooter>
          <Button variant="outline" onClick={isBatchModalOpen ? closeBatchModal : closeEditModal}>
            Annuler
          </Button>
          <Button
            type="submit"
            onClick={isBatchModalOpen ? handleSubmit : handleUpdate}
            isLoading={isSubmitting}
          >
            {isBatchModalOpen ? 'Ajouter le Lot' : 'Mettre à jour'}
          </Button>
        </ModalFooter>
      </Modal>

      {/* Delete Batch Modal */}
      <Modal isOpen={isDeleteModalOpen} onClose={closeDeleteModal}>
        <ModalHeader>
          <div className="flex items-center gap-2">
            <Trash2 className="w-5 h-5 text-danger-600" />
            <span>Supprimer le Lot</span>
          </div>
        </ModalHeader>
        <ModalBody>
          <Alert variant="danger" className="flex items-start gap-3">
            <AlertTriangle className="w-4 h-4 flex-shrink-0" />
            <div>
              <p className="font-medium">Êtes-vous sûr de vouloir supprimer ce lot ?</p>
              <p className="text-sm text-gray-600 dark:text-gray-400 mt-1">
                Le lot sera sorti du stock. Seuls les lots périmés ou vides peuvent être supprimés.
              </p>
            </div>
          </Alert>
        </ModalBody>
        <ModalFooter>
          <Button variant="outline" onClick={closeDeleteModal}>
            Annuler
          </Button>
          <Button
            variant="danger"
            onClick={handleDelete}
            isLoading={isSubmitting}
          >
            <Trash2 className="w-4 h-4 mr-2" />
            Supprimer
          </Button>
        </ModalFooter>
      </Modal>

      {/* Historique des produits périmés sortis */}
      <Modal isOpen={isHistoryOpen} onClose={() => setIsHistoryOpen(false)} size="lg">
        <ModalHeader>
          <div className="flex items-center gap-2">
            <History className="w-5 h-5 text-primary-600" />
            <span>Historique des produits périmés sortis</span>
          </div>
        </ModalHeader>
        <ModalBody>
          {historyLoading ? (
            <div className="space-y-2">
              {[1, 2, 3].map((i) => (
                <Skeleton key={i} className="h-10 w-full" />
              ))}
            </div>
          ) : expiredHistory.length === 0 ? (
            <p className="text-sm text-gray-500 text-center py-6">
              Aucun produit périmé retiré pour le moment.
            </p>
          ) : (
            <div className="overflow-x-auto max-h-[60vh] overflow-y-auto">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Date</TableHead>
                    <TableHead>Lot</TableHead>
                    <TableHead>Quantité</TableHead>
                    <TableHead>Péremption</TableHead>
                    <TableHead>Motif</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {expiredHistory.map((entry) => (
                    <TableRow key={entry.id}>
                      <TableCell>{formatDate(entry.created_at)}</TableCell>
                      <TableCell className="font-mono text-xs">{entry.batch_number || '—'}</TableCell>
                      <TableCell>{entry.quantity || 0}</TableCell>
                      <TableCell>{entry.expiry_date ? formatDate(entry.expiry_date) : '—'}</TableCell>
                      <TableCell className="text-xs">{entry.reason || '—'}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          )}
        </ModalBody>
        <ModalFooter>
          <Button variant="outline" onClick={() => setIsHistoryOpen(false)}>
            Fermer
          </Button>
        </ModalFooter>
      </Modal>

      {/* Fiche produit : tous ses lots */}
      <Modal isOpen={isProductModalOpen} onClose={closeProductModal} size="xl">
        <ModalHeader>
          <div className="flex items-center gap-2">
            <Package className="w-5 h-5 text-primary-600" />
            <span>{selectedProduct?.name || 'Fiche produit'}</span>
          </div>
        </ModalHeader>
        <ModalBody>
          {productLoading ? (
            <div className="space-y-2">
              {[1, 2, 3].map((i) => <Skeleton key={i} className="h-10 w-full" />)}
            </div>
          ) : !selectedProduct ? (
            <p className="py-6 text-center text-sm text-gray-500">Aucune fiche produit disponible.</p>
          ) : (
            <div className="space-y-4">
              <div className="grid grid-cols-2 gap-3 rounded-lg bg-gray-50 p-3 text-sm dark:bg-white/5 md:grid-cols-4">
                <p><span className="text-gray-500">Code :</span> {selectedProduct.code || selectedProduct.barcode || '—'}</p>
                <p><span className="text-gray-500">Catégorie :</span> {selectedProduct.category_name || '—'}</p>
                <p><span className="text-gray-500">Prix catalogue :</span> {formatCurrency(selectedProduct.price || 0)}</p>
                <p><span className="text-gray-500">Stock total :</span> {selectedProduct.current_stock ?? '—'} boîte(s)</p>
              </div>

              <div className="max-h-[55vh] overflow-auto">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Lot</TableHead>
                      <TableHead>Quantité</TableHead>
                      <TableHead>Prix d'achat</TableHead>
                      <TableHead>Prix de vente</TableHead>
                      <TableHead>Péremption</TableHead>
                      <TableHead>Emplacement</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {(selectedProduct.batches || []).length === 0 ? (
                      <TableRow>
                        <TableCell colSpan={6} className="text-center text-sm text-gray-500">
                          Aucun lot enregistré pour ce produit.
                        </TableCell>
                      </TableRow>
                    ) : selectedProduct.batches.map((batch) => (
                      <TableRow key={batch.id}>
                        <TableCell className="font-mono text-xs">{batch.batch_number}</TableCell>
                        <TableCell>
                          <span>{batch.quantity} boîte(s)</span>
                          {Number(batch.bulk_quantity || 0) > 0 && (
                            <span className="block text-xs text-primary-600 dark:text-primary-400">
                              + {batch.bulk_quantity} unité(s) vrac
                            </span>
                          )}
                        </TableCell>
                        <TableCell>{formatCurrency(batch.cost_price || 0)}</TableCell>
                        <TableCell className="font-semibold">{formatCurrency(batch.selling_price || 0)}</TableCell>
                        <TableCell>{batch.expiry_date ? formatDate(batch.expiry_date) : '—'}</TableCell>
                        <TableCell>{batch.location || '—'}</TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            </div>
          )}
        </ModalBody>
        <ModalFooter>
          <Button variant="outline" onClick={closeProductModal}>Fermer</Button>
        </ModalFooter>
      </Modal>
    </div>
  )
}

export default InventoryPage
