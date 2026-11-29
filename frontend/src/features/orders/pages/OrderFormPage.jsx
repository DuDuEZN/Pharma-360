import React, { useState, useEffect } from 'react'
import { useParams, useNavigate, Link } from 'react-router-dom'
import { ShoppingCart, ChevronLeft, Save, X, Package, Calendar, User, FileText, AlertCircle } from 'lucide-react'
import { Card, CardHeader, CardTitle, CardDescription, CardContent, CardFooter } from '@/components/ui/card.jsx'
import { Button } from '@/components/ui/button.jsx'
import { Input } from '@/components/ui/input.jsx'
import { Select, SelectTrigger, SelectValue, SelectContent, SelectItem } from '@/components/ui/select.jsx'
import { Textarea } from '@/components/ui/Textarea'
import { Label } from '@/components/ui/label.jsx'
import { useToast } from '@/components/common/Toast'
import { SearchSelect } from '@/components/common'
import api from '@/lib/api'
import ordersApi from '../api'
import { cn, formatDate } from '@/lib/utils'

/**
 * Order Form Page
 * Form for creating and editing orders
 * 
 * FRNT-006: Gestion des commandes
 */
function OrderFormPage() {
  const { id } = useParams()
  const navigate = useNavigate()
  const { addToast } = useToast()
  
  const [order, setOrder] = useState({
    supplier_id: '',
    reference: '',
    order_date: new Date().toISOString().slice(0, 10),
    expected_delivery_date: new Date().toISOString().slice(0, 10),
    status: 'pending',
    priority: 'normal',
    notes: '',
    items: []
  })
  
  const [suppliers, setSuppliers] = useState([])
  const [products, setProducts] = useState([])
  const [isLoading, setIsLoading] = useState(!!id)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [errors, setErrors] = useState({})

  const statusOptions = [
    { value: 'pending', label: 'En attente' },
    { value: 'to_modify', label: 'À corriger (rejeté)' },
    { value: 'confirmed', label: 'Confirmée' },
    { value: 'in_progress', label: 'En cours' },
    { value: 'completed', label: 'Terminée' },
    { value: 'cancelled', label: 'Annulée' }
  ]

  const priorityOptions = [
    { value: 'low', label: 'Faible' },
    { value: 'normal', label: 'Normale' },
    { value: 'high', label: 'Élevée' },
    { value: 'urgent', label: 'Urgente' }
  ]

  useEffect(() => {
    // Statut par défaut selon le paramètre de validation des commandes
    if (!id) {
      try {
        const raw = localStorage.getItem('pharma360_manager_settings')
        const s = raw ? JSON.parse(raw) : {}
        const approvalRequired = s.order_approval_required !== false
        setOrder(prev => ({ ...prev, status: approvalRequired ? 'pending' : 'confirmed' }))
      } catch (e) {
        console.error('Failed to read order approval setting', e)
      }
    }
    fetchSuppliers()
    fetchProducts()
    if (id) {
      fetchOrder()
    }
  }, [id])

  const fetchSuppliers = async () => {
    try {
      const response = await api.get('/suppliers', { params: { limit: 100 } })
      setSuppliers(response.data.suppliers || [])
    } catch (error) {
      console.error('Failed to fetch suppliers:', error)
      addToast({ type: 'error', title: 'Erreur', message: 'Échec du chargement des fournisseurs' })
    }
  }

  const fetchProducts = async () => {
    try {
      const response = await api.get('/products', { params: { limit: 100 } })
      setProducts(response.data.products || [])
    } catch (error) {
      console.error('Failed to fetch products:', error)
    }
  }

  const fetchOrder = async () => {
    try {
      setIsLoading(true)
      const response = await ordersApi.get(id)
      const data = response.data || {}
      // Normalise la réponse API vers la forme attendue par le formulaire :
      // les Select attendent des chaînes et les lignes doivent rester éditables.
      setOrder({
        supplier_id: data.supplier_id ? String(data.supplier_id) : '',
        reference: data.reference || '',
        order_date: data.order_date || new Date().toISOString().slice(0, 10),
        expected_delivery_date: data.expected_delivery_date || '',
        status: data.status || 'pending',
        priority: data.priority || 'normal',
        notes: data.notes || '',
        items: (data.items || []).map((item) => ({
          product_id: item.product_id ? String(item.product_id) : '',
          quantity: Number(item.quantity || 1),
          unit_price: Number(item.unit_price || 0),
        })),
      })
    } catch (error) {
      addToast({ type: 'error', title: 'Erreur', message: 'Commande non trouvée' })
    } finally {
      setIsLoading(false)
    }
  }

  const handleChange = (field, value) => {
    setOrder(prev => ({ ...prev, [field]: value }))
    if (errors[field]) {
      setErrors(prev => ({ ...prev, [field]: null }))
    }
  }

  const handleAddItem = () => {
    setOrder(prev => ({
      ...prev,
      items: [...prev.items, { product_id: '', quantity: 1, unit_price: 0 }]
    }))
  }

  const handleRemoveItem = (index) => {
    setOrder(prev => ({
      ...prev,
      items: prev.items.filter((_, i) => i !== index)
    }))
  }

  const handleItemChange = (index, field, value) => {
    setOrder(prev => ({
      ...prev,
      items: prev.items.map((item, i) => 
        i === index ? { ...item, [field]: value } : item
      )
    }))
  }

  const validate = () => {
    const newErrors = {}
    if (!order.supplier_id) newErrors.supplier_id = 'Fournisseur requis'
    if (!order.reference) newErrors.reference = 'Référence requise'
    if (!order.order_date) newErrors.order_date = 'Date requise'
    if (order.items.length === 0) {
      addToast({ type: 'error', title: 'Erreur', message: 'Au moins un article est requis' })
      return false
    }
    
    setErrors(newErrors)
    return Object.keys(newErrors).length === 0
  }

  const calculateTotal = () => {
    return order.items.reduce((sum, item) => sum + (item.quantity * (item.unit_price || 0)), 0)
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    if (!validate()) return

    const items = (order.items || [])
      .filter(item => item.product_id)
      .map(item => ({
        product_id: parseInt(item.product_id, 10),
        quantity: parseInt(item.quantity, 10) || 1,
        unit_price: parseFloat(item.unit_price) || 0
      }))

    if (items.length === 0) {
      addToast({ type: 'error', title: 'Erreur', message: 'Ajoutez au moins un article' })
      return
    }

    const payload = { ...order, items }

    try {
      setIsSubmitting(true)
      if (id) {
        await ordersApi.update(id, payload)
        addToast({ type: 'success', title: 'Succès', message: 'Commande mise à jour' })
      } else {
        await ordersApi.create(payload)
        addToast({ type: 'success', title: 'Succès', message: 'Commande créée' })
      }
      navigate('/manager/orders')
    } catch (error) {
      const message = error.response?.data?.message ||
                      error.response?.data?.detail ||
                      'Échec de la sauvegarde'
      addToast({ type: 'error', title: 'Erreur', message })
    } finally {
      setIsSubmitting(false)
    }
  }

  if (isLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-primary-600"></div>
      </div>
    )
  }

  return (
    <div className="min-h-screen bg-transparent p-6">
      <div className="max-w-4xl mx-auto">
        {/* Breadcrumbs */}
        <div className="mb-6">
          <nav className="flex items-center gap-2 text-sm text-gray-600 dark:text-gray-400">
            <Link to="/manager/orders" className="hover:text-primary-600 dark:hover:text-primary-400">
              Commandes
            </Link>
            <ChevronLeft className="w-4 h-4" />
            <span className="text-gray-900 dark:text-white">
              {id ? `Éditer commande ${order.reference}` : 'Nouvelle commande'}
            </span>
          </nav>
        </div>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <ShoppingCart className="w-6 h-6" />
              {id ? `Éditer commande ${order.reference}` : 'Nouvelle commande'}
            </CardTitle>
            <CardDescription>
              {id ? 'Modifiez les détails de cette commande' : 'Créez une nouvelle commande de produits'}
            </CardDescription>
          </CardHeader>
          
          <form onSubmit={handleSubmit}>
            <CardContent className="space-y-6">
              {/* Basic Information */}
              <div className="space-y-4">
                <h3 className="text-lg font-semibold text-gray-900 dark:text-white">
                  Informations de base
                </h3>
                
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  <div className="space-y-2">
                    <Label htmlFor="reference">Référence *</Label>
                    <Input
                      id="reference"
                      value={order.reference}
                      onChange={(e) => handleChange('reference', e.target.value)}
                      placeholder="CMD-2024-001"
                      className={cn(errors.reference && 'border-red-500')}
                    />
                    {errors.reference && (
                      <p className="text-sm text-red-500">{errors.reference}</p>
                    )}
                  </div>
                  
                  <div className="space-y-2">
                    <Label htmlFor="supplier_id">Fournisseur *</Label>
                    <SearchSelect
                      inputId="supplier_id"
                      endpoint="/suppliers/"
                      queryParam="search"
                      responseKey="suppliers"
                      extraParams={{ page_size: 20 }}
                      limitParam={null}
                      value={order.supplier_id}
                      onChange={(value) => handleChange('supplier_id', value)}
                      fallbackOptions={suppliers}
                      mapOption={(supplier) => ({
                        value: supplier.id,
                        label: supplier.name,
                        hint: supplier.email || supplier.phone,
                      })}
                      entityLabel="Fournisseur"
                      placeholder="Rechercher un fournisseur..."
                      emptyLabel="Sélectionnez un fournisseur"
                      className={cn(errors.supplier_id && '[&_input]:border-red-500')}
                    />
                    {errors.supplier_id && (
                      <p className="text-sm text-red-500">{errors.supplier_id}</p>
                    )}
                  </div>
                </div>

                <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                  <div className="space-y-2">
                    <Label htmlFor="order_date">Date de commande *</Label>
                    <Input
                      id="order_date"
                      type="date"
                      value={order.order_date}
                      onChange={(e) => handleChange('order_date', e.target.value)}
                      className={cn(errors.order_date && 'border-red-500')}
                    />
                    {errors.order_date && (
                      <p className="text-sm text-red-500">{errors.order_date}</p>
                    )}
                  </div>
                  
                  <div className="space-y-2">
                    <Label htmlFor="expected_delivery_date">Date de livraison prévue</Label>
                    <Input
                      id="expected_delivery_date"
                      type="date"
                      value={order.expected_delivery_date}
                      onChange={(e) => handleChange('expected_delivery_date', e.target.value)}
                    />
                  </div>
                  
                  <div className="space-y-2">
                    <Label htmlFor="priority">Priorité</Label>
                    <Select
                      value={order.priority}
                      onValueChange={(value) => handleChange('priority', value)}
                    >
                      <SelectTrigger>
                        <SelectValue placeholder="Sélectionnez une priorité" />
                      </SelectTrigger>
                      <SelectContent>
                        {priorityOptions.map(option => (
                          <SelectItem key={option.value} value={option.value}>
                            {option.label}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  </div>
                </div>

                <div className="space-y-2">
                  <Label htmlFor="status">Statut</Label>
                  <Select
                    value={order.status}
                    onValueChange={(value) => handleChange('status', value)}
                  >
                    <SelectTrigger>
                      <SelectValue placeholder="Sélectionnez un statut" />
                    </SelectTrigger>
                    <SelectContent>
                      {statusOptions.map(option => (
                        <SelectItem key={option.value} value={option.value}>
                          {option.label}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>

                <div className="space-y-2">
                  <Label htmlFor="notes">Notes</Label>
                  <Textarea
                    id="notes"
                    value={order.notes}
                    onChange={(e) => handleChange('notes', e.target.value)}
                    placeholder="Notes supplémentaires sur la commande"
                    rows={3}
                  />
                </div>
              </div>

              <div className="space-y-4">
                <h3 className="text-lg font-semibold text-gray-900 dark:text-white">
                  Articles de commande
                </h3>
                
                <div className="bg-blue-50 dark:bg-blue-900/20 border border-blue-200 dark:border-blue-800 rounded-lg p-4">
                  <p className="text-sm font-medium text-blue-800 dark:text-blue-200">
                    Total: {calculateTotal()}
                  </p>
                </div>

                {order.items.length === 0 && (
                  <div className="bg-yellow-50 dark:bg-yellow-900/20 border border-yellow-200 dark:border-yellow-800 rounded-lg p-4">
                    <AlertCircle className="w-4 h-4 text-yellow-600 inline mr-2" />
                    <span className="text-sm text-yellow-800 dark:text-yellow-200">
                      Aucun article ajouté. Cliquez sur "Ajouter un article" pour commencer.
                    </span>
                  </div>
                )}

                <div className="space-y-4">
                  {order.items.map((item, index) => (
                    <Card key={index} className="p-4">
                      <div className="grid grid-cols-1 md:grid-cols-4 gap-4 items-end">
                        <div className="space-y-2">
                          <Label htmlFor={`item-product-${index}`}>Produit</Label>
                          <SearchSelect
                            inputId={`item-product-${index}`}
                            endpoint="/products/search"
                            queryParam="query"
                            responseKey="products"
                            minQueryLength={1}
                            value={item.product_id}
                            onChange={(value) => handleItemChange(index, 'product_id', value)}
                            fallbackOptions={products}
                            mapOption={(product) => ({
                              value: product.id,
                              label: product.name,
                              hint: product.code || product.barcode,
                            })}
                            onSelectOption={(option, raw) => {
                              if (!raw || products.some((p) => String(p.id) === String(option.value))) return
                              setProducts((prev) => [...prev, {
                                id: option.value,
                                name: option.label,
                                code: option.hint,
                                barcode: option.hint,
                              }])
                            }}
                            entityLabel="Produit"
                            placeholder="Rechercher un produit..."
                            emptyLabel="Sélectionnez un produit"
                          />
                        </div>

                        <div className="space-y-2">
                          <Label htmlFor={`item-barcode-${index}`}>Code-barres</Label>
                          <Input
                            id={`item-barcode-${index}`}
                            value={products.find(p => String(p.id) === String(item.product_id))?.code || products.find(p => String(p.id) === String(item.product_id))?.barcode || ''}
                            placeholder="—"
                            readOnly
                            disabled
                            className="bg-gray-100"
                            title="Le code-barres est défini par le produit et ne peut pas être modifié"
                          />
                        </div>
                        
                        <div className="space-y-2">
                          <Label htmlFor={`item-quantity-${index}`}>Quantité</Label>
                          <Input
                            id={`item-quantity-${index}`}
                            type="number"
                            value={item.quantity}
                            onChange={(e) => handleItemChange(index, 'quantity', parseInt(e.target.value) || 0)}
                            min="1"
                          />
                        </div>
                        
                        <div className="space-y-2">
                          <Label htmlFor={`item-price-${index}`}>Prix unitaire</Label>
                          <Input
                            id={`item-price-${index}`}
                            type="number"
                            value={item.unit_price ? item.unit_price : ''}
                            onChange={(e) => handleItemChange(index, 'unit_price', e.target.value === '' ? 0 : parseFloat(e.target.value) || 0)}
                            min="0"
                            step="0.01"
                          />
                        </div>
                      </div>
                      
                      <Button
                        type="button"
                        variant="destructive"
                        size="sm"
                        onClick={() => handleRemoveItem(index)}
                        className="mt-2 w-full md:w-auto"
                      >
                        <X className="w-4 h-4 mr-2" />
                        Supprimer
                      </Button>
                    </Card>
                  ))}
                </div>

                <Button
                  type="button"
                  variant="outline"
                  onClick={handleAddItem}
                  className="w-full md:w-auto"
                >
                  <Package className="w-4 h-4 mr-2" />
                  Ajouter un article
                </Button>
              </div>
            </CardContent>

            <CardFooter className="flex justify-between gap-4">
              <Button
                type="button"
                variant="outline"
                onClick={() => navigate('/manager/orders')}
              >
                <X className="w-4 h-4 mr-2" />
                Annuler
              </Button>
              <Button type="submit" disabled={isSubmitting}>
                <Save className="w-4 h-4 mr-2" />
                {isSubmitting ? 'Enregistrement...' : 'Enregistrer'}
              </Button>
            </CardFooter>
          </form>
        </Card>
      </div>
    </div>
  )
}

export default OrderFormPage
