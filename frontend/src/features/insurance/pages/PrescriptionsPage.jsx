import React, { useCallback, useEffect, useState } from 'react'
import {
  FileText, Search, Download, Eye, Pencil, Users, Stethoscope,
  Building2, ChevronLeft, ChevronRight, Plus,
} from 'lucide-react'
import { API_BASE_URL } from '@/lib/constants'
import { useToast } from '@/components/common/Toast'
import { useAuth } from '@/hooks/useAuth'
import { Button } from '@/components/ui/button.jsx'
import { Input } from '@/components/ui/input.jsx'
import { Label } from '@/components/ui/label.jsx'
import { Card, CardHeader, CardTitle, CardContent, CardDescription } from '@/components/ui/card.jsx'
import { Badge } from '@/components/ui/badge.jsx'
import {
  Table, TableBody, TableCell, TableHead, TableHeader, TableRow,
} from '@/components/ui/table.jsx'
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter,
} from '@/components/ui/dialog.jsx'
import {
  Select, SelectTrigger, SelectValue, SelectContent, SelectItem,
} from '@/components/ui/select.jsx'
import prescriptionsApi from '../prescriptionsApi'
import { SaleDetailsModal } from '@/features/sales'
import { formatDate } from '@/lib/utils'
import { downloadScan } from '@/lib/files'

const PAGE_SIZE = 20

const normalizeAutocomplete = (items) =>
  (items || [])
    .map((item) =>
      typeof item === 'string'
        ? { value: item, registration: null }
        : { value: String(item?.value || ''), registration: item?.registration ? String(item.registration) : null }
    )
    .filter((item) => item.value)

const EMPTY_PATIENT = {
  name: '', phone: '', address: '', birth_date: '', relation_type: '', notes: '',
}

const ORIGIN = API_BASE_URL.replace(/\/api\/v1\/?$/, '').replace(/\/$/, '')
const scanUrl = (path) => {
  if (!path) return null
  if (/^https?:\/\//i.test(path)) return path
  return `${ORIGIN}${path.startsWith('/') ? '' : '/'}${path}`
}

const downloadBlob = (blob, filename) => {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(url)
}

export default function PrescriptionsPage() {
  const { addToast } = useToast()
  const { user } = useAuth()
  const canManage = ['admin', 'manager'].includes(user?.role)

  const [tab, setTab] = useState('prescriptions')
  const [items, setItems] = useState([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [loading, setLoading] = useState(false)

  const [search, setSearch] = useState('')
  const [typeFilter, setTypeFilter] = useState('')
  const [dateFrom, setDateFrom] = useState('')
  const [dateTo, setDateTo] = useState('')

  const [detail, setDetail] = useState(null)
  const [edit, setEdit] = useState(null)
  const [reason, setReason] = useState('')
  const [saving, setSaving] = useState(false)
  const [saleDetailId, setSaleDetailId] = useState(null)

  const [patients, setPatients] = useState([])
  const [patientDialog, setPatientDialog] = useState(null)
  const [patientForm, setPatientForm] = useState({ ...EMPTY_PATIENT })

  const [prescribers, setPrescribers] = useState([])
  const [structures, setStructures] = useState([])

  const showError = (error, fallback) => {
    addToast({
      type: 'error', title: 'Erreur',
      message: error?.response?.data?.detail || error?.message || fallback,
    })
  }

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const response = await prescriptionsApi.list({
        search: search || undefined,
        prescription_type: typeFilter || undefined,
        date_from: dateFrom || undefined,
        date_to: dateTo || undefined,
        page,
        page_size: PAGE_SIZE,
      })
      const data = response.data || {}
      setItems(data.items || [])
      setTotal(Number(data.total || 0))
    } catch (error) {
      showError(error, 'Chargement des ordonnances impossible')
    } finally {
      setLoading(false)
    }
  }, [search, typeFilter, dateFrom, dateTo, page, addToast])

  useEffect(() => { load() }, [load])

  const loadPatients = useCallback(async () => {
    try {
      const response = await prescriptionsApi.listPatients({ limit: 200 })
      setPatients(response.data || [])
    } catch (error) {
      showError(error, 'Chargement des patients impossible')
    }
  }, [addToast])

  const loadReferences = useCallback(async () => {
    try {
      const [prescribersRes, structuresRes] = await Promise.all([
        prescriptionsApi.autocomplete('prescriber', '', 50),
        prescriptionsApi.autocomplete('structure', '', 50),
      ])
      setPrescribers(normalizeAutocomplete(prescribersRes.data?.items))
      setStructures(normalizeAutocomplete(structuresRes.data?.items))
    } catch (error) {
      showError(error, 'Chargement des référentiels impossible')
    }
  }, [addToast])

  useEffect(() => {
    if (tab === 'patients') loadPatients()
    if (tab === 'references') loadReferences()
  }, [tab, loadPatients, loadReferences])

  const handleExport = async () => {
    try {
      const response = await prescriptionsApi.export({
        search: search || undefined,
        prescription_type: typeFilter || undefined,
      })
      downloadBlob(response.data, 'ordonnancier.csv')
    } catch (error) {
      showError(error, 'Export impossible')
    }
  }

  const openEdit = (prescription) => {
    setDetail(null)
    setReason('')
    setEdit({
      id: prescription.id,
      prescription_number: prescription.prescription_number,
      patient_name: prescription.patient_name,
      prescriber_name: prescription.prescriber_name,
      prescriber_registration: prescription.prescriber_registration,
      health_structure: prescription.health_structure,
      notes: prescription.notes || '',
      correction_count: prescription.correction_count || 0,
    })
  }

  const saveCorrection = async (event) => {
    event.preventDefault()
    if (!reason.trim()) {
      addToast({
        type: 'warning', title: 'Motif requis',
        message: 'Indiquez le motif de la correction',
      })
      return
    }
    setSaving(true)
    try {
      await prescriptionsApi.update(edit.id, {
        patient_name: edit.patient_name,
        prescriber_name: edit.prescriber_name,
        prescriber_registration: edit.prescriber_registration,
        health_structure: edit.health_structure,
        notes: edit.notes,
        correction_reason: reason.trim(),
      })
      addToast({
        type: 'success', title: 'Ordonnance corrigée',
        message: 'La correction a été tracée dans les notes',
      })
      setEdit(null)
      setReason('')
      load()
    } catch (error) {
      showError(error, 'Correction impossible')
    } finally {
      setSaving(false)
    }
  }

  const savePatient = async (event) => {
    event.preventDefault()
    setSaving(true)
    try {
      const payload = {
        ...patientForm,
        birth_date: patientForm.birth_date || null,
      }
      delete payload.id
      delete payload.created_at
      delete payload.updated_at
      delete payload.client_name
      delete payload.insured_client_name
      if (patientDialog.id) {
        await prescriptionsApi.updatePatient(patientDialog.id, payload)
      } else {
        await prescriptionsApi.createPatient(payload)
      }
      addToast({ type: 'success', title: 'Patient enregistré' })
      setPatientDialog(null)
      loadPatients()
    } catch (error) {
      showError(error, 'Enregistrement du patient impossible')
    } finally {
      setSaving(false)
    }
  }

  const removePatient = async () => {
    setSaving(true)
    try {
      await prescriptionsApi.deletePatient(patientDialog.id)
      addToast({ type: 'success', title: 'Patient supprimé' })
      setPatientDialog(null)
      loadPatients()
    } catch (error) {
      showError(error, 'Suppression impossible')
    } finally {
      setSaving(false)
    }
  }

  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE))

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <div>
            <CardTitle className="flex items-center gap-2">
              <FileText className="h-5 w-5 text-primary-600" /> Ordonnancier
            </CardTitle>
            <CardDescription>
              Consultation et correction tracée des ordonnances créées depuis la Vente.
            </CardDescription>
          </div>
        </CardHeader>
        <CardContent>
          <div className="mb-4 flex flex-wrap gap-1 border-b pb-2">
            {[
              { id: 'prescriptions', label: 'Ordonnances', icon: FileText },
              { id: 'patients', label: 'Patients', icon: Users },
              { id: 'references', label: 'Prescripteurs & structures', icon: Stethoscope },
            ].map((item) => (
              <Button
                key={item.id}
                variant={tab === item.id ? 'default' : 'ghost'}
                size="sm"
                onClick={() => setTab(item.id)}
              >
                <item.icon className="mr-1 h-4 w-4" />{item.label}
              </Button>
            ))}
          </div>

          {tab === 'prescriptions' && (
            <>
              <div className="mb-4 flex flex-wrap items-end gap-2">
                <div className="min-w-[200px] flex-1">
                  <Label>Recherche</Label>
                  <Input
                    value={search}
                    onChange={(e) => { setSearch(e.target.value); setPage(1) }}
                    placeholder="N°, patient, prescripteur, structure…"
                  />
                </div>
                <div className="min-w-[140px]">
                  <Label>Type</Label>
                  <Select value={typeFilter} onValueChange={(v) => { setTypeFilter(v); setPage(1) }}>
                    <SelectTrigger><SelectValue placeholder="Tous" /></SelectTrigger>
                    <SelectContent>
                      <SelectItem value="">Tous</SelectItem>
                      <SelectItem value="SIMPLE">Simple</SelectItem>
                      <SelectItem value="ASSURANCE">Assurance</SelectItem>
                    </SelectContent>
                  </Select>
                </div>
                <div>
                  <Label>Du</Label>
                  <Input type="date" value={dateFrom} onChange={(e) => { setDateFrom(e.target.value); setPage(1) }} />
                </div>
                <div>
                  <Label>Au</Label>
                  <Input type="date" value={dateTo} onChange={(e) => { setDateTo(e.target.value); setPage(1) }} />
                </div>
                <Button variant="outline" onClick={handleExport}>
                  <Download className="mr-1 h-4 w-4" />Exporter
                </Button>
              </div>

              {loading && <p className="text-sm text-gray-500">Chargement…</p>}

              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>N°</TableHead>
                    <TableHead>Patient</TableHead>
                    <TableHead>Prescripteur</TableHead>
                    <TableHead>Structure</TableHead>
                    <TableHead>Type</TableHead>
                    <TableHead>Vente</TableHead>
                    <TableHead>Date</TableHead>
                    <TableHead>Corrections</TableHead>
                    <TableHead />
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {items.map((item) => (
                    <TableRow
                      key={item.id}
                      className={item.sale_id ? 'cursor-pointer' : undefined}
                      onClick={item.sale_id ? () => setSaleDetailId(item.sale_id) : undefined}
                      title={item.sale_id ? 'Cliquez pour voir la vente liée' : undefined}
                    >
                      <TableCell className="font-mono text-xs">{item.prescription_number}</TableCell>
                      <TableCell>{item.patient_name}</TableCell>
                      <TableCell>
                        {item.prescriber_name}
                        <br /><span className="text-xs text-gray-500">{item.prescriber_registration}</span>
                      </TableCell>
                      <TableCell>{item.health_structure}</TableCell>
                      <TableCell>
                        <Badge variant={item.prescription_type === 'ASSURANCE' ? 'default' : 'secondary'}>
                          {item.prescription_type === 'ASSURANCE' ? 'Assurance' : 'Simple'}
                        </Badge>
                      </TableCell>
                      <TableCell>
                        {item.sale_id ? (
                          <button
                            type="button"
                            className="font-medium text-primary-600 underline-offset-2 hover:underline dark:text-primary-300"
                            onClick={(event) => { event.stopPropagation(); setSaleDetailId(item.sale_id) }}
                          >
                            {item.sale_number || `#${item.sale_id}`}
                          </button>
                        ) : (item.sale_number || '-')}
                      </TableCell>
                      <TableCell>{item.created_at ? formatDate(item.created_at) : '-'}</TableCell>
                      <TableCell>
                        {item.correction_count > 0 ? (
                          <Badge variant="warning">{item.correction_count}</Badge>
                        ) : '-'}
                      </TableCell>
                      <TableCell className="text-right">
                        <Button
                          variant="ghost" size="sm"
                          onClick={(event) => { event.stopPropagation(); setDetail(item) }}
                        >
                          <Eye className="h-4 w-4" />
                        </Button>
                        {canManage && (
                          <Button
                            variant="ghost" size="sm"
                            onClick={(event) => { event.stopPropagation(); openEdit(item) }}
                          >
                            <Pencil className="h-4 w-4" />
                          </Button>
                        )}
                      </TableCell>
                    </TableRow>
                  ))}
                  {items.length === 0 && !loading && (
                    <TableRow><TableCell colSpan={9} className="text-center text-gray-500">
                      Aucune ordonnance pour ces filtres.
                    </TableCell></TableRow>
                  )}
                </TableBody>
              </Table>

              <div className="mt-3 flex items-center justify-between text-sm">
                <span>{total} ordonnance(s)</span>
                <div className="flex items-center gap-2">
                  <Button
                    variant="outline" size="sm" disabled={page <= 1}
                    onClick={() => setPage((p) => p - 1)}
                  ><ChevronLeft className="h-4 w-4" /></Button>
                  <span>Page {page} / {totalPages}</span>
                  <Button
                    variant="outline" size="sm" disabled={page >= totalPages}
                    onClick={() => setPage((p) => p + 1)}
                  ><ChevronRight className="h-4 w-4" /></Button>
                </div>
              </div>
            </>
          )}

          {tab === 'patients' && (
            <div>
              <div className="mb-2 flex items-center justify-between">
                <h3 className="font-semibold">Patients enregistrés</h3>
                <Button size="sm" onClick={() => {
                  setPatientForm({ ...EMPTY_PATIENT })
                  setPatientDialog({ id: null })
                }}><Plus className="mr-1 h-4 w-4" />Ajouter</Button>
              </div>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Nom</TableHead><TableHead>Téléphone</TableHead>
                    <TableHead>Client lié</TableHead><TableHead>Assuré lié</TableHead>
                    <TableHead>Relation</TableHead><TableHead />
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {patients.map((patient) => (
                    <TableRow key={patient.id}>
                      <TableCell>{patient.name}</TableCell>
                      <TableCell>{patient.phone || '-'}</TableCell>
                      <TableCell>{patient.client_name || '-'}</TableCell>
                      <TableCell>{patient.insured_client_name || '-'}</TableCell>
                      <TableCell>{patient.relation_type || '-'}</TableCell>
                      <TableCell className="text-right">
                        <Button variant="ghost" size="sm" onClick={() => {
                          setPatientForm({ ...patient })
                          setPatientDialog({ id: patient.id })
                        }}><Pencil className="h-4 w-4" /></Button>
                        <Button
                          variant="ghost" size="sm" className="text-danger-500"
                          onClick={() => setPatientDialog({ id: patient.id, delete: true })}
                        >Supprimer</Button>
                      </TableCell>
                    </TableRow>
                  ))}
                  {patients.length === 0 && (
                    <TableRow><TableCell colSpan={6} className="text-center text-gray-500">
                      Aucun patient enregistré.
                    </TableCell></TableRow>
                  )}
                </TableBody>
              </Table>
            </div>
          )}

          {tab === 'references' && (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              <Card>
                <CardHeader><CardTitle className="text-base">
                  <Stethoscope className="mr-2 inline h-4 w-4" />Prescripteurs
                </CardTitle></CardHeader>
                <CardContent>
                  <p className="mb-2 text-xs text-gray-500">
                    Saisis depuis la Vente, alimentés par l'historique des ordonnances.
                  </p>
                  <ul className="max-h-80 space-y-1 overflow-auto text-sm">
                    {prescribers.map((item, index) => (
                      <li
                        key={`${item.value}-${item.registration || index}`}
                        className="border-b py-1"
                      >
                        {item.value}
                        {item.registration && (
                          <span className="text-gray-500"> — n° {item.registration}</span>
                        )}
                      </li>
                    ))}
                    {prescribers.length === 0 && <li className="text-gray-500">Aucun prescripteur.</li>}
                  </ul>
                </CardContent>
              </Card>
              <Card>
                <CardHeader><CardTitle className="text-base">
                  <Building2 className="mr-2 inline h-4 w-4" />Structures sanitaires
                </CardTitle></CardHeader>
                <CardContent>
                  <p className="mb-2 text-xs text-gray-500">
                    Saisies depuis la Vente, alimentées par l'historique des ordonnances.
                  </p>
                  <ul className="max-h-80 space-y-1 overflow-auto text-sm">
                    {structures.map((item, index) => (
                      <li key={`${item.value}-${index}`} className="border-b py-1">{item.value}</li>
                    ))}
                    {structures.length === 0 && <li className="text-gray-500">Aucune structure.</li>}
                  </ul>
                </CardContent>
              </Card>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Détail de l'ordonnance */}
      {detail && (
        <Dialog open onOpenChange={(open) => !open && setDetail(null)}>
          <DialogContent className="max-w-2xl">
            <DialogHeader><DialogTitle>Ordonnance {detail.prescription_number}</DialogTitle></DialogHeader>
            <div className="space-y-2 text-sm">
              <p><strong>Patient :</strong> {detail.patient_name}</p>
              <p><strong>Prescripteur :</strong> {detail.prescriber_name} ({detail.prescriber_registration})</p>
              <p><strong>Structure :</strong> {detail.health_structure}</p>
              <p><strong>Type :</strong> {detail.prescription_type}</p>
              <p><strong>Vente :</strong> {detail.sale_number || '-'}</p>
              <p><strong>Assureur :</strong> {detail.insurance_structure_name || '-'}</p>
              <p><strong>Client assuré :</strong> {detail.insurance_client_name || '-'}</p>
              <p><strong>Saisie par :</strong> {detail.author_name || '-'} le {formatDate(detail.created_at)}</p>
              {detail.correction_count > 0 && (
                <p><strong>Corrections :</strong> {detail.correction_count} (par {detail.corrected_by || '-'})</p>
              )}
              {detail.notes && (
                <div className="rounded border p-2">
                  <strong>Notes / traces :</strong>
                  <pre className="whitespace-pre-wrap font-sans">{detail.notes}</pre>
                </div>
              )}
              {detail.scan_path && (
                <div>
                  <strong>Scan :</strong>{' '}
                  <a
                    href={scanUrl(detail.scan_path)}
                    target="_blank" rel="noreferrer"
                    className="text-primary-600 underline"
                  >Ouvrir le scan</a>
                  {' · '}
                  <button
                    type="button"
                    onClick={() => downloadScan(detail.scan_path, detail.prescription_number || 'ordonnance')}
                    className="inline-flex items-center gap-1 text-primary-600 underline-offset-2 hover:underline dark:text-primary-300"
                  >
                    <Download className="h-3.5 w-3.5" />
                    Télécharger
                  </button>
                  {/\.(png|jpe?g|webp|gif)(\?|$)/i.test(detail.scan_path) && (
                    <img
                      src={scanUrl(detail.scan_path)}
                      alt="Scan de l'ordonnance"
                      className="mt-2 max-h-96 w-full rounded border object-contain"
                    />
                  )}
                </div>
              )}
            </div>
            <DialogFooter>
              {canManage && (
                <Button onClick={() => openEdit(detail)}><Pencil className="mr-1 h-4 w-4" />Corriger</Button>
              )}
              <Button variant="outline" onClick={() => setDetail(null)}>Fermer</Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      )}

      {/* Correction tracée */}
      {edit && (
        <Dialog open onOpenChange={(open) => !open && setEdit(null)}>
          <DialogContent className="max-w-2xl">
            <form onSubmit={saveCorrection}>
              <DialogHeader>
                <DialogTitle>Corriger {edit.prescription_number}</DialogTitle>
              </DialogHeader>
              <div className="grid grid-cols-1 gap-3 py-4 md:grid-cols-2">
                <div className="md:col-span-2">
                  <Label>Patient</Label>
                  <Input value={edit.patient_name} onChange={(e) => setEdit({ ...edit, patient_name: e.target.value })} />
                </div>
                <div>
                  <Label>Prescripteur</Label>
                  <Input value={edit.prescriber_name} onChange={(e) => setEdit({ ...edit, prescriber_name: e.target.value })} />
                </div>
                <div>
                  <Label>N° d'inscription</Label>
                  <Input value={edit.prescriber_registration} onChange={(e) => setEdit({ ...edit, prescriber_registration: e.target.value })} />
                </div>
                <div className="md:col-span-2">
                  <Label>Structure sanitaire</Label>
                  <Input value={edit.health_structure} onChange={(e) => setEdit({ ...edit, health_structure: e.target.value })} />
                </div>
                <div className="md:col-span-2">
                  <Label>Notes</Label>
                  <Input value={edit.notes} onChange={(e) => setEdit({ ...edit, notes: e.target.value })} />
                </div>
                <div className="md:col-span-2">
                  <Label>Motif de correction *</Label>
                  <Input
                    required value={reason} onChange={(e) => setReason(e.target.value)}
                    placeholder="Ex. : orthographe du nom du patient"
                  />
                  <p className="mt-1 text-xs text-gray-500">Obligatoire. La correction sera ajoutée aux notes avec son auteur.</p>
                </div>
              </div>
              <DialogFooter>
                <Button type="button" variant="outline" onClick={() => setEdit(null)}>Annuler</Button>
                <Button type="submit" disabled={saving}>{saving ? 'Enregistrement…' : 'Enregistrer la correction'}</Button>
              </DialogFooter>
            </form>
          </DialogContent>
        </Dialog>
      )}

      {/* Patient : création / édition / suppression */}
      {patientDialog && !patientDialog.delete && (
        <Dialog open onOpenChange={(open) => !open && setPatientDialog(null)}>
          <DialogContent>
            <form onSubmit={savePatient}>
              <DialogHeader>
                <DialogTitle>{patientDialog.id ? 'Modifier' : 'Ajouter'} un patient</DialogTitle>
              </DialogHeader>
              <div className="grid grid-cols-1 gap-3 py-4 md:grid-cols-2">
                <div className="md:col-span-2">
                  <Label>Nom *</Label>
                  <Input required value={patientForm.name || ''} onChange={(e) => setPatientForm({ ...patientForm, name: e.target.value })} />
                </div>
                <div>
                  <Label>Téléphone</Label>
                  <Input value={patientForm.phone || ''} onChange={(e) => setPatientForm({ ...patientForm, phone: e.target.value })} />
                </div>
                <div>
                  <Label>Date de naissance</Label>
                  <Input type="date" value={patientForm.birth_date || ''} onChange={(e) => setPatientForm({ ...patientForm, birth_date: e.target.value })} />
                </div>
                <div>
                  <Label>Relation</Label>
                  <Input value={patientForm.relation_type || ''} onChange={(e) => setPatientForm({ ...patientForm, relation_type: e.target.value })} />
                </div>
                <div className="md:col-span-2">
                  <Label>Adresse</Label>
                  <Input value={patientForm.address || ''} onChange={(e) => setPatientForm({ ...patientForm, address: e.target.value })} />
                </div>
                <div className="md:col-span-2">
                  <Label>Notes</Label>
                  <Input value={patientForm.notes || ''} onChange={(e) => setPatientForm({ ...patientForm, notes: e.target.value })} />
                </div>
              </div>
              <DialogFooter>
                <Button type="button" variant="outline" onClick={() => setPatientDialog(null)}>Annuler</Button>
                <Button type="submit" disabled={saving}>{saving ? 'Enregistrement…' : 'Enregistrer'}</Button>
              </DialogFooter>
            </form>
          </DialogContent>
        </Dialog>
      )}

      {patientDialog?.delete && (
        <Dialog open onOpenChange={(open) => !open && setPatientDialog(null)}>
          <DialogContent>
            <DialogHeader><DialogTitle>Supprimer ce patient ?</DialogTitle></DialogHeader>
            <p className="py-4 text-sm text-gray-600">Les ordonnances historiques conservent le nom saisi.</p>
            <DialogFooter>
              <Button variant="outline" onClick={() => setPatientDialog(null)}>Annuler</Button>
              <Button variant="destructive" onClick={removePatient} disabled={saving}>Supprimer</Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      )}

      <SaleDetailsModal
        open={saleDetailId !== null}
        saleId={saleDetailId}
        onClose={() => setSaleDetailId(null)}
      />
    </div>
  )
}
