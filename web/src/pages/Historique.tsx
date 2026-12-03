import { useEffect, useState } from 'react'
import { Card, PageHeader } from '../components/ui'
import Icon from '../components/Icon'
import { decisionLisible } from '../journal'
import type { LigneJournal } from '../api'
import { history } from '../data'
import { useSession } from '../useSession'

const KIND: Record<string, { label: string; icon: string }> = {
  alerte: { label: 'Alerte', icon: 'bell' },
  validation: { label: 'Validation', icon: 'checkCircle' },
  retour: { label: 'Retour', icon: 'thumbUp' },
  etape: { label: 'Étape du texte', icon: 'route' },
  detection: { label: 'Détection', icon: 'activity' },
  action: { label: 'Action', icon: 'calendar' },
  decision: { label: 'Décision', icon: 'check' },
}

interface Ligne {
  cle: string
  date: string
  time: string
  kind: string
  text: string
  detail?: string
  who: string
}

// Une décision du journal G6, mise au format de l'historique.
function depuisJournal(l: LigneJournal, nom: string): Ligne {
  const quand = new Date(l.decide_le)
  const client = l.contexte.client ? `${l.contexte.client} : ` : ''
  return {
    cle: `j${l.id}`,
    date: quand.toLocaleDateString('fr-FR', { day: 'numeric', month: 'short' }),
    time: quand.toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' }),
    kind: 'decision',
    text: `${decisionLisible(l)} : ${client}${l.action_libelle}`,
    detail: l.motif ?? undefined,
    who: nom,
  }
}

export default function Historique() {
  const { mode, consultant, journal } = useSession()
  const [who, setWho] = useState<'tout' | 'moi' | 'leypilot'>('tout')
  const [decisions, setDecisions] = useState<LigneJournal[]>([])
  const [erreur, setErreur] = useState(false)

  useEffect(() => {
    journal()
      .then(setDecisions)
      .catch(() => setErreur(true))
  }, [journal])

  const nom = consultant?.nom ?? 'Vous'
  // En démo, l'historique fictif complète vos décisions ; connecté, seul le vrai journal s'affiche.
  const fictif: Ligne[] = mode === 'demo' ? history.map((h) => ({ ...h, cle: h.time + h.text })) : []
  const rows = [...decisions.map((d) => depuisJournal(d, nom)), ...fictif].filter((h) => who === 'tout' || (who === 'moi' ? h.who !== 'Leypilot' : h.who === 'Leypilot'))
  const days = [...new Set(rows.map((r) => r.date))]

  return (
    <>
      <PageHeader title="Historique" intro="Tout ce que Leypilot a détecté et tout ce que vous avez décidé, dans l’ordre. Vos décisions sont inscrites dans un journal qui ne peut être ni modifié ni effacé.">
        <div className="segmented" role="group" aria-label="Filtrer l’historique">
          {(
            [
              ['tout', 'Tout'],
              ['leypilot', 'Leypilot'],
              ['moi', 'Mes décisions'],
            ] as const
          ).map(([k, l]) => (
            <button key={k} type="button" aria-pressed={who === k} onClick={() => setWho(k)}>
              {l}
            </button>
          ))}
        </div>
      </PageHeader>
      <Card>
        {erreur && <p className="form-error">Le journal n’a pas pu être chargé.</p>}
        {days.length === 0 && !erreur && <p className="empty">Rien pour l’instant. Vos décisions sur les actions proposées s’inscriront ici.</p>}
        {days.map((d) => (
          <section key={d} className="day">
            <h2 className="day-title">{d}</h2>
            <ul className="log">
              {rows
                .filter((r) => r.date === d)
                .map((r) => (
                  <li key={r.cle}>
                    <span className={`log-icon k-${r.kind}`}>
                      <Icon name={KIND[r.kind].icon} size={16} />
                    </span>
                    <span className="log-text">
                      <strong>{r.text}</strong>
                      <span className="muted">
                        {KIND[r.kind].label}, {r.who}
                        {r.detail ? ` — ${r.detail}` : ''}
                      </span>
                    </span>
                    <time className="muted">{r.time}</time>
                  </li>
                ))}
            </ul>
          </section>
        ))}
      </Card>
    </>
  )
}
