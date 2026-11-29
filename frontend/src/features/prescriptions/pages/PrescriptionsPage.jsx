import React, { useCallback, useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import api from '@/lib/api'
import { useToast } from '@/components/common/Toast'
import { Button } from '@/components/ui/button.jsx'
import { Input } from '@/components/ui/input.jsx'
import { Card, CardHeader, CardTitle, CardContent } from '@/components/ui/card.jsx'
import { Badge } from '@/components/ui/badge.jsx'
import { Tabs, TabsList, TabsTrigger, TabsContent } from '@/components/ui/Tabs/Tabs.jsx'
import { FileText, Users, Stethoscope, Building2, Download } from 'lucide-react'

const BASE = '/prescriptions'

export default function PrescriptionsPage({ section = 'ordonnancier' }) {
  const { addToast } = useToast()
  const [searchParams, setSearchParams] = useSearchParams()
  const initialTab = searchParams.get('tab') || section
  const [tab, setTab] = useState(initialTab)
  const [items, setItems] = useState([])
  const [patients, setPatients] = useState([])
  const [loading, setLoading] = useState(false)
  const [search, setSearch] = useState('')
  const [patientForm, setPatientForm] = useState({
    name: '',
    phone: '',
    address: '',
    birth_date: '',
    client_id: '',
    insured_client_id: '',
  })

  const setTabAndUrl = (value) => {
    setTab(value)
    const next = new URLSearchParams(searchParams)
    next.set('tab', value)
    setSearchParams(next, { replace: true })
  }

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const [prescriptionsRes, patientsRes] = await Promise.all([
        api.get(`${BASE}/`, { params: { search, page_size: 200 } }),
        api.get(`${BASE}/patients`, { params: { limit: 200 } }),
      ])
      setItems(prescriptionsRes.data?.items || [])
      setPatients(patientsRes.data || [])
    } catch (e) {
      addToast({ type: 'error', title: 'Erreur', message: 'Chargement impossible' })
    } finally {
      setLoading(false)
    }
  }, [search, addToast])

  useEffect(() => { load() }, [load])

  const prescribers = useMemo(() => {
    const map = new Map()
    items.forEach((item) => {
      const key = `${item.prescriber_name}::${item.prescriber_registration}`
      if (!map.has(key)) {
        map.set(key, {
          name: item.prescriber_name,
          registration: item.prescriber_registration,
          structure: item.health_structure,
          count: 0,
        })
      }
      map.get(key).count += 1
    })
    return [...map.values()].sort((a, b) => b.count - a.count)
  }, [items])

  const structures = useMemo(() => {
    const map = new Map()
    items.forEach((item) => {
      const key = item.health_structure
      if (!map.has(key)) map.set(key, { name: key, count: 0 })
      map.get(key).count += 1
    })
    return [...map.values()].sort((a, b) => b.count - a.count)
  }, [items])

  const createPatient = async (e) => {
    e.preventDefault()
    try {
      await api.post(`${BASE}/patients`, {
        name: patientForm.name,
        phone: patientForm.phone || null,
        address: patientForm.address || null,
        birth_date: patientForm.birth_date || null,
        client_id: patientForm.client_id ? Number(patientForm.client_id) : null,
        insured_client_id: patientForm.insured_client_id ? Number(patientForm.insured_client_id) : null,
      })
      addToast({ type: 'success', title: 'OK', message: 'Patient créé' })
      setPatientForm({ name: '', phone: '', address: '', birth_date: '', client_id: '', insured_client_id: '' })
      load()
    } catch (e) {
      addToast({ type: 'error', title: 'Erreur', message: e.response?.data?.detail || 'Échec' })
    }
  }

  const deletePatient = async (id) => {
    try {
      await api.delete(`${BASE}/patients/${id}`)
      addToast({ type: 'success', title: 'OK', message: 'Patient supprimé' })
      load()
    } catch (e) {
      addToast({ type: 'error', title: 'Erreur', message: e.response?.data?.detail || 'Échec' })
    }
  }

  const exportCsv = () => {
    window.open(`/api/v1${BASE}/export`, '_blank')
  }

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <FileText className="h-5 w-5 text-primary-600" /> Ordonnances
          </CardTitle>
          <p className="text-sm text-secondary-500 dark:text-secondary-400">
            Ordonnancier, prescripteurs, structures sanitaires et patients.
          </p>
        </CardHeader>
        <CardContent>
          <Tabs value={tab} onValueChange={setTabAndUrl}>
            <TabsList>
              <TabsTrigger value="ordonnancier">Ordonnancier</TabsTrigger>
              <TabsTrigger value="prescribers">Prescripteurs</TabsTrigger>
              <TabsTrigger value="structures">Structures</TabsTrigger>
              <TabsTrigger value="patients">Patients</TabsTrigger>
            </TabsList>

            <TabsContent value="ordonnancier">
              <div className="space-y-3">
                <div className="flex gap-2">
                  <Input
                    placeholder="Rechercher (patient, prescripteur, n°)"
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                  />
                  <Button onClick={exportCsv} variant="outline">
                    <Download className="h-4 w-4" /> Exporter
                  </Button>
                </div>
                {loading ? (
                  <p>Chargement…</p>
                ) : (
                  <div className="max-h-[60vh] space-y-2 overflow-auto">
                    {items.map((prescription) => (
                      <div key={prescription.id} className="rounded-xl border p-3 text-sm">
                        <div className="flex items-center justify-between">
                          <span className="font-mono text-xs">{prescription.prescription_number}</span>
                          <Badge variant="secondary">{prescription.prescription_type}</Badge>
                        </div>
                        <div className="mt-1 font-medium">{prescription.patient_name}</div>
                        <div className="text-xs text-gray-500">
                          Prescripteur : {prescription.prescriber_name} ({prescription.prescriber_registration}) · {prescription.health_structure}
                        </div>
                        {prescription.sale_number && (
                          <div className="text-xs text-gray-400">Vente : {prescription.sale_number}</div>
                        )}
                      </div>
                    ))}
                    {items.length === 0 && <p className="text-gray-500">Aucune ordonnance.</p>}
                  </div>
                )}
              </div>
            </TabsContent>

            <TabsContent value="prescribers">
              <div className="max-h-[60vh] overflow-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="text-left text-xs text-secondary-500">
                      <th className="pb-2">Prescripteur</th>
                      <th className="pb-2">N° enregistrement</th>
                      <th className="pb-2">Structure</th>
                      <th className="pb-2 text-right">Ordonnances</th>
                    </tr>
                  </thead>
                  <tbody>
                    {prescribers.map((prescriber) => (
                      <tr key={`${prescriber.name}-${prescriber.registration}`} className="border-t">
                        <td className="py-2 font-medium">{prescriber.name}</td>
                        <td className="py-2">{prescriber.registration}</td>
                        <td className="py-2">{prescriber.structure}</td>
                        <td className="py-2 text-right">{prescriber.count}</td>
                      </tr>
                    ))}
                    {prescribers.length === 0 && (
                      <tr>
                        <td colSpan={4} className="py-4 text-center text-gray-500">
                          Aucun prescripteur.
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </TabsContent>

            <TabsContent value="structures">
              <div className="max-h-[60vh] overflow-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="text-left text-xs text-secondary-500">
                      <th className="pb-2">Structure sanitaire</th>
                      <th className="pb-2 text-right">Ordonnances</th>
                    </tr>
                  </thead>
                  <tbody>
                    {structures.map((structure) => (
                      <tr key={structure.name} className="border-t">
                        <td className="py-2 font-medium">{structure.name}</td>
                        <td className="py-2 text-right">{structure.count}</td>
                      </tr>
                    ))}
                    {structures.length === 0 && (
                      <tr>
                        <td colSpan={2} className="py-4 text-center text-gray-500">
                          Aucune structure.
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </TabsContent>

            <TabsContent value="patients">
              <div className="space-y-4">
                <form onSubmit={createPatient} className="grid grid-cols-1 gap-2 md:grid-cols-3">
                  <Input
                    placeholder="Nom"
                    value={patientForm.name}
                    onChange={(e) => setPatientForm({ ...patientForm, name: e.target.value })}
                    required
                  />
                  <Input
                    placeholder="Téléphone"
                    value={patientForm.phone}
                    onChange={(e) => setPatientForm({ ...patientForm, phone: e.target.value })}
                  />
                  <Input
                    placeholder="Adresse"
                    value={patientForm.address}
                    onChange={(e) => setPatientForm({ ...patientForm, address: e.target.value })}
                  />
                  <Input
                    type="date"
                    value={patientForm.birth_date}
                    onChange={(e) => setPatientForm({ ...patientForm, birth_date: e.target.value })}
                  />
                  <Input
                    placeholder="ID client (optionnel)"
                    value={patientForm.client_id}
                    onChange={(e) => setPatientForm({ ...patientForm, client_id: e.target.value })}
                  />
                  <Input
                    placeholder="ID client assuré (optionnel)"
                    value={patientForm.insured_client_id}
                    onChange={(e) => setPatientForm({ ...patientForm, insured_client_id: e.target.value })}
                  />
                  <Button type="submit" className="md:col-span-3">Créer un patient</Button>
                </form>

                <div className="max-h-[45vh] space-y-2 overflow-auto">
                  {patients.map((patient) => (
                    <div key={patient.id} className="flex items-center justify-between rounded-xl border p-3 text-sm">
                      <div>
                        <div className="font-medium">{patient.name}</div>
                        <div className="text-xs text-gray-500">
                          {patient.phone || '-'} · {patient.address || '-'}{' '}
                          {patient.client_name ? `· client : ${patient.client_name}` : ''}
                          {patient.insured_client_name ? `· assuré : ${patient.insured_client_name}` : ''}
                        </div>
                      </div>
                      <Button size="sm" variant="ghost" onClick={() => deletePatient(patient.id)}>
                        Supprimer
                      </Button>
                    </div>
                  ))}
                  {patients.length === 0 && <p className="text-gray-500">Aucun patient.</p>}
                </div>
              </div>
            </TabsContent>
          </Tabs>
        </CardContent>
      </Card>
    </div>
  )
}
