import type { LigneJournal } from './api'

const LIBELLE = { accepter: 'Acceptée', reporter: 'Reportée', rejeter: 'Rejetée' } as const

/** « Acceptée », « Rejetée » ou « Reportée au 12/01/2027 ». */
export function decisionLisible(l: Pick<LigneJournal, 'decision' | 'reporter_au'>) {
  if (l.decision === 'reporter' && l.reporter_au) return `Reportée au ${new Date(l.reporter_au).toLocaleDateString('fr-FR')}`
  return LIBELLE[l.decision]
}
