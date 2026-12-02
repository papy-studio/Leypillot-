import { useState } from 'react'
import { Card, PageHeader } from '../components/ui'
import Icon from '../components/Icon'
import { history } from '../data'

const KIND: Record<string, { label: string; icon: string }> = {
  alerte: { label: 'Alerte', icon: 'bell' },
  validation: { label: 'Validation', icon: 'checkCircle' },
  retour: { label: 'Retour', icon: 'thumbUp' },
  etape: { label: 'Étape du texte', icon: 'route' },
  detection: { label: 'Détection', icon: 'activity' },
  action: { label: 'Action', icon: 'calendar' },
}

export default function Historique() {
  const [who, setWho] = useState<'tout' | 'moi' | 'leypilot'>('tout')
  const rows = history.filter((h) => who === 'tout' || (who === 'moi' ? h.who !== 'Leypilot' : h.who === 'Leypilot'))
  const days = [...new Set(rows.map((r) => r.date))]
  return (
    <>
      <PageHeader title="Historique" intro="Tout ce que Leypilot a détecté et tout ce que vous avez décidé, dans l’ordre.">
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
        {days.map((d) => (
          <section key={d} className="day">
            <h2 className="day-title">{d}</h2>
            <ul className="log">
              {rows
                .filter((r) => r.date === d)
                .map((r) => (
                  <li key={r.time + r.text}>
                    <span className={`log-icon k-${r.kind}`}>
                      <Icon name={KIND[r.kind].icon} size={16} />
                    </span>
                    <span className="log-text">
                      <strong>{r.text}</strong>
                      <span className="muted">
                        {KIND[r.kind].label}, {r.who}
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
