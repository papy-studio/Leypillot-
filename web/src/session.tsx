// Session du consultant : connecté à l'API, ou en démo (données fictives, rien n'est envoyé).
import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import { api, ErreurApi, garderJeton, lireJeton, type LigneJournal, type NouvelleDecision, type Profil } from './api'
import { consultant as consultantDemo } from './data'
import { Contexte, type Mode, type Session } from './useSession'
const CLE_DEMO = 'leypilot.demo'
const CLE_JOURNAL_DEMO = 'leypilot.demo.journal'

function initiales(nom: string) {
  return nom
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((m) => m[0]!.toUpperCase())
    .join('')
}

function lire(cle: string): string | null {
  try {
    return sessionStorage.getItem(cle)
  } catch {
    return null
  }
}

function ecrire(cle: string, valeur: string | null) {
  try {
    if (valeur === null) sessionStorage.removeItem(cle)
    else sessionStorage.setItem(cle, valeur)
  } catch {
    // stockage indisponible : la démo garde ses décisions en mémoire seulement
  }
}

let journalDemoEnMemoire: LigneJournal[] = []

function journalDemo(): LigneJournal[] {
  const brut = lire(CLE_JOURNAL_DEMO)
  if (!brut) return journalDemoEnMemoire
  try {
    return JSON.parse(brut) as LigneJournal[]
  } catch {
    return journalDemoEnMemoire
  }
}

export function SessionProvider({ children }: { children: ReactNode }) {
  const [mode, setMode] = useState<Mode>(() => (lire(CLE_DEMO) ? 'demo' : lireJeton() ? 'chargement' : 'deconnecte'))
  const [profil, setProfil] = useState<Profil | null>(null)

  // Un jeton gardé d'une visite précédente : on vérifie qu'il est encore valable.
  useEffect(() => {
    if (mode !== 'chargement') return
    api
      .moi()
      .then((p) => {
        setProfil(p)
        setMode('api')
      })
      .catch(() => {
        garderJeton(null)
        setMode('deconnecte')
      })
  }, [mode])

  const seConnecter = useCallback(async (email: string, motDePasse: string) => {
    const reponse = await api.connexion(email, motDePasse)
    garderJeton(reponse.jeton)
    ecrire(CLE_DEMO, null)
    setProfil(reponse.consultant)
    setMode('api')
  }, [])

  const voirLaDemo = useCallback(() => {
    ecrire(CLE_DEMO, '1')
    setMode('demo')
  }, [])

  const seDeconnecter = useCallback(() => {
    garderJeton(null)
    ecrire(CLE_DEMO, null)
    setProfil(null)
    setMode('deconnecte')
  }, [])

  const decider = useCallback(
    async (decision: NouvelleDecision): Promise<LigneJournal> => {
      if (mode === 'api') {
        try {
          return await api.decider(decision)
        } catch (erreur) {
          if (erreur instanceof ErreurApi && erreur.statut === 401) seDeconnecter()
          throw erreur
        }
      }
      // Démo : mêmes règles que l'API, décision gardée dans l'onglet.
      if (decision.decision !== 'accepter' && !decision.motif?.trim()) throw new ErreurApi(422, 'Un motif est obligatoire pour reporter ou rejeter une action.')
      if (decision.decision === 'reporter' && !decision.reporter_au) throw new ErreurApi(422, 'Reporter demande une date de rappel.')
      const ligne: LigneJournal = {
        id: Date.now(),
        action_id: decision.action_id ?? null,
        action_libelle: decision.action_libelle,
        contexte: decision.contexte ?? {},
        decision: decision.decision,
        motif: decision.motif?.trim() || null,
        reporter_au: decision.reporter_au ?? null,
        decide_le: new Date().toISOString(),
      }
      journalDemoEnMemoire = [ligne, ...journalDemo()]
      ecrire(CLE_JOURNAL_DEMO, JSON.stringify(journalDemoEnMemoire))
      return ligne
    },
    [mode, seDeconnecter],
  )

  const journal = useCallback(async () => (mode === 'api' ? api.journal() : journalDemo()), [mode])

  const valeur = useMemo<Session>(() => {
    const nom = mode === 'api' && profil ? profil.nom : mode === 'demo' ? consultantDemo.name : null
    return {
      mode,
      consultant: nom ? { nom, initiales: initiales(nom) } : null,
      seConnecter,
      voirLaDemo,
      seDeconnecter,
      decider,
      journal,
    }
  }, [mode, profil, seConnecter, voirLaDemo, seDeconnecter, decider, journal])

  return <Contexte.Provider value={valeur}>{children}</Contexte.Provider>
}
