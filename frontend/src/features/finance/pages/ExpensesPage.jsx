import React, { useCallback, useEffect, useMemo, useState } from 'react'
import {
  AlertTriangle,
  Pencil,
  Plus,
  RefreshCw,
  Search,
  Trash2,
  Wallet,
} from 'lucide-react'

import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card.jsx'
import { Button } from '@/components/ui/button.jsx'
import { Input } from '@/components/ui/input.jsx'
import { Label } from '@/components/ui/label.jsx'
import { Badge } from '@/components/ui/badge.jsx'
import { Modal, ModalBody, ModalFooter, ModalHeader } from '@/components/ui/Modal'
import { Skeleton } from '@/components/ui/Skeleton'
import { formatCurrency, formatDate } from '@/lib/utils'
import { scanUrl } from '@/lib/files'
import financeApi from '../api'

const METHOD_LABELS = {
  CASH: 'Espèces',
  BANK: 'Banque',
  MOBILE_MONEY: 'Mobile Money',
  CARD: 'Carte',
  OTHER: 'Autre',
}

const STATUS_LABELS = { POSTED: 'Enregistrée', REVERSED: 'Annulée' }

const today = () => new Date().toISOString().slice(0, 10)
const firstDayOfMonth = () => {
  const date = new Date()
  return new Date(date.getFullYear(), date.getMonth(), 1)
    .toISOString()
    .slice(0, 10)
}
const idempotencyKey = (prefix) =>
  `${prefix}-${Date.now()}-${Math.random().toString(36).slice(2)}`

const emptyExpense = {
  category_id: '',
  wallet_id: '',
  amount: '',
  expense_date: today(),
  beneficiary: '',
  payment_method: 'CASH',
  reference: '',
  description: '',
  justification: '',
  attachment_url: '',
}

const emptyCategory = { name: '', account_code: '', description: '' }

export default function ExpensesPage() {
  const [expenses, setExpenses] = useState([])
  const [summary, setSummary] = useState({ total: 0, count: 0, by_category: {} })
  const [wallets, setWallets] = useState([])
  const [categories, setCategories] = useState([])
  const [filters, setFilters] = useState({
    from: firstDayOfMonth(),
    to: today(),
    wallet_id: '',
    category_id: '',
    status: '',
    search: '',
  })
  const [searchInput, setSearchInput] = useState('')
  const [isLoading, setIsLoading] = useState(true)
  const [isSaving, setIsSaving] = useState(false)
  const [error, setError] = useState('')
  const [expenseOpen, setExpenseOpen] = useState(false)
  const [attachmentUploading, setAttachmentUploading] = useState(false)
  const [categoriesOpen, setCategoriesOpen] = useState(false)
  const [expenseForm, setExpenseForm] = useState(emptyExpense)
  const [categoryForm, setCategoryForm] = useState(emptyCategory)
  const [editingCategory, setEditingCategory] = useState(null)

  const activeCategories = useMemo(
    () => categories.filter((category) => category.is_active),
    [categories]
  )
  const activeWallets = useMemo(
    () => wallets.filter((wallet) => wallet.is_active !== false),
    [wallets]
  )

  const load = useCallback(async () => {
    setIsLoading(true)
    setError('')
    try {
      const params = { limit: 200 }
      if (filters.from) params.from = filters.from
      if (filters.to) params.to = filters.to
      if (filters.wallet_id) params.wallet_id = filters.wallet_id
      if (filters.category_id) params.category_id = filters.category_id
      if (filters.status) params.status = filters.status
      if (filters.search) params.search = filters.search
      const [expensesResponse, walletsResponse, categoriesResponse] =
        await Promise.all([
          financeApi.listExpenses(params),
          financeApi.listWallets(),
          financeApi.listCategories({
            category_type: 'EXPENSE',
            include_inactive: true,
          }),
        ])
      setExpenses(expensesResponse.data.expenses || [])
      setSummary(
        expensesResponse.data.summary || { total: 0, count: 0, by_category: {} }
      )
      setWallets(walletsResponse.data.wallets || [])
      setCategories(categoriesResponse.data.categories || [])
    } catch (err) {
      setError(
        err?.response?.data?.detail?.message ||
          err?.response?.data?.detail ||
          'Impossible de charger les dépenses.'
      )
    } finally {
      setIsLoading(false)
    }
  }, [filters])

  useEffect(() => {
    load()
  }, [load])

  const openExpense = () => {
    setExpenseForm({
      ...emptyExpense,
      expense_date: today(),
      category_id: activeCategories[0]?.id || '',
      wallet_id: activeWallets[0]?.id || '',
    })
    setExpenseOpen(true)
  }

  const handleAttachmentChange = async (event) => {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return
    setAttachmentUploading(true)
    setError('')
    try {
      const response = await financeApi.uploadAttachment(file)
      const path = response.data?.path
      if (path) {
        setExpenseForm((form) => ({ ...form, attachment_url: path }))
      }
    } catch (err) {
      setError(
        err?.response?.data?.detail?.message ||
          err?.response?.data?.detail ||
          'Téléversement du justificatif impossible.'
      )
    } finally {
      setAttachmentUploading(false)
    }
  }

  const submitExpense = async (event) => {
    event.preventDefault()
    setIsSaving(true)
    setError('')
    try {
      await financeApi.createExpense({
        category_id: Number(expenseForm.category_id),
        wallet_id: Number(expenseForm.wallet_id),
        amount: Number(expenseForm.amount),
        expense_date: expenseForm.expense_date,
        beneficiary: expenseForm.beneficiary || undefined,
        payment_method: expenseForm.payment_method,
        reference: expenseForm.reference || undefined,
        description: expenseForm.description || undefined,
        justification: expenseForm.justification || undefined,
        attachment_url: expenseForm.attachment_url || undefined,
        idempotency_key: idempotencyKey('expense'),
      })
      setExpenseOpen(false)
      await load()
    } catch (err) {
      setError(
        err?.response?.data?.detail?.message ||
          err?.response?.data?.detail ||
          "Enregistrement de la dépense impossible."
      )
    } finally {
      setIsSaving(false)
    }
  }

  const reverseExpense = async (expense) => {
    if (
      !window.confirm(
        `Annuler la dépense de ${formatCurrency(expense.amount)} ? Le montant sera recrédité au portefeuille.`
      )
    ) {
      return
    }
    setError('')
    try {
      await financeApi.reverseExpense(expense.id, {
        reason: 'Annulation depuis la liste des dépenses',
      })
      await load()
    } catch (err) {
      setError(
        err?.response?.data?.detail?.message ||
          err?.response?.data?.detail ||
          'Annulation impossible.'
      )
    }
  }

  const submitCategory = async (event) => {
    event.preventDefault()
    setIsSaving(true)
    setError('')
    try {
      if (editingCategory) {
        await financeApi.updateCategory(editingCategory.id, {
          name: categoryForm.name,
          account_code: categoryForm.account_code || null,
          description: categoryForm.description || null,
        })
      } else {
        await financeApi.createCategory({
          name: categoryForm.name,
          category_type: 'EXPENSE',
          account_code: categoryForm.account_code || undefined,
          description: categoryForm.description || undefined,
        })
      }
      setCategoryForm(emptyCategory)
      setEditingCategory(null)
      await load()
    } catch (err) {
      setError(
        err?.response?.data?.detail?.message ||
          err?.response?.data?.detail ||
          'Enregistrement de la catégorie impossible.'
      )
    } finally {
      setIsSaving(false)
    }
  }

  const toggleCategory = async (category) => {
    setError('')
    try {
      await financeApi.updateCategory(category.id, {
        is_active: !category.is_active,
      })
      await load()
    } catch (err) {
      setError(
        err?.response?.data?.detail?.message ||
          err?.response?.data?.detail ||
          'Modification impossible.'
      )
    }
  }

  const deleteCategory = async (category) => {
    if (!window.confirm(`Supprimer la catégorie « ${category.name} » ?`)) return
    setError('')
    try {
      await financeApi.deleteCategory(category.id)
      if (editingCategory?.id === category.id) {
        setEditingCategory(null)
        setCategoryForm(emptyCategory)
      }
      await load()
    } catch (err) {
      setError(
        err?.response?.data?.detail?.message ||
          err?.response?.data?.detail ||
          'Suppression impossible : la catégorie est peut-être utilisée.'
      )
    }
  }

  const startEditCategory = (category) => {
    setEditingCategory(category)
    setCategoryForm({
      name: category.name,
      account_code: category.account_code || '',
      description: category.description || '',
    })
  }

  const byCategory = useMemo(
    () =>
      Object.entries(summary.by_category || {}).sort((a, b) => b[1] - a[1]),
    [summary]
  )

  return (
    <div className="mx-auto w-full max-w-7xl space-y-6 p-4 lg:p-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-sm font-medium text-muted-foreground">Gestion financière</p>
          <h1 className="text-2xl font-semibold tracking-tight">Dépenses courantes</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Loyer, transport, salaires, fournitures... payés depuis vos portefeuilles.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" onClick={() => setCategoriesOpen(true)}>
            <Pencil className="mr-2 h-4 w-4" />
            Catégories
          </Button>
          <Button variant="outline" onClick={load} disabled={isLoading}>
            <RefreshCw className="mr-2 h-4 w-4" />
            Actualiser
          </Button>
          <Button onClick={openExpense} disabled={activeCategories.length === 0}>
            <Plus className="mr-2 h-4 w-4" />
            Nouvelle dépense
          </Button>
        </div>
      </div>

      {error ? (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700 dark:border-red-900/40 dark:bg-red-950/40 dark:text-red-300">
          {error}
        </div>
      ) : null}

      <div className="grid gap-4 sm:grid-cols-3">
        <Card>
          <CardContent className="p-5">
            <p className="text-sm text-muted-foreground">Dépenses de la période</p>
            <p className="mt-1 text-2xl font-semibold">{formatCurrency(summary.total)}</p>
            <p className="mt-1 text-xs text-muted-foreground">
              {summary.count} dépense{summary.count > 1 ? 's' : ''} enregistrée
              {summary.count > 1 ? 's' : ''}
            </p>
          </CardContent>
        </Card>
        <Card className="sm:col-span-2">
          <CardContent className="p-5">
            <p className="text-sm text-muted-foreground">Principales catégories</p>
            {byCategory.length === 0 ? (
              <p className="mt-2 text-sm text-muted-foreground">
                Aucune dépense sur la période.
              </p>
            ) : (
              <div className="mt-2 space-y-1 text-sm">
                {byCategory.slice(0, 4).map(([name, amount]) => (
                  <div key={name} className="flex justify-between gap-4">
                    <span className="text-muted-foreground">{name}</span>
                    <span className="font-medium">{formatCurrency(amount)}</span>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader className="gap-3">
          <CardTitle>Journal des dépenses</CardTitle>
          <form
            className="flex flex-wrap items-end gap-2"
            onSubmit={(event) => {
              event.preventDefault()
              setFilters((current) => ({ ...current, search: searchInput }))
            }}
          >
            <div className="space-y-1">
              <Label htmlFor="expense-from" className="text-xs">
                Du
              </Label>
              <Input
                id="expense-from"
                type="date"
                value={filters.from}
                onChange={(event) =>
                  setFilters((current) => ({ ...current, from: event.target.value }))
                }
              />
            </div>
            <div className="space-y-1">
              <Label htmlFor="expense-to" className="text-xs">
                Au
              </Label>
              <Input
                id="expense-to"
                type="date"
                value={filters.to}
                onChange={(event) =>
                  setFilters((current) => ({ ...current, to: event.target.value }))
                }
              />
            </div>
            <select
              className="h-10 rounded-md border border-input bg-background px-3 text-sm"
              value={filters.wallet_id}
              onChange={(event) =>
                setFilters((current) => ({
                  ...current,
                  wallet_id: event.target.value,
                }))
              }
            >
              <option value="">Tous les portefeuilles</option>
              {wallets.map((wallet) => (
                <option key={wallet.id} value={wallet.id}>
                  {wallet.name}
                </option>
              ))}
            </select>
            <select
              className="h-10 rounded-md border border-input bg-background px-3 text-sm"
              value={filters.category_id}
              onChange={(event) =>
                setFilters((current) => ({
                  ...current,
                  category_id: event.target.value,
                }))
              }
            >
              <option value="">Toutes les catégories</option>
              {categories.map((category) => (
                <option key={category.id} value={category.id}>
                  {category.name}
                  {category.is_active ? '' : ' (désactivée)'}
                </option>
              ))}
            </select>
            <select
              className="h-10 rounded-md border border-input bg-background px-3 text-sm"
              value={filters.status}
              onChange={(event) =>
                setFilters((current) => ({ ...current, status: event.target.value }))
              }
            >
              <option value="">Tous les statuts</option>
              <option value="POSTED">Enregistrées</option>
              <option value="REVERSED">Annulées</option>
            </select>
            <div className="relative">
              <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
              <Input
                className="w-52 pl-9"
                placeholder="Bénéficiaire, référence..."
                value={searchInput}
                onChange={(event) => setSearchInput(event.target.value)}
              />
            </div>
            <Button type="submit" variant="outline">
              Filtrer
            </Button>
          </form>
        </CardHeader>
        <CardContent>
          {isLoading ? (
            <div className="space-y-3">
              {[0, 1, 2].map((item) => (
                <Skeleton key={item} className="h-16 w-full rounded-xl" />
              ))}
            </div>
          ) : expenses.length === 0 ? (
            <p className="py-8 text-center text-sm text-muted-foreground">
              Aucune dépense pour ces filtres.
            </p>
          ) : (
            <div className="divide-y">
              {expenses.map((expense) => (
                <div
                  key={expense.id}
                  className="flex flex-wrap items-center justify-between gap-3 py-3"
                >
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <p className="font-medium">{expense.category_name}</p>
                      <Badge variant={expense.status === 'REVERSED' ? 'outline' : 'secondary'}>
                        {STATUS_LABELS[expense.status]}
                      </Badge>
                      <span className="inline-flex items-center gap-1 text-xs text-muted-foreground">
                        <Wallet className="h-3 w-3" />
                        {expense.wallet_name}
                      </span>
                    </div>
                    <p className="mt-1 text-xs text-muted-foreground">
                      {formatDate(expense.expense_date)}
                      {expense.beneficiary ? ` · ${expense.beneficiary}` : ''}
                      {expense.reference ? ` · ${expense.reference}` : ''}
                      {expense.payment_method
                        ? ` · ${METHOD_LABELS[expense.payment_method] || expense.payment_method}`
                        : ''}
                    </p>
                    {expense.description ? (
                      <p className="mt-1 text-xs text-muted-foreground">
                        {expense.description}
                      </p>
                    ) : null}
                  </div>
                  <div className="flex items-center gap-4">
                    <p className="text-right font-semibold">
                      {formatCurrency(expense.amount)}
                    </p>
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={expense.status === 'REVERSED'}
                      onClick={() => reverseExpense(expense)}
                    >
                      Annuler
                    </Button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      <Modal isOpen={expenseOpen} onClose={() => setExpenseOpen(false)}>
        <form onSubmit={submitExpense}>
          <ModalHeader>Nouvelle dépense</ModalHeader>
          <ModalBody className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-2">
                <Label htmlFor="expense-category">Catégorie</Label>
                <select
                  id="expense-category"
                  required
                  className="h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
                  value={expenseForm.category_id}
                  onChange={(event) =>
                    setExpenseForm((form) => ({
                      ...form,
                      category_id: event.target.value,
                    }))
                  }
                >
                  <option value="">Choisir</option>
                  {activeCategories.map((category) => (
                    <option key={category.id} value={category.id}>
                      {category.name}
                    </option>
                  ))}
                </select>
              </div>
              <div className="space-y-2">
                <Label htmlFor="expense-wallet">Portefeuille qui paie</Label>
                <select
                  id="expense-wallet"
                  required
                  className="h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
                  value={expenseForm.wallet_id}
                  onChange={(event) =>
                    setExpenseForm((form) => ({
                      ...form,
                      wallet_id: event.target.value,
                    }))
                  }
                >
                  <option value="">Choisir</option>
                  {activeWallets.map((wallet) => (
                    <option key={wallet.id} value={wallet.id}>
                      {wallet.name} · {formatCurrency(wallet.current_balance)}
                    </option>
                  ))}
                </select>
              </div>
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-2">
                <Label htmlFor="expense-amount">Montant (FCFA)</Label>
                <Input
                  id="expense-amount"
                  type="number"
                  min="1"
                  step="0.01"
                  required
                  value={expenseForm.amount}
                  onChange={(event) =>
                    setExpenseForm((form) => ({
                      ...form,
                      amount: event.target.value,
                    }))
                  }
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="expense-date">Date</Label>
                <Input
                  id="expense-date"
                  type="date"
                  required
                  value={expenseForm.expense_date}
                  onChange={(event) =>
                    setExpenseForm((form) => ({
                      ...form,
                      expense_date: event.target.value,
                    }))
                  }
                />
              </div>
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-2">
                <Label htmlFor="expense-beneficiary">Bénéficiaire</Label>
                <Input
                  id="expense-beneficiary"
                  placeholder="Propriétaire, fournisseur..."
                  value={expenseForm.beneficiary}
                  onChange={(event) =>
                    setExpenseForm((form) => ({
                      ...form,
                      beneficiary: event.target.value,
                    }))
                  }
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="expense-method">Moyen de paiement</Label>
                <select
                  id="expense-method"
                  className="h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
                  value={expenseForm.payment_method}
                  onChange={(event) =>
                    setExpenseForm((form) => ({
                      ...form,
                      payment_method: event.target.value,
                    }))
                  }
                >
                  {Object.entries(METHOD_LABELS).map(([value, label]) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </select>
              </div>
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-2">
                <Label htmlFor="expense-reference">Référence</Label>
                <Input
                  id="expense-reference"
                  placeholder="N° reçu, facture..."
                  value={expenseForm.reference}
                  onChange={(event) =>
                    setExpenseForm((form) => ({
                      ...form,
                      reference: event.target.value,
                    }))
                  }
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="expense-justification">Justificatif</Label>
                <Input
                  id="expense-justification"
                  placeholder="Quittance, note..."
                  value={expenseForm.justification}
                  onChange={(event) =>
                    setExpenseForm((form) => ({
                      ...form,
                      justification: event.target.value,
                    }))
                  }
                />
              </div>
            </div>
            <div className="space-y-2">
              <Label htmlFor="expense-attachment">Document justificatif (scan, photo ou PDF)</Label>
              <Input
                id="expense-attachment"
                type="file"
                accept=".jpg,.jpeg,.png,.webp,.pdf"
                onChange={handleAttachmentChange}
                disabled={attachmentUploading}
              />
              {attachmentUploading && (
                <p className="text-xs text-gray-500">Téléversement en cours…</p>
              )}
              {expenseForm.attachment_url && (
                <div className="flex flex-wrap items-center gap-3 text-sm">
                  <a
                    href={scanUrl(expenseForm.attachment_url)}
                    target="_blank"
                    rel="noreferrer"
                    className="font-medium text-primary-600 underline-offset-2 hover:underline dark:text-primary-300"
                  >
                    Voir le justificatif joint
                  </a>
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    onClick={() => setExpenseForm((form) => ({ ...form, attachment_url: '' }))}
                  >
                    Retirer
                  </Button>
                </div>
              )}
            </div>
            <div className="space-y-2">
              <Label htmlFor="expense-description">Description</Label>
              <textarea
                id="expense-description"
                rows={2}
                className="w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
                value={expenseForm.description}
                onChange={(event) =>
                  setExpenseForm((form) => ({
                    ...form,
                    description: event.target.value,
                  }))
                }
              />
            </div>
          </ModalBody>
          <ModalFooter>
            <Button type="button" variant="outline" onClick={() => setExpenseOpen(false)}>
              Annuler
            </Button>
            <Button type="submit" disabled={isSaving}>
              {isSaving ? 'Enregistrement...' : 'Enregistrer'}
            </Button>
          </ModalFooter>
        </form>
      </Modal>

      <Modal isOpen={categoriesOpen} onClose={() => setCategoriesOpen(false)}>
        <ModalHeader>Catégories de dépenses</ModalHeader>
        <ModalBody className="space-y-5">
          <form onSubmit={submitCategory} className="space-y-3 rounded-xl border p-4">
            <p className="text-sm font-medium">
              {editingCategory
                ? `Modifier « ${editingCategory.name} »`
                : 'Ajouter une catégorie'}
            </p>
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-1">
                <Label htmlFor="category-name" className="text-xs">
                  Nom
                </Label>
                <Input
                  id="category-name"
                  required
                  value={categoryForm.name}
                  onChange={(event) =>
                    setCategoryForm((form) => ({ ...form, name: event.target.value }))
                  }
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="category-code" className="text-xs">
                  Code comptable (facultatif)
                </Label>
                <Input
                  id="category-code"
                  placeholder="Pour l'export expert-comptable"
                  value={categoryForm.account_code}
                  onChange={(event) =>
                    setCategoryForm((form) => ({
                      ...form,
                      account_code: event.target.value,
                    }))
                  }
                />
              </div>
            </div>
            <div className="flex gap-2">
              <Button type="submit" size="sm" disabled={isSaving}>
                {editingCategory ? 'Mettre à jour' : 'Ajouter'}
              </Button>
              {editingCategory ? (
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  onClick={() => {
                    setEditingCategory(null)
                    setCategoryForm(emptyCategory)
                  }}
                >
                  Annuler la modification
                </Button>
              ) : null}
            </div>
          </form>

          <div className="max-h-72 space-y-2 overflow-y-auto pr-1">
            {categories.map((category) => (
              <div
                key={category.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border px-3 py-2"
              >
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <p className="text-sm font-medium">{category.name}</p>
                    {category.is_system ? (
                      <Badge variant="outline">Par défaut</Badge>
                    ) : null}
                    {!category.is_active ? (
                      <Badge variant="destructive">Désactivée</Badge>
                    ) : null}
                  </div>
                  {category.account_code ? (
                    <p className="text-xs text-muted-foreground">
                      Compte {category.account_code}
                    </p>
                  ) : null}
                </div>
                <div className="flex items-center gap-1">
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() => startEditCategory(category)}
                    title="Modifier"
                  >
                    <Pencil className="h-4 w-4" />
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => toggleCategory(category)}
                  >
                    {category.is_active ? 'Désactiver' : 'Réactiver'}
                  </Button>
                  {!category.is_system ? (
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => deleteCategory(category)}
                      title="Supprimer"
                    >
                      <Trash2 className="h-4 w-4 text-red-500" />
                    </Button>
                  ) : null}
                </div>
              </div>
            ))}
          </div>

          <p className="flex items-start gap-2 text-xs text-muted-foreground">
            <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
            Le code comptable reste invisible dans le quotidien : il sert
            uniquement à l'export vers votre expert-comptable.
          </p>
        </ModalBody>
        <ModalFooter>
          <Button type="button" variant="outline" onClick={() => setCategoriesOpen(false)}>
            Fermer
          </Button>
        </ModalFooter>
      </Modal>
    </div>
  )
}
