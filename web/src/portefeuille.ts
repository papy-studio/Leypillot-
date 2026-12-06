// Données des écrans : celles de la démo (data.ts) ou celles de l'API, au même format.
import { useCallback, useEffect, useState } from 'react'
import { api, ErreurApi, type PortefeuilleApi } from './api'
import { alerts as alertesDemo, clients as clientsDemo, measures as mesuresDemo, thresholds as seuilsDemo, type Alert, type Client, type Dispositif, type Measure } from './data'
import { useSession } from './useSession'

export interface Portefeuille {
  reel: boolean // true : données de la base ; false : démonstration
  chargement: boolean
  erreur: string | null
  clients: Client[]
  measures: Measure[]
  alerts: Alert[]
  thresholds: { amount: number; weeks: number }
  clientById: (id: string) => Client | undefined
  measureById: (id: string) => Measure | undefined
  recharger: () => void
}

function depuisApi(p: PortefeuilleApi) {
  const clients: Client[] = p.clients.map((c) => ({
    ...c,
    dispositifs: c.dispositifs as Dispositif[],
    tag: c.tag ?? undefined,
  }))
  const measures: Measure[] = p.measures.map((m) => ({
    ...m,
    dispositif: m.dispositif as Dispositif,
    effective: m.effective ?? undefined,
  }))
  const alerts: Alert[] = p.alerts.map((a) => ({
    id: a.id,
    clientId: a.clientId ?? '',
    measureId: a.measureId,
    priority: a.priority,
    title: a.title,
    detail: a.detail,
    amount: a.amount,
    weeks: a.weeks,
    status: a.status,
  }))
  return { clients, measures, alerts, thresholds: p.thresholds }
}

const DEMO = { clients: clientsDemo, measures: mesuresDemo, alerts: alertesDemo, thresholds: seuilsDemo }
const VIDE = { clients: [] as Client[], measures: [] as Measure[], alerts: [] as Alert[], thresholds: seuilsDemo }

export function usePortefeuille(): Portefeuille {
  const { mode, seDeconnecter } = useSession()
  const reel = mode === 'api'
  // Données de la base ; en démo, on lit directement data.ts (rien à charger).
  const [donneesApi, setDonneesApi] = useState<ReturnType<typeof depuisApi> | null>(null)
  const [erreur, setErreur] = useState<string | null>(null)
  const [version, setVersion] = useState(0)

  useEffect(() => {
    if (!reel) return
    let actif = true
    api
      .portefeuille()
      .then((p) => {
        if (!actif) return
        setDonneesApi(depuisApi(p))
        setErreur(null)
      })
      .catch((e: unknown) => {
        if (!actif) return
        if (e instanceof ErreurApi && e.statut === 401) seDeconnecter()
        setErreur(e instanceof Error ? e.message : 'Erreur inconnue')
      })
    return () => {
      actif = false
    }
  }, [reel, version, seDeconnecter])

  const recharger = useCallback(() => setVersion((v) => v + 1), [])
  const donnees = reel ? (donneesApi ?? VIDE) : DEMO
  return {
    reel,
    chargement: reel && donneesApi === null && erreur === null,
    erreur: reel ? erreur : null,
    ...donnees,
    clientById: (id) => donnees.clients.find((c) => c.id === id),
    measureById: (id) => donnees.measures.find((m) => m.id === id),
    recharger,
  }
}
