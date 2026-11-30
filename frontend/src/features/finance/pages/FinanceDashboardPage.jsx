import React, { useCallback, useEffect, useMemo, useState } from 'react'
import {
  ArrowLeftRight,
  Banknote,
  Building2,
  Landmark,
  Plus,
  RefreshCw,
  Smartphone,
  Wallet,
} from 'lucide-react'

import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card.jsx'
import { Button } from '@/components/ui/button.jsx'
import { Input } from '@/components/ui/input.jsx'
import { Label } from '@/components/ui/label.jsx'
import { Modal, ModalBody, ModalFooter, ModalHeader } from '@/components/ui/Modal'
import { Badge } from '@/components/ui/badge.jsx'
import { Skeleton } from '@/components/ui/Skeleton'
import { formatCurrency } from '@/lib/utils'
import financeApi from '../api'

const WALLET_TYPES = [
  { value: 'CASH', label: 'Caisse', icon: Banknote },
  { value: 'SAFE', label: 'Coffre', icon: Wallet },
  { value: 'BANK', label: 'Banque', icon: Landmark },
  { value: 'MOBILE_MONEY', label: 'Mobile Money', icon: Smartphone },
  { value: 'OTHER', label: 'Autre', icon: Building2 },
]

const walletTypeMeta = (type) =>
  WALLET_TYPES.find((item) => item.value === type) || WALLET_TYPES[4]

const emptyWallet = { name: '', wallet_type: 'CASH', opening_balance: '', description: '' }
const emptyTransfer = {
  from_wallet_id: '',
  to_wallet_id: '',
  amount: '',
  fee_amount: '',
  reference: '',
  notes: '',
}

export default function FinanceDashboardPage() {
  const [wallets, setWallets] = useState([])
  const [transfers, setTransfers] = useState([])
  const [isLoading, setIsLoading] = useState(true)
  const [isSaving, setIsSaving] = useState(false)
  const [error, setError] = useState('')
  const [walletForm, setWalletForm] = useState(emptyWallet)
  const [transferForm, setTransferForm] = useState(emptyTransfer)
  const [walletModalOpen, setWalletModalOpen] = useState(false)
  const [transferModalOpen, setTransferModalOpen] = useState(false)

  const load = useCallback(async () => {
    setIsLoading(true)
    setError('')
    try {
      const [walletsResponse, transfersResponse] = await Promise.all([
        financeApi.listWallets(),
        financeApi.listTransfers({ limit: 8 }),
      ])
      setWallets(walletsResponse.data.wallets || [])
      setTransfers(transfersResponse.data.transfers || [])
    } catch (err) {
      setError(
        err?.response?.data?.detail?.message ||
          err?.response?.data?.detail ||
          'Impossible de charger la trésorerie.'
      )
    } finally {
      setIsLoading(false)
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  const total = useMemo(
    () => wallets.reduce((sum, wallet) => sum + Number(wallet.current_balance || 0), 0),
    [wallets]
  )

  const submitWallet = async (event) => {
    event.preventDefault()
    setIsSaving(true)
    setError('')
    try {
      await financeApi.createWallet({
        name: walletForm.name,
        wallet_type: walletForm.wallet_type,
        opening_balance: Number(walletForm.opening_balance || 0),
        description: walletForm.description || undefined,
      })
      setWalletForm(emptyWallet)
      setWalletModalOpen(false)
      await load()
    } catch (err) {
      setError(
        err?.response?.data?.detail?.message ||
          err?.response?.data?.detail ||
          'Création impossible.'
      )
    } finally {
      setIsSaving(false)
    }
  }

  const submitTransfer = async (event) => {
    event.preventDefault()
    setIsSaving(true)
    setError('')
    try {
      await financeApi.createTransfer({
        from_wallet_id: Number(transferForm.from_wallet_id),
        to_wallet_id: Number(transferForm.to_wallet_id),
        amount: Number(transferForm.amount),
        fee_amount: Number(transferForm.fee_amount || 0),
        reference: transferForm.reference || undefined,
        notes: transferForm.notes || undefined,
        idempotency_key: `transfer-${Date.now()}-${Math.random().toString(36).slice(2)}`,
      })
      setTransferForm(emptyTransfer)
      setTransferModalOpen(false)
      await load()
    } catch (err) {
      setError(
        err?.response?.data?.detail?.message ||
          err?.response?.data?.detail ||
          'Transfert impossible.'
      )
    } finally {
      setIsSaving(false)
    }
  }

  return (
    <div className="mx-auto w-full max-w-7xl space-y-6 p-4 lg:p-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-sm font-medium text-muted-foreground">Gestion financière</p>
          <h1 className="text-2xl font-semibold tracking-tight">Mon argent disponible</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Une vue simple et fiable de la trésorerie de la pharmacie.
          </p>
        </div>
        <div className="flex gap-2">
          <Button variant="outline" onClick={load} disabled={isLoading}>
            <RefreshCw className="mr-2 h-4 w-4" />
            Actualiser
          </Button>
          <Button variant="outline" onClick={() => setTransferModalOpen(true)}>
            <ArrowLeftRight className="mr-2 h-4 w-4" />
            Transfert
          </Button>
          <Button onClick={() => setWalletModalOpen(true)}>
            <Plus className="mr-2 h-4 w-4" />
            Nouveau portefeuille
          </Button>
        </div>
      </div>

      {error ? (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700 dark:border-red-900/40 dark:bg-red-950/40 dark:text-red-300">
          {error}
        </div>
      ) : null}

      <Card className="overflow-hidden border-0 bg-gradient-to-br from-emerald-600 to-emerald-500 text-white shadow-sm">
        <CardContent className="flex flex-wrap items-center justify-between gap-6 p-6">
          <div>
            <p className="text-sm text-emerald-50/90">Trésorerie totale disponible</p>
            <p className="mt-1 text-3xl font-semibold tracking-tight">
              {formatCurrency(total)}
            </p>
          </div>
          <div className="text-right text-sm text-emerald-50/90">
            <p>{wallets.length} portefeuille(s) actif(s)</p>
            <p className="mt-1">Montants en XOF</p>
          </div>
        </CardContent>
      </Card>

      <section className="space-y-3">
        <h2 className="text-lg font-semibold">Par portefeuille</h2>
        {isLoading ? (
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {[0, 1, 2].map((item) => (
              <Skeleton key={item} className="h-32 w-full rounded-2xl" />
            ))}
          </div>
        ) : wallets.length === 0 ? (
          <Card>
            <CardContent className="py-10 text-center text-sm text-muted-foreground">
              Aucun portefeuille. Créez votre caisse, votre coffre ou votre compte bancaire.
            </CardContent>
          </Card>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {wallets.map((wallet) => {
              const meta = walletTypeMeta(wallet.wallet_type)
              const Icon = meta.icon
              return (
                <Card key={wallet.id}>
                  <CardContent className="flex items-start justify-between p-5">
                    <div>
                      <div className="flex items-center gap-2 text-sm text-muted-foreground">
                        <Icon className="h-4 w-4" />
                        {meta.label}
                      </div>
                      <p className="mt-2 text-lg font-medium">{wallet.name}</p>
                      <p className="mt-1 text-2xl font-semibold tracking-tight">
                        {formatCurrency(wallet.current_balance, wallet.currency)}
                      </p>
                    </div>
                    <Badge variant={wallet.is_active ? 'secondary' : 'outline'}>
                      {wallet.is_active ? 'Actif' : 'Inactif'}
                    </Badge>
                  </CardContent>
                </Card>
              )
            })}
          </div>
        )}
      </section>

      <Card>
        <CardHeader>
          <CardTitle>Derniers transferts</CardTitle>
        </CardHeader>
        <CardContent>
          {transfers.length === 0 ? (
            <p className="text-sm text-muted-foreground">Aucun transfert enregistré.</p>
          ) : (
            <div className="divide-y">
              {transfers.map((transfer) => (
                <div
                  key={transfer.id}
                  className="flex flex-wrap items-center justify-between gap-2 py-3 text-sm"
                >
                  <div>
                    <p className="font-medium">
                      {transfer.from_wallet_name || `Portefeuille ${transfer.from_wallet_id}`}
                      {' → '}
                      {transfer.to_wallet_name || `Portefeuille ${transfer.to_wallet_id}`}
                    </p>
                    <p className="text-xs text-muted-foreground">
                      {transfer.transfer_date}
                      {transfer.reference ? ` · ${transfer.reference}` : ''}
                    </p>
                  </div>
                  <div className="text-right">
                    <p className="font-medium">{formatCurrency(transfer.amount)}</p>
                    {transfer.fee_amount > 0 ? (
                      <p className="text-xs text-muted-foreground">
                        frais {formatCurrency(transfer.fee_amount)}
                      </p>
                    ) : null}
                  </div>
                  <Badge variant={transfer.status === 'CANCELLED' ? 'outline' : 'secondary'}>
                    {transfer.status === 'CANCELLED' ? 'Annulé' : 'Effectué'}
                  </Badge>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      <Modal isOpen={walletModalOpen} onClose={() => setWalletModalOpen(false)}>
        <form onSubmit={submitWallet}>
          <ModalHeader>Nouveau portefeuille</ModalHeader>
          <ModalBody className="space-y-4">
            <div className="space-y-2">
              <Label htmlFor="wallet-name">Nom</Label>
              <Input
                id="wallet-name"
                required
                placeholder="Ex. Caisse comptoir"
                value={walletForm.name}
                onChange={(event) =>
                  setWalletForm((form) => ({ ...form, name: event.target.value }))
                }
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="wallet-type">Type</Label>
              <select
                id="wallet-type"
                className="h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
                value={walletForm.wallet_type}
                onChange={(event) =>
                  setWalletForm((form) => ({ ...form, wallet_type: event.target.value }))
                }
              >
                {WALLET_TYPES.map((type) => (
                  <option key={type.value} value={type.value}>
                    {type.label}
                  </option>
                ))}
              </select>
            </div>
            <div className="space-y-2">
              <Label htmlFor="wallet-opening">Montant déjà présent (FCFA)</Label>
              <Input
                id="wallet-opening"
                type="number"
                min="0"
                step="0.01"
                placeholder="0"
                value={walletForm.opening_balance}
                onChange={(event) =>
                  setWalletForm((form) => ({ ...form, opening_balance: event.target.value }))
                }
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="wallet-description">Note (facultatif)</Label>
              <Input
                id="wallet-description"
                placeholder="Ex. caisse du matin"
                value={walletForm.description}
                onChange={(event) =>
                  setWalletForm((form) => ({ ...form, description: event.target.value }))
                }
              />
            </div>
          </ModalBody>
          <ModalFooter>
            <Button type="button" variant="outline" onClick={() => setWalletModalOpen(false)}>
              Annuler
            </Button>
            <Button type="submit" disabled={isSaving}>
              {isSaving ? 'Enregistrement...' : 'Créer'}
            </Button>
          </ModalFooter>
        </form>
      </Modal>

      <Modal isOpen={transferModalOpen} onClose={() => setTransferModalOpen(false)}>
        <form onSubmit={submitTransfer}>
          <ModalHeader>Transfert entre portefeuilles</ModalHeader>
          <ModalBody className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-2">
                <Label htmlFor="transfer-from">Depuis</Label>
                <select
                  id="transfer-from"
                  required
                  className="h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
                  value={transferForm.from_wallet_id}
                  onChange={(event) =>
                    setTransferForm((form) => ({ ...form, from_wallet_id: event.target.value }))
                  }
                >
                  <option value="">Choisir</option>
                  {wallets.map((wallet) => (
                    <option key={wallet.id} value={wallet.id}>
                      {wallet.name} ({formatCurrency(wallet.current_balance)})
                    </option>
                  ))}
                </select>
              </div>
              <div className="space-y-2">
                <Label htmlFor="transfer-to">Vers</Label>
                <select
                  id="transfer-to"
                  required
                  className="h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
                  value={transferForm.to_wallet_id}
                  onChange={(event) =>
                    setTransferForm((form) => ({ ...form, to_wallet_id: event.target.value }))
                  }
                >
                  <option value="">Choisir</option>
                  {wallets.map((wallet) => (
                    <option key={wallet.id} value={wallet.id}>
                      {wallet.name}
                    </option>
                  ))}
                </select>
              </div>
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-2">
                <Label htmlFor="transfer-amount">Montant (FCFA)</Label>
                <Input
                  id="transfer-amount"
                  type="number"
                  min="1"
                  step="0.01"
                  required
                  value={transferForm.amount}
                  onChange={(event) =>
                    setTransferForm((form) => ({ ...form, amount: event.target.value }))
                  }
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="transfer-fee">Frais (facultatif)</Label>
                <Input
                  id="transfer-fee"
                  type="number"
                  min="0"
                  step="0.01"
                  value={transferForm.fee_amount}
                  onChange={(event) =>
                    setTransferForm((form) => ({ ...form, fee_amount: event.target.value }))
                  }
                />
              </div>
            </div>
            <div className="space-y-2">
              <Label htmlFor="transfer-reference">Référence (facultatif)</Label>
              <Input
                id="transfer-reference"
                value={transferForm.reference}
                onChange={(event) =>
                  setTransferForm((form) => ({ ...form, reference: event.target.value }))
                }
              />
            </div>
          </ModalBody>
          <ModalFooter>
            <Button type="button" variant="outline" onClick={() => setTransferModalOpen(false)}>
              Annuler
            </Button>
            <Button type="submit" disabled={isSaving}>
              {isSaving ? 'Enregistrement...' : 'Transférer'}
            </Button>
          </ModalFooter>
        </form>
      </Modal>
    </div>
  )
}
