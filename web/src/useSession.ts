import { createContext, useContext } from 'react'
import type { LigneJournal, NouvelleDecision } from './api'

export type Mode = 'chargement' | 'deconnecte' | 'api' | 'demo'

export interface Session {
  mode: Mode
  consultant: { nom: string; initiales: string } | null
  seConnecter: (email: string, motDePasse: string) => Promise<void>
  voirLaDemo: () => void
  seDeconnecter: () => void
  decider: (decision: NouvelleDecision) => Promise<LigneJournal>
  journal: () => Promise<LigneJournal[]>
}

export const Contexte = createContext<Session | null>(null)

export function useSession(): Session {
  const session = useContext(Contexte)
  if (!session) throw new Error('useSession hors de SessionProvider')
  return session
}
