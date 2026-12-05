// Décision G5 : Accepter, Reporter (avec une date de rappel) ou Rejeter, avec un motif.
import { useEffect, useState } from 'react'
import { api, ErreurApi, type Decision, type LigneJournal, type NouvelleDecision } from '../api'
import { useSession } from '../useSession'

// Mêmes motifs que l'API (leypilot/api/routes_decisions.py), utilisés en démo.
const MOTIFS_DEMO: Record<'reporter' | 'rejeter', string[]> = {
  reporter: ['J’attends le vote définitif du texte', 'J’attends des informations du client', 'Rendez-vous déjà prévu avec le client'],
  rejeter: ['Le client n’est pas concerné', 'Déjà traité avec le client', 'Montant trop faible pour agir', 'Le chiffrage me paraît faux'],
}
const AUTRE = 'Autre motif…'

type AvecMotif = 'reporter' | 'rejeter'

function dansNJours(n: number) {
  const d = new Date()
  d.setDate(d.getDate() + n)
  return d.toISOString().slice(0, 10)
}

export default function DecisionPanel({ action, onDecide }: { action: Omit<NouvelleDecision, 'decision' | 'motif' | 'reporter_au'>; onDecide: (ligne: LigneJournal) => void }) {
  const { mode, decider } = useSession()
  const [choix, setChoix] = useState<AvecMotif | null>(null)
  const [motifs, setMotifs] = useState(MOTIFS_DEMO)
  const [motif, setMotif] = useState('')
  const [libre, setLibre] = useState('')
  const [date, setDate] = useState(() => dansNJours(30))
  const [demain] = useState(() => dansNJours(1))
  const [erreur, setErreur] = useState<string | null>(null)
  const [envoi, setEnvoi] = useState(false)

  useEffect(() => {
    if (mode === 'api') api.motifs().then(setMotifs).catch(() => {})
  }, [mode])

  async function valider(decision: Decision) {
    setErreur(null)
    setEnvoi(true)
    try {
      const texte = motif === AUTRE ? libre : motif
      const ligne = await decider({
        ...action,
        decision,
        motif: decision === 'accepter' ? null : texte,
        reporter_au: decision === 'reporter' ? date : null,
      })
      setChoix(null)
      setMotif('')
      setLibre('')
      onDecide(ligne)
    } catch (err) {
      setErreur(err instanceof ErreurApi ? err.message : 'Décision non enregistrée.')
    } finally {
      setEnvoi(false)
    }
  }

  return (
    <div className="decision">
      <div className="action-btns">
        <button type="button" className="btn btn-soft btn-sm" disabled={envoi} onClick={() => valider('accepter')}>
          Accepter
        </button>
        <button type="button" className="btn btn-ghost btn-sm" aria-expanded={choix === 'reporter'} onClick={() => setChoix(choix === 'reporter' ? null : 'reporter')}>
          Reporter
        </button>
        <button type="button" className="btn btn-ghost btn-sm" aria-expanded={choix === 'rejeter'} onClick={() => setChoix(choix === 'rejeter' ? null : 'rejeter')}>
          Rejeter
        </button>
      </div>
      {choix && (
        <form
          className="decision-form"
          onSubmit={(e) => {
            e.preventDefault()
            valider(choix)
          }}
        >
          <label className="field">
            <span>Motif</span>
            <select required value={motif} onChange={(e) => setMotif(e.target.value)}>
              <option value="" disabled>
                Choisir un motif
              </option>
              {[...motifs[choix], AUTRE].map((m) => (
                <option key={m}>{m}</option>
              ))}
            </select>
          </label>
          {motif === AUTRE && (
            <label className="field">
              <span>Votre motif</span>
              <textarea required rows={2} maxLength={2000} value={libre} onChange={(e) => setLibre(e.target.value)} />
            </label>
          )}
          {choix === 'reporter' && (
            <label className="field">
              <span>Me la reproposer le</span>
              <input type="date" required min={demain} value={date} onChange={(e) => setDate(e.target.value)} />
            </label>
          )}
          {erreur && (
            <p className="form-error" role="alert">
              {erreur}
            </p>
          )}
          <div className="btn-row">
            <button type="submit" className="btn btn-primary btn-sm" disabled={envoi}>
              {choix === 'reporter' ? 'Reporter l’action' : 'Rejeter l’action'}
            </button>
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => setChoix(null)}>
              Annuler
            </button>
          </div>
        </form>
      )}
      {!choix && erreur && (
        <p className="form-error" role="alert">
          {erreur}
        </p>
      )}
    </div>
  )
}
