import React, { useState, useEffect } from 'react'
import { Settings, Save, Plus, Trash2, Edit, Image, Upload, Palette, Globe, Clock, Mail, Bell, Shield, Database, User, Store, RefreshCw, FileText } from 'lucide-react'
import { useAuth } from '@/hooks/useAuth'
import api from '@/lib/api'
import emecefApi from '@/features/cash/emecefApi'
import { emitPharmacyUpdated } from '@/lib/pharmacy'
import { SECURITY_SETTINGS_UPDATED_EVENT } from '@/hooks/useSessionLock'
import { useToast } from '@/components/common/Toast'
import { Card, CardHeader, CardTitle, CardDescription, CardContent, CardFooter } from '@/components/ui/card.jsx'
import { Button } from '@/components/ui/button.jsx'
import { Input } from '@/components/ui/input.jsx'
import { Label } from '@/components/ui/label.jsx'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select.jsx'
import { Switch } from '@/components/ui/Switch'
import { Badge } from '@/components/ui/badge.jsx'
import { Separator } from '@/components/ui/Separator'
import { Skeleton } from '@/components/ui/Skeleton'
import { Alert } from '@/components/ui/Alert'
import { Tabs, TabsList, TabsTrigger, TabsContent } from '@/components/ui/Tabs'
import { Modal, ModalHeader, ModalBody, ModalFooter } from '@/components/ui/Modal'
import { cn, formatDate } from '@/lib/utils'

/**
 * Settings Page for Pharma 360
 * System configuration and preferences
 * 
 * FRNT-004: Session Administrateur (Gestion utilisateurs/roles)
 */
function SettingsPage() {
  const { user } = useAuth()
  const { addToast } = useToast()
  
  const [settings, setSettings] = useState({})
  const [isLoading, setIsLoading] = useState(true)
  const [isSaving, setIsSaving] = useState(false)
  const [activeTab, setActiveTab] = useState('general')
  const [backupList, setBackupList] = useState([])
  const [isBackupLoading, setIsBackupLoading] = useState(false)
  const [isCreatingBackup, setIsCreatingBackup] = useState(false)

  const [emecefConfig, setEmecefConfig] = useState({
    enabled: false,
    environment: 'test',
    api_token: '',
    ifu: '',
    nim: '',
    operator_name: '',
    operator_id: '',
    default_tax_group: 'A',
    invoice_type: 'FV',
    aib: 'A',
    payment_reference: '',
    base_url: '',
    has_api_token: false,
  })
  const [isEmecefLoading, setIsEmecefLoading] = useState(false)
  const [isEmecefSaving, setIsEmecefSaving] = useState(false)
  const [isEmecefTesting, setIsEmecefTesting] = useState(false)
  const [emecefTest, setEmecefTest] = useState(null)

  // Tabs
  const tabs = [
    { id: 'general', label: 'Général', icon: Settings },
    { id: 'appearance', label: 'Apparence', icon: Palette },
    { id: 'pharmacy', label: 'Pharmacie', icon: Store },
    { id: 'emecef', label: 'e-MECeF', icon: FileText },
    { id: 'notifications', label: 'Notifications', icon: Bell },
    { id: 'security', label: 'Sécurité', icon: Shield },
    { id: 'backup', label: 'Sauvegardes', icon: Database },
  ]

  // Theme options
  const themeOptions = [
    { value: 'light', label: 'Clair' },
    { value: 'dark', label: 'Sombre' },
    { value: 'system', label: 'Système' },
  ]

  // Language options
  const languageOptions = [
    { value: 'fr', label: 'Français' },
    { value: 'en', label: 'English' },
  ]

  // Currency options
  const currencyOptions = [
    { value: 'XOF', label: 'XOF (CFA)' },
    { value: 'EUR', label: 'EUR (Euro)' },
    { value: 'USD', label: 'USD (Dollar)' },
  ]

  // Fetch settings
  useEffect(() => {
    fetchSettings()
    fetchBackups()
    fetchEmecefConfig()
  }, [])

  const fetchSettings = async () => {
    try {
      setIsLoading(true)
      const response = await api.get('/settings')
      setSettings(response.data || {})
    } catch (error) {
      addToast({
        type: 'error',
        title: 'Erreur',
        message: 'Impossible de charger les paramètres'
      })
    } finally {
      setIsLoading(false)
    }
  }

  const fetchBackups = async () => {
    try {
      setIsBackupLoading(true)
      const response = await api.get('/settings/backups')
      setBackupList(response.data.backups || [])
    } catch (error) {
      console.error('Error fetching backups:', error)
    } finally {
      setIsBackupLoading(false)
    }
  }

  const fetchEmecefConfig = async () => {
    try {
      setIsEmecefLoading(true)
      const response = await emecefApi.getConfig()
      setEmecefConfig((prev) => ({ ...prev, ...(response.data || {}) }))
    } catch (error) {
      console.error('Error fetching e-MECeF config:', error)
    } finally {
      setIsEmecefLoading(false)
    }
  }

  const handleEmecefChange = (field, value) => {
    setEmecefConfig((prev) => ({ ...prev, [field]: value }))
    setEmecefTest(null)
  }

  const syncEmecefToGeneralSettings = (config) => {
    setSettings((prev) => ({
      ...prev,
      emecef_enabled: config.enabled,
      emecef_environment: config.environment,
      emecef_api_token: config.api_token,
      emecef_ifu: config.ifu,
      emecef_nim: config.nim,
      emecef_operator_name: config.operator_name,
      emecef_operator_id: config.operator_id,
      emecef_default_tax_group: config.default_tax_group,
      emecef_invoice_type: config.invoice_type,
      emecef_aib: config.aib,
      emecef_payment_reference: config.payment_reference,
    }))
  }

  const handleEmecefSave = async () => {
    setIsEmecefSaving(true)
    try {
      const apiToken = String(emecefConfig.api_token || '').trim()
      const payload = {
        enabled: Boolean(emecefConfig.enabled),
        environment: emecefConfig.environment || 'test',
        ifu: emecefConfig.ifu || '',
        nim: emecefConfig.nim || '',
        operator_name: emecefConfig.operator_name || '',
        operator_id: emecefConfig.operator_id || '',
        default_tax_group: emecefConfig.default_tax_group || 'A',
        invoice_type: emecefConfig.invoice_type || 'FV',
        aib: emecefConfig.aib || 'A',
        payment_reference: emecefConfig.payment_reference || '',
      }
      // Les points masqués signifient « conserver le jeton déjà enregistré ».
      if (apiToken && apiToken !== '••••••••••••') {
        payload.api_token = apiToken
      }

      const response = await emecefApi.saveConfig(payload)
      const saved = response.data || {}
      setEmecefConfig((prev) => ({ ...prev, ...saved }))
      syncEmecefToGeneralSettings(saved)
      setEmecefTest(null)
      addToast({
        type: 'success',
        title: 'Configuration e-MECeF sauvegardée',
        message: saved.has_api_token
          ? 'Le jeton API est conservé côté serveur et masqué dans l’interface.'
          : 'Renseignez le jeton API avant de tester la connexion DGI.',
      })
    } catch (error) {
      addToast({
        type: 'error',
        title: 'Erreur',
        message: error.response?.data?.detail || 'Impossible de sauvegarder la configuration e-MECeF'
      })
    } finally {
      setIsEmecefSaving(false)
    }
  }

  const handleEmecefTest = async () => {
    setIsEmecefTesting(true)
    setEmecefTest(null)
    try {
      const response = await emecefApi.testConnection()
      setEmecefTest({ ok: true, data: response.data || {} })
      addToast({
        type: 'success',
        title: 'Connexion DGI validée',
        message: 'La plateforme e-MECeF répond avec le jeton configuré.'
      })
    } catch (error) {
      const detail = error.response?.data?.detail
      setEmecefTest({
        ok: false,
        message: typeof detail === 'string' ? detail : 'La connexion à la plateforme e-MECeF a échoué.',
      })
      addToast({
        type: 'error',
        title: 'Test e-MECeF impossible',
        message: typeof detail === 'string' ? detail : 'Vérifiez le jeton et l’environnement sélectionné.'
      })
    } finally {
      setIsEmecefTesting(false)
    }
  }

  // Save settings
  const handleSave = async () => {
    setIsSaving(true)
    try {
      await api.put('/settings', settings)
      const pharmacySnapshot = {
        pharmacy_name: settings.pharmacy_name,
        pharmacy_address: settings.pharmacy_address,
        pharmacy_phone: settings.pharmacy_phone,
        pharmacy_email: settings.pharmacy_email,
        pharmacy_license: settings.pharmacy_license,
        pharmacy_tax_id: settings.pharmacy_tax_id,
      }
      try {
        const cached = JSON.parse(
          localStorage.getItem('pharma360_manager_settings') || '{}'
        )
        localStorage.setItem(
          'pharma360_manager_settings',
          JSON.stringify({ ...cached, ...pharmacySnapshot })
        )
      } catch {
        // cache local indisponible : le serveur reste la source de vérité
      }
      emitPharmacyUpdated(pharmacySnapshot)
      // Le verrouillage doit prendre effet immédiatement après la sauvegarde.
      window.dispatchEvent(new CustomEvent(SECURITY_SETTINGS_UPDATED_EVENT))
      addToast({
        type: 'success',
        title: 'Paramètres sauvegardés',
        message: 'Les paramètres ont été mis à jour avec succès'
      })
    } catch (error) {
      addToast({
        type: 'error',
        title: 'Erreur',
        message: error.response?.data?.message || 'Impossible de sauvegarder les paramètres'
      })
    } finally {
      setIsSaving(false)
    }
  }

  // Handle input change
  const handleChange = (e) => {
    const { name, value, type, checked } = e.target
    setSettings(prev => ({
      ...prev,
      [name]: type === 'checkbox' ? checked : value
    }))
  }

  // Handle select change
  const handleSelectChange = (name, value) => {
    setSettings(prev => ({
      ...prev,
      [name]: value
    }))
  }

  // Handle switch change
  const handleSwitchChange = (name, checked) => {
    setSettings(prev => ({
      ...prev,
      [name]: checked
    }))
  }

  // Create backup
  const handleCreateBackup = async () => {
    setIsCreatingBackup(true)
    try {
      await api.post('/settings/backup')
      addToast({
        type: 'success',
        title: 'Sauvegarde créée',
        message: 'Une nouvelle sauvegarde a été créée avec succès'
      })
      fetchBackups()
    } catch (error) {
      addToast({
        type: 'error',
        title: 'Erreur',
        message: error.response?.data?.message || 'Impossible de créer la sauvegarde'
      })
    } finally {
      setIsCreatingBackup(false)
    }
  }

  // Restore backup
  const handleRestoreBackup = async (backupId) => {
    if (!window.confirm('Êtes-vous sûr de vouloir restaurer cette sauvegarde ? Cette action est irréversible.')) {
      return
    }
    
    try {
      await api.post(`/settings/restore/${backupId}`)
      addToast({
        type: 'success',
        title: 'Restauration réussie',
        message: 'La sauvegarde a été restaurée avec succès'
      })
      fetchBackups()
    } catch (error) {
      addToast({
        type: 'error',
        title: 'Erreur',
        message: error.response?.data?.message || 'Impossible de restaurer la sauvegarde'
      })
    }
  }

  // Delete backup
  const handleDeleteBackup = async (backupId) => {
    if (!window.confirm('Êtes-vous sûr de vouloir supprimer cette sauvegarde ?')) {
      return
    }
    
    try {
      await api.delete(`/settings/backups/${backupId}`)
      addToast({
        type: 'success',
        title: 'Sauvegarde supprimée',
        message: 'La sauvegarde a été supprimée avec succès'
      })
      fetchBackups()
    } catch (error) {
      addToast({
        type: 'error',
        title: 'Erreur',
        message: error.response?.data?.message || 'Impossible de supprimer la sauvegarde'
      })
    }
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <Card>
        <CardHeader>
          <CardTitle>Paramètres Système</CardTitle>
          <CardDescription>
            Configuration et préférences de l'application
          </CardDescription>
        </CardHeader>
        <CardContent>
          <Alert variant="info" className="flex items-start gap-3">
            <Settings className="w-4 h-4 flex-shrink-0" />
            <div>
              <p className="font-medium">Configuration de Pharma 360</p>
              <p className="text-sm text-gray-600 dark:text-gray-400">
                Modifiez les paramètres de votre application. N'oubliez pas de sauvegarder après vos modifications.
              </p>
            </div>
          </Alert>
        </CardContent>
      </Card>

      {/* Tabs */}
      <Tabs value={activeTab} onValueChange={setActiveTab} className="space-y-6">
        <TabsList className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-7">
          {tabs.map((tab) => (
            <TabsTrigger key={tab.id} value={tab.id} className="flex items-center gap-2">
              <tab.icon className="w-4 h-4" />
              <span>{tab.label}</span>
            </TabsTrigger>
          ))}
        </TabsList>

        {/* General Tab */}
        <TabsContent value="general" className="space-y-6">
          <Card>
            <CardHeader>
              <CardTitle>Paramètres Généraux</CardTitle>
              <CardDescription>
                Configuration de base de l'application
              </CardDescription>
            </CardHeader>
            <CardContent>
              {isLoading ? (
                <div className="space-y-4">
                  <Skeleton className="h-8 w-full" />
                  <Skeleton className="h-8 w-full" />
                  <Skeleton className="h-8 w-full" />
                </div>
              ) : (
                <div className="space-y-6">
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                    <div className="space-y-2">
                      <Label htmlFor="app_name">Nom de l'Application</Label>
                      <Input
                        id="app_name"
                        name="app_name"
                        value={settings.app_name || 'Pharma 360'}
                        readOnly
                        disabled
                        placeholder="Nom de l'application"
                      />
                      <p className="text-xs text-gray-500 dark:text-gray-400">
                        Le nom du logiciel est fixe et ne peut pas être modifié.
                      </p>
                    </div>
                    <div className="space-y-2">
                      <Label htmlFor="version">Version</Label>
                      <Input
                        id="version"
                        name="version"
                        value={settings.version || '1.0.0'}
                        onChange={handleChange}
                        placeholder="Version"
                        readOnly
                      />
                    </div>
                    <div className="space-y-2">
                      <Label htmlFor="currency">Devise</Label>
                      <Select
                        value={settings.currency || 'XOF'}
                        onValueChange={(value) => handleSelectChange('currency', value)}
                      >
                        <SelectTrigger>
                          <SelectValue placeholder="Sélectionnez une devise" />
                        </SelectTrigger>
                        <SelectContent>
                          {currencyOptions.map((option) => (
                            <SelectItem key={option.value} value={option.value}>
                              {option.label}
                            </SelectItem>
                          ))}
                        </SelectContent>
                      </Select>
                    </div>
                    <div className="space-y-2">
                      <Label htmlFor="language">Langue</Label>
                      <Select
                        value={settings.language || 'fr'}
                        onValueChange={(value) => handleSelectChange('language', value)}
                      >
                        <SelectTrigger>
                          <SelectValue placeholder="Sélectionnez une langue" />
                        </SelectTrigger>
                        <SelectContent>
                          {languageOptions.map((option) => (
                            <SelectItem key={option.value} value={option.value}>
                              {option.label}
                            </SelectItem>
                          ))}
                        </SelectContent>
                      </Select>
                    </div>
                  </div>

                  <Separator />

                  <div className="space-y-4">
                    <div className="flex items-center justify-between">
                      <div>
                        <Label>Mode Maintenance</Label>
                        <p className="text-sm text-gray-500 dark:text-gray-400">
                          Activez le mode maintenance pour bloquer l'accès aux utilisateurs
                        </p>
                      </div>
                      <Switch
                        checked={settings.maintenance_mode || false}
                        onCheckedChange={(checked) => handleSwitchChange('maintenance_mode', checked)}
                      />
                    </div>

                    <div className="flex items-center justify-between">
                      <div>
                        <Label>Debug Mode</Label>
                        <p className="text-sm text-gray-500 dark:text-gray-400">
                          Activez le mode debug pour afficher les logs détaillés
                        </p>
                      </div>
                      <Switch
                        checked={settings.debug_mode || false}
                        onCheckedChange={(checked) => handleSwitchChange('debug_mode', checked)}
                      />
                    </div>
                  </div>
                </div>
              )}
            </CardContent>
            <CardFooter>
              <Button onClick={handleSave} isLoading={isSaving}>
                <Save className="w-4 h-4 mr-2" />
                Sauvegarder les Paramètres
              </Button>
            </CardFooter>
          </Card>
        </TabsContent>

        {/* Appearance Tab */}
        <TabsContent value="appearance" className="space-y-6">
          <Card>
            <CardHeader>
              <CardTitle>Paramètres d'Apparence</CardTitle>
              <CardDescription>
                Personnalisez l'apparence de l'application
              </CardDescription>
            </CardHeader>
            <CardContent>
              {isLoading ? (
                <div className="space-y-4">
                  <Skeleton className="h-8 w-full" />
                  <Skeleton className="h-8 w-full" />
                </div>
              ) : (
                <div className="space-y-6">
                  <div className="space-y-2">
                    <Label htmlFor="theme">Thème</Label>
                    <Select
                      value={settings.theme || 'system'}
                      onValueChange={(value) => handleSelectChange('theme', value)}
                    >
                      <SelectTrigger>
                        <SelectValue placeholder="Sélectionnez un thème" />
                      </SelectTrigger>
                      <SelectContent>
                        {themeOptions.map((option) => (
                          <SelectItem key={option.value} value={option.value}>
                            {option.label}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  </div>

                  <div className="space-y-4">
                    <div className="flex items-center justify-between">
                      <div>
                        <Label>Thème Clair par Défaut</Label>
                        <p className="text-sm text-gray-500 dark:text-gray-400">
                          Utiliser le thème clair comme thème par défaut
                        </p>
                      </div>
                      <Switch
                        checked={settings.default_light ?? true}
                        onCheckedChange={(checked) => handleSwitchChange('default_light', checked)}
                      />
                    </div>

                    <div className="flex items-center justify-between">
                      <div>
                        <Label>Animations</Label>
                        <p className="text-sm text-gray-500 dark:text-gray-400">
                          Activer les animations de l'interface
                        </p>
                      </div>
                      <Switch
                        checked={settings.animations !== false}
                        onCheckedChange={(checked) => handleSwitchChange('animations', checked)}
                      />
                    </div>

                    <div className="flex items-center justify-between">
                      <div>
                        <Label>Mode Sombre Automatique</Label>
                        <p className="text-sm text-gray-500 dark:text-gray-400">
                          Basculer automatiquement en mode sombre selon les préférences système
                        </p>
                      </div>
                      <Switch
                        checked={settings.auto_dark_mode || false}
                        onCheckedChange={(checked) => handleSwitchChange('auto_dark_mode', checked)}
                      />
                    </div>
                  </div>
                </div>
              )}
            </CardContent>
            <CardFooter>
              <Button onClick={handleSave} isLoading={isSaving}>
                <Save className="w-4 h-4 mr-2" />
                Sauvegarder les Paramètres
              </Button>
            </CardFooter>
          </Card>
        </TabsContent>

        {/* Pharmacy Tab */}
        <TabsContent value="pharmacy" className="space-y-6">
          <Card>
            <CardHeader>
              <CardTitle>Paramètres de la Pharmacie</CardTitle>
              <CardDescription>
                Informations spécifiques à votre officine
              </CardDescription>
            </CardHeader>
            <CardContent>
              {isLoading ? (
                <div className="space-y-4">
                  <Skeleton className="h-8 w-full" />
                  <Skeleton className="h-8 w-full" />
                  <Skeleton className="h-8 w-full" />
                </div>
              ) : (
                <div className="space-y-6">
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                    <div className="space-y-2">
                      <Label htmlFor="pharmacy_name">Nom de la Pharmacie</Label>
                      <Input
                        id="pharmacy_name"
                        name="pharmacy_name"
                        value={settings.pharmacy_name || ''}
                        onChange={handleChange}
                        placeholder="Nom de votre pharmacie"
                      />
                    </div>
                    <div className="space-y-2">
                      <Label htmlFor="pharmacy_address">Adresse</Label>
                      <Input
                        id="pharmacy_address"
                        name="pharmacy_address"
                        value={settings.pharmacy_address || ''}
                        onChange={handleChange}
                        placeholder="Adresse complète"
                      />
                    </div>
                    <div className="space-y-2">
                      <Label htmlFor="pharmacy_phone">Téléphone</Label>
                      <Input
                        id="pharmacy_phone"
                        name="pharmacy_phone"
                        value={settings.pharmacy_phone || ''}
                        onChange={handleChange}
                        placeholder="Numéro de téléphone"
                      />
                    </div>
                    <div className="space-y-2">
                      <Label htmlFor="pharmacy_email">Email</Label>
                      <Input
                        id="pharmacy_email"
                        name="pharmacy_email"
                        type="email"
                        value={settings.pharmacy_email || ''}
                        onChange={handleChange}
                        placeholder="Email de la pharmacie"
                      />
                    </div>
                    <div className="space-y-2">
                      <Label htmlFor="pharmacy_license">Numéro de Licence</Label>
                      <Input
                        id="pharmacy_license"
                        name="pharmacy_license"
                        value={settings.pharmacy_license || ''}
                        onChange={handleChange}
                        placeholder="Numéro de licence"
                      />
                    </div>
                    <div className="space-y-2">
                      <Label htmlFor="pharmacy_tax_id">Identifiant Fiscal</Label>
                      <Input
                        id="pharmacy_tax_id"
                        name="pharmacy_tax_id"
                        value={settings.pharmacy_tax_id || ''}
                        onChange={handleChange}
                        placeholder="Identifiant fiscal"
                      />
                    </div>
                    <div className="space-y-2">
                      <Label htmlFor="tax_rate">Taux de TVA (%)</Label>
                      <Input
                        id="tax_rate"
                        name="tax_rate"
                        type="number"
                        min={0}
                        step="0.1"
                        value={settings.tax_rate ?? 0}
                        onChange={handleChange}
                        placeholder="Ex. 18"
                      />
                      <p className="text-xs text-gray-500 dark:text-gray-400">
                        Appliqué automatiquement aux facturations.
                      </p>
                    </div>
                  </div>

                  <Separator />

                  <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                    <div className="space-y-2">
                      <Label htmlFor="default_stock_threshold">Seuil de Stock par Défaut</Label>
                      <Input
                        id="default_stock_threshold"
                        name="default_stock_threshold"
                        type="number"
                        value={settings.default_stock_threshold || 10}
                        onChange={handleChange}
                        placeholder="Seuil minimum"
                        min={0}
                      />
                    </div>
                    <div className="space-y-2">
                      <Label htmlFor="expiry_warning_days">Jours avant Péremption</Label>
                      <Input
                        id="expiry_warning_days"
                        name="expiry_warning_days"
                        type="number"
                        value={settings.expiry_warning_days || 30}
                        onChange={handleChange}
                        placeholder="Jours avant alerte"
                        min={0}
                      />
                    </div>
                  </div>

                  <div className="space-y-4">
                    <div className="flex items-center justify-between">
                      <div>
                        <Label>Activer les Alertes de Stock</Label>
                        <p className="text-sm text-gray-500 dark:text-gray-400">
                          Recevoir des alertes lorsque le stock est faible
                        </p>
                      </div>
                      <Switch
                        checked={settings.stock_alerts !== false}
                        onCheckedChange={(checked) => handleSwitchChange('stock_alerts', checked)}
                      />
                    </div>

                    <div className="flex items-center justify-between">
                      <div>
                        <Label>Activer les Alertes de Péremption</Label>
                        <p className="text-sm text-gray-500 dark:text-gray-400">
                          Recevoir des alertes pour les produits proches de la péremption
                        </p>
                      </div>
                      <Switch
                        checked={settings.expiry_alerts !== false}
                        onCheckedChange={(checked) => handleSwitchChange('expiry_alerts', checked)}
                      />
                    </div>

                    <div className="flex items-center justify-between">
                      <div>
                        <Label>Utiliser FEFO/FIFO</Label>
                        <p className="text-sm text-gray-500 dark:text-gray-400">
                          Sélection automatique des lots par date de péremption (FEFO)
                        </p>
                      </div>
                      <Switch
                        checked={settings.fefo_enabled !== false}
                        onCheckedChange={(checked) => handleSwitchChange('fefo_enabled', checked)}
                      />
                    </div>
                  </div>
                </div>
              )}
            </CardContent>
            <CardFooter>
              <Button onClick={handleSave} isLoading={isSaving}>
                <Save className="w-4 h-4 mr-2" />
                Sauvegarder les Paramètres
              </Button>
            </CardFooter>
          </Card>
        </TabsContent>

        {/* e-MECeF Tab */}
        <TabsContent value="emecef" className="space-y-6">
          <Card>
            <CardHeader>
              <CardTitle>Facturation normalisée e-MECeF / SyGMEF</CardTitle>
              <CardDescription>
                Configuration de l’API de la DGI Bénin pour les factures et tickets de caisse certifiés
              </CardDescription>
            </CardHeader>
            <CardContent>
              {isEmecefLoading ? (
                <div className="space-y-4">
                  <Skeleton className="h-8 w-full" />
                  <Skeleton className="h-8 w-full" />
                  <Skeleton className="h-8 w-full" />
                </div>
              ) : (
                <div className="space-y-6">
                  <Alert variant="info" className="flex items-start gap-3">
                    <FileText className="w-4 h-4 flex-shrink-0" />
                    <div>
                      <p className="font-medium">Code MECeF/DGI officiel</p>
                      <p className="text-sm text-gray-600 dark:text-gray-400">
                        Le code MECeF, le NIM, les compteurs et le QR code sont fournis par la DGI après
                        confirmation. Pharma 360 ne génère aucun identifiant fiscal localement.
                      </p>
                      {emecefConfig.base_url && (
                        <p className="mt-1 font-mono text-xs text-gray-500 dark:text-gray-400">
                          {emecefConfig.base_url}
                        </p>
                      )}
                    </div>
                  </Alert>

                  <div className="flex items-center justify-between rounded-lg border p-4">
                    <div>
                      <Label>Activer la certification e-MECeF</Label>
                      <p className="text-sm text-gray-500 dark:text-gray-400">
                        Émettre une facture normalisée dès l’encaissement d’une vente.
                      </p>
                    </div>
                    <Switch
                      checked={Boolean(emecefConfig.enabled)}
                      onCheckedChange={(checked) => handleEmecefChange('enabled', checked)}
                    />
                  </div>

                  <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                    <div className="space-y-2">
                      <Label htmlFor="emecef_environment">Environnement</Label>
                      <Select
                        value={emecefConfig.environment || 'test'}
                        onValueChange={(value) => handleEmecefChange('environment', value)}
                      >
                        <SelectTrigger id="emecef_environment">
                          <SelectValue />
                        </SelectTrigger>
                        <SelectContent>
                          <SelectItem value="test">Test (développeurs DGI)</SelectItem>
                          <SelectItem value="production">Production (SyGMEF)</SelectItem>
                        </SelectContent>
                      </Select>
                      <p className="text-xs text-gray-500 dark:text-gray-400">
                        Utilisez l’environnement de test jusqu’à l’obtention de vos accès de production.
                      </p>
                    </div>

                    <div className="space-y-2">
                      <Label htmlFor="emecef_api_token">Jeton API SyGMEF</Label>
                      <Input
                        id="emecef_api_token"
                        type="password"
                        autoComplete="off"
                        value={emecefConfig.api_token || ''}
                        onChange={(event) => handleEmecefChange('api_token', event.target.value)}
                        placeholder={
                          emecefConfig.has_api_token ? 'Jeton déjà configuré' : 'Bearer token fourni par la DGI'
                        }
                      />
                      <p className="text-xs text-gray-500 dark:text-gray-400">
                        {emecefConfig.has_api_token
                          ? 'Laissez les points masqués pour conserver le jeton enregistré.'
                          : 'Le jeton est stocké côté serveur et masqué dans toutes les réponses API.'}
                      </p>
                    </div>

                    <div className="space-y-2">
                      <Label htmlFor="emecef_ifu">IFU de la pharmacie</Label>
                      <Input
                        id="emecef_ifu"
                        value={emecefConfig.ifu || ''}
                        onChange={(event) => handleEmecefChange('ifu', event.target.value)}
                        placeholder="Identifiant fiscal unique"
                      />
                    </div>

                    <div className="space-y-2">
                      <Label htmlFor="emecef_nim">NIM</Label>
                      <Input
                        id="emecef_nim"
                        value={emecefConfig.nim || ''}
                        onChange={(event) => handleEmecefChange('nim', event.target.value)}
                        placeholder="Numéro d’identification de machine"
                      />
                    </div>

                    <div className="space-y-2">
                      <Label htmlFor="emecef_operator_name">Nom de l’opérateur</Label>
                      <Input
                        id="emecef_operator_name"
                        value={emecefConfig.operator_name || ''}
                        onChange={(event) => handleEmecefChange('operator_name', event.target.value)}
                        placeholder="Nom transmis à la DGI"
                      />
                    </div>

                    <div className="space-y-2">
                      <Label htmlFor="emecef_operator_id">Identifiant opérateur</Label>
                      <Input
                        id="emecef_operator_id"
                        value={emecefConfig.operator_id || ''}
                        onChange={(event) => handleEmecefChange('operator_id', event.target.value)}
                        placeholder="Ex. CAISSE-01"
                      />
                    </div>

                    <div className="space-y-2">
                      <Label htmlFor="emecef_default_tax_group">Groupe de taxe par défaut</Label>
                      <Select
                        value={emecefConfig.default_tax_group || 'A'}
                        onValueChange={(value) => handleEmecefChange('default_tax_group', value)}
                      >
                        <SelectTrigger id="emecef_default_tax_group">
                          <SelectValue />
                        </SelectTrigger>
                        <SelectContent>
                          {['A', 'B', 'C', 'D', 'E', 'F'].map((group) => (
                            <SelectItem key={group} value={group}>{group}</SelectItem>
                          ))}
                        </SelectContent>
                      </Select>
                      <p className="text-xs text-gray-500 dark:text-gray-400">
                        Les lignes à 18 % utilisent le groupe B ; les lignes non taxées le groupe A.
                      </p>
                    </div>

                    <div className="space-y-2">
                      <Label htmlFor="emecef_invoice_type">Type de facture</Label>
                      <Select
                        value={emecefConfig.invoice_type || 'FV'}
                        onValueChange={(value) => handleEmecefChange('invoice_type', value)}
                      >
                        <SelectTrigger id="emecef_invoice_type">
                          <SelectValue />
                        </SelectTrigger>
                        <SelectContent>
                          <SelectItem value="FV">FV — Facture de vente</SelectItem>
                          <SelectItem value="FA">FA — Facture d’avoir</SelectItem>
                          <SelectItem value="EV">EV — Facture d’exportation</SelectItem>
                          <SelectItem value="EA">EA — Avoir d’exportation</SelectItem>
                        </SelectContent>
                      </Select>
                    </div>

                    <div className="space-y-2">
                      <Label htmlFor="emecef_aib">Groupe AIB</Label>
                      <Select
                        value={emecefConfig.aib || 'A'}
                        onValueChange={(value) => handleEmecefChange('aib', value)}
                      >
                        <SelectTrigger id="emecef_aib">
                          <SelectValue />
                        </SelectTrigger>
                        <SelectContent>
                          <SelectItem value="A">A</SelectItem>
                          <SelectItem value="B">B</SelectItem>
                        </SelectContent>
                      </Select>
                    </div>

                    <div className="space-y-2">
                      <Label htmlFor="emecef_payment_reference">Préfixe de référence</Label>
                      <Input
                        id="emecef_payment_reference"
                        value={emecefConfig.payment_reference || ''}
                        onChange={(event) => handleEmecefChange('payment_reference', event.target.value)}
                        placeholder="Ex. PHARMA360"
                      />
                      <p className="text-xs text-gray-500 dark:text-gray-400">
                        Préfixe de la référence idempotente transmise à la DGI.
                      </p>
                    </div>
                  </div>

                  {emecefTest && (
                    <Alert variant={emecefTest.ok ? 'success' : 'danger'}>
                      <div>
                        <p className="font-medium">
                          {emecefTest.ok
                            ? `Connexion validée${emecefTest.data?.version ? ` — version ${emecefTest.data.version}` : ''}`
                            : 'Connexion refusée'}
                        </p>
                        {emecefTest.ok ? (
                          <p className="text-sm">
                            {emecefTest.data?.ifu ? `IFU DGI : ${emecefTest.data.ifu}` : 'Le jeton API est valide.'}
                            {emecefTest.data?.nim ? ` — NIM : ${emecefTest.data.nim}` : ''}
                          </p>
                        ) : (
                          <p className="text-sm">{emecefTest.message}</p>
                        )}
                      </div>
                    </Alert>
                  )}
                </div>
              )}
            </CardContent>
            <CardFooter className="gap-3">
              <Button onClick={handleEmecefSave} isLoading={isEmecefSaving}>
                <Save className="w-4 h-4 mr-2" />
                Sauvegarder la configuration
              </Button>
              <Button variant="outline" onClick={handleEmecefTest} isLoading={isEmecefTesting}>
                <RefreshCw className="w-4 h-4 mr-2" />
                Tester la connexion DGI
              </Button>
            </CardFooter>
          </Card>
        </TabsContent>

        {/* Notifications Tab */}
        <TabsContent value="notifications" className="space-y-6">
          <Card>
            <CardHeader>
              <CardTitle>Paramètres de Notifications</CardTitle>
              <CardDescription>
                Configurez les notifications de l'application
              </CardDescription>
            </CardHeader>
            <CardContent>
              {isLoading ? (
                <div className="space-y-4">
                  <Skeleton className="h-8 w-full" />
                  <Skeleton className="h-8 w-full" />
                </div>
              ) : (
                <div className="space-y-6">
                  <div className="space-y-4">
                    <div className="flex items-center justify-between">
                      <div>
                        <Label>Notifications par Email</Label>
                        <p className="text-sm text-gray-500 dark:text-gray-400">
                          Recevoir les notifications par email
                        </p>
                      </div>
                      <Switch
                        checked={settings.email_notifications !== false}
                        onCheckedChange={(checked) => handleSwitchChange('email_notifications', checked)}
                      />
                    </div>

                    <div className="flex items-center justify-between">
                      <div>
                        <Label>Notifications Push</Label>
                        <p className="text-sm text-gray-500 dark:text-gray-400">
                          Recevoir les notifications push dans l'application
                        </p>
                      </div>
                      <Switch
                        checked={settings.push_notifications !== false}
                        onCheckedChange={(checked) => handleSwitchChange('push_notifications', checked)}
                      />
                    </div>

                    <div className="flex items-center justify-between">
                      <div>
                        <Label>Notifications Sonores</Label>
                        <p className="text-sm text-gray-500 dark:text-gray-400">
                          Activer les alertes sonores
                        </p>
                      </div>
                      <Switch
                        checked={settings.sound_notifications !== false}
                        onCheckedChange={(checked) => handleSwitchChange('sound_notifications', checked)}
                      />
                    </div>

                    <div className="flex items-center justify-between">
                      <div>
                        <Label>Notifications de Vente</Label>
                        <p className="text-sm text-gray-500 dark:text-gray-400">
                          Recevoir des notifications pour chaque vente
                        </p>
                      </div>
                      <Switch
                        checked={settings.sale_notifications !== false}
                        onCheckedChange={(checked) => handleSwitchChange('sale_notifications', checked)}
                      />
                    </div>

                    <div className="flex items-center justify-between">
                      <div>
                        <Label>Notifications de Stock</Label>
                        <p className="text-sm text-gray-500 dark:text-gray-400">
                          Recevoir des notifications pour les alertes de stock
                        </p>
                      </div>
                      <Switch
                        checked={settings.stock_notifications !== false}
                        onCheckedChange={(checked) => handleSwitchChange('stock_notifications', checked)}
                      />
                    </div>
                  </div>

                  <Separator />

                  <div className="space-y-2">
                    <Label htmlFor="notification_email">Email de Notification</Label>
                    <Input
                      id="notification_email"
                      name="notification_email"
                      type="email"
                      value={settings.notification_email || ''}
                      onChange={handleChange}
                      placeholder="email@pharmacie.com"
                    />
                    <p className="text-sm text-gray-500 dark:text-gray-400">
                      Email pour recevoir les notifications (laisser vide pour utiliser l'email de l'administrateur)
                    </p>
                  </div>
                </div>
              )}
            </CardContent>
            <CardFooter>
              <Button onClick={handleSave} isLoading={isSaving}>
                <Save className="w-4 h-4 mr-2" />
                Sauvegarder les Paramètres
              </Button>
            </CardFooter>
          </Card>
        </TabsContent>

        {/* Security Tab */}
        <TabsContent value="security" className="space-y-6">
          <Card>
            <CardHeader>
              <CardTitle>Paramètres de Sécurité</CardTitle>
              <CardDescription>
                Configuration de la sécurité de l'application
              </CardDescription>
            </CardHeader>
            <CardContent>
              {isLoading ? (
                <div className="space-y-4">
                  <Skeleton className="h-8 w-full" />
                  <Skeleton className="h-8 w-full" />
                </div>
              ) : (
                <div className="space-y-6">
                  <div className="space-y-4">
                    <div className="flex items-center justify-between">
                      <div>
                        <Label>Authentification à 2 Facteurs</Label>
                        <p className="text-sm text-gray-500 dark:text-gray-400">
                          Exiger l'authentification à 2 facteurs pour les administrateurs
                        </p>
                      </div>
                      <Switch
                        checked={settings.two_factor_auth || false}
                        onCheckedChange={(checked) => handleSwitchChange('two_factor_auth', checked)}
                      />
                    </div>

                    <div className="flex items-center justify-between">
                      <div>
                        <Label>Verrouillage de Session</Label>
                        <p className="text-sm text-gray-500 dark:text-gray-400">
                          Verrouiller automatiquement la session après inactivité
                        </p>
                      </div>
                      <Switch
                        checked={settings.session_lock !== false}
                        onCheckedChange={(checked) => handleSwitchChange('session_lock', checked)}
                      />
                    </div>

                    <div className="flex items-center justify-between">
                      <div>
                        <Label>Durée de Session (minutes)</Label>
                        <p className="text-sm text-gray-500 dark:text-gray-400">
                          Durée avant verrouillage automatique de la session
                        </p>
                      </div>
                      <Input
                        type="number"
                        value={settings.session_timeout || 30}
                        onChange={(e) => handleChange(e)}
                        name="session_timeout"
                        className="w-24"
                        min={5}
                        max={1440}
                      />
                    </div>

                    <div className="flex items-center justify-between">
                      <div>
                        <Label>Limite de Tentatives de Connexion</Label>
                        <p className="text-sm text-gray-500 dark:text-gray-400">
                          Nombre maximum de tentatives de connexion avant blocage
                        </p>
                      </div>
                      <Input
                        type="number"
                        value={settings.login_attempts || 5}
                        onChange={(e) => handleChange(e)}
                        name="login_attempts"
                        className="w-24"
                        min={1}
                        max={20}
                      />
                    </div>

                    <div className="flex items-center justify-between">
                      <div>
                        <Label>Durée de Blocage (minutes)</Label>
                        <p className="text-sm text-gray-500 dark:text-gray-400">
                          Durée de blocage après dépassement des tentatives
                        </p>
                      </div>
                      <Input
                        type="number"
                        value={settings.lockout_duration || 15}
                        onChange={(e) => handleChange(e)}
                        name="lockout_duration"
                        className="w-24"
                        min={1}
                        max={1440}
                      />
                    </div>

                    <div className="flex items-center justify-between">
                      <div>
                        <Label>Chiffrement des Données</Label>
                        <p className="text-sm text-gray-500 dark:text-gray-400">
                          Activer le chiffrement des données sensibles
                        </p>
                      </div>
                      <Switch
                        checked={settings.data_encryption !== false}
                        onCheckedChange={(checked) => handleSwitchChange('data_encryption', checked)}
                      />
                    </div>

                    <div className="flex items-center justify-between">
                      <div>
                        <Label>Audit des Actions</Label>
                        <p className="text-sm text-gray-500 dark:text-gray-400">
                          Enregistrer toutes les actions des utilisateurs
                        </p>
                      </div>
                      <Switch
                        checked={settings.audit_logging !== false}
                        onCheckedChange={(checked) => handleSwitchChange('audit_logging', checked)}
                      />
                    </div>
                  </div>
                </div>
              )}
            </CardContent>
            <CardFooter>
              <Button onClick={handleSave} isLoading={isSaving}>
                <Save className="w-4 h-4 mr-2" />
                Sauvegarder les Paramètres
              </Button>
            </CardFooter>
          </Card>
        </TabsContent>

        {/* Backup Tab */}
        <TabsContent value="backup" className="space-y-6">
          <Card>
            <CardHeader>
              <CardTitle>Gestion des Sauvegardes</CardTitle>
              <CardDescription>
                Créez et gérez les sauvegardes de votre base de données
              </CardDescription>
            </CardHeader>
            <CardContent>
              <Alert variant="info" className="flex items-start gap-3 mb-6">
                <Database className="w-4 h-4 flex-shrink-0" />
                <div>
                  <p className="font-medium">Sauvegardes Automatiques</p>
                  <p className="text-sm text-gray-600 dark:text-gray-400">
                    Les sauvegardes sont créées automatiquement chaque jour à minuit.
                    Vous pouvez également créer des sauvegardes manuelles à tout moment.
                  </p>
                </div>
              </Alert>

              <div className="flex justify-end mb-6">
                <Button onClick={handleCreateBackup} isLoading={isCreatingBackup}>
                  <Plus className="w-4 h-4 mr-2" />
                  Créer une Sauvegarde
                </Button>
              </div>

              {isBackupLoading ? (
                <div className="space-y-4">
                  {[1, 2, 3].map((i) => (
                    <Skeleton key={i} className="h-16 w-full" />
                  ))}
                </div>
              ) : backupList.length === 0 ? (
                <div className="text-center py-12">
                  <Database className="w-16 h-16 mx-auto text-gray-300 mb-4" />
                  <p className="text-gray-500">Aucune sauvegarde disponible</p>
                  <p className="text-sm text-gray-400 mt-2">
                    Créez une sauvegarde pour commencer
                  </p>
                </div>
              ) : (
                <div className="space-y-4">
                  {backupList.map((backup) => (
                    <Card key={backup.id} className="hover:shadow-md transition-shadow">
                      <CardContent className="p-4">
                        <div className="flex items-center justify-between">
                          <div className="flex items-center gap-4">
                            <div className="p-3 bg-primary-100 dark:bg-primary-900/30 rounded-lg">
                              <Database className="w-5 h-5 text-primary-600 dark:text-primary-400" />
                            </div>
                            <div>
                              <p className="font-medium">
                                Sauvegarde #{backup.id}
                              </p>
                              <p className="text-sm text-gray-500 dark:text-gray-400">
                                {formatDate(backup.created_at)} à {new Date(backup.created_at).toLocaleTimeString()}
                              </p>
                            </div>
                          </div>
                          <div className="flex items-center gap-2">
                            <Badge variant="secondary">
                              {backup.size ? (Math.round(backup.size / 1024 / 1024 * 100) / 100).toFixed(2) + ' MB' : 'N/A'}
                            </Badge>
                            <Button
                              variant="outline"
                              size="sm"
                              onClick={() => handleRestoreBackup(backup.id)}
                            >
                              <RefreshCw className="w-4 h-4" />
                              Restaurer
                            </Button>
                            <Button
                              variant="outline"
                              size="sm"
                              onClick={() => handleDeleteBackup(backup.id)}
                              className="text-danger-500 hover:text-danger-600"
                            >
                              <Trash2 className="w-4 h-4" />
                              Supprimer
                            </Button>
                          </div>
                        </div>
                      </CardContent>
                    </Card>
                  ))}
                </div>
              )}
            </CardContent>
            <CardFooter>
              <Button onClick={handleCreateBackup} isLoading={isCreatingBackup}>
                <Plus className="w-4 h-4 mr-2" />
                Créer une Nouvelle Sauvegarde
              </Button>
            </CardFooter>
          </Card>
        </TabsContent>
      </Tabs>
    </div>
  )
}

export default SettingsPage
