import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { Button, Card, GaugeCard, Kpi, LawTrack, PageHeader, Pill } from '../components/ui'
import Icon from '../components/Icon'
import DecisionPanel from '../components/DecisionPanel'
import { decisionLisible } from '../journal'
import type { LigneJournal } from '../api'
import { clientById, clients, euro, measureById } from '../data'
import { useSession } from '../useSession'
import ClientReel from './ClientReel'

const ACTIONS = [
  { id: 1, title: 'Engager avant le 31 décembre les dépenses prévues début 2027', detail: 'Les dépenses engagées en 2026 restent au taux de 30 %. Gain possible : jusqu’à 12 000 €.', due: 'Avant le 31 déc.' },
  { id: 2, title: 'Présenter l’impact chiffré au client', detail: 'Montrer la baisse de 40 000 € et les deux options possibles.', due: 'Cette semaine' },
  { id: 3, title: 'Revoir le plan de dépenses d’innovation 2027', detail: 'Répartir les projets entre innovation et recherche selon leur nature.', due: 'Janvier' },
]

export default function ClientDetail() {
  const { id = 'nova' } = useParams()
  const { mode } = useSession()
  return mode === 'api' ? <ClientReel id={id} /> : <ClientDemo id={id} />
}

function ClientDemo({ id }: { id: string }) {
  const c = clients.find((x) => x.id === id) ?? clientById('nova')
  const isNova = c.id === 'nova'
  const spend = isNova ? 400000 : c.atStake * 10
  const before = spend * 0.3
  const after = spend * 0.2
  // Dernière décision du consultant sur chaque action (G5), déjà inscrite au journal (G6).
  const [decisions, setDecisions] = useState<Record<number, LigneJournal>>({})

  const linked = [
    { m: measureById('cii-2027')!, amount: -c.atStake || null },
    { m: measureById('cir-sous-traitance')!, amount: null },
    { m: measureById('jeunes-docteurs')!, amount: 6000 },
  ]

  return (
    <>
      <PageHeader
        back={{ to: '/clients', label: 'Clients' }}
        title={
          <>
            {c.name} {c.tag && <Pill tone="navy">{c.tag}</Pill>}
          </>
        }
        intro={`${c.sector}, ${c.city}. Dispositifs : ${c.dispositifs.join(', ')}.`}
      >
        <Button kind="ghost" icon="download">
          Exporter la fiche
        </Button>
        <Button icon="calendar">Planifier un rendez-vous</Button>
      </PageHeader>

      <div className="row-4">
        <Kpi title="Montant en jeu" value={c.atStake ? `−${Math.round(c.atStake / 1000)} k€` : '—'} tone="loss" trend="down" caption={`Crédit innovation : ${euro(before)} → ${euro(after)}`} />
        <Kpi title="Délai pour agir" value={c.weeks ? `${c.weeks} sem.` : '—'} caption="Avant l’entrée en vigueur du 1er janvier 2027" />
        <Kpi title="Dépenses d’innovation" value={`${Math.round(spend / 1000)} k€`} caption="Déclarées sur l’exercice 2026" />
        <GaugeCard title="Score de priorité" value={isNova ? 86 : 64} caption={isNova ? 'Au-dessus de vos deux seuils' : 'Au-dessus d’un seuil'} />
      </div>

      <div className="row-main-side">
        <Card
          title="Impact chiffré"
          action={
            <Pill tone="ok" icon="checkCircle">
              Chiffrage validé
            </Pill>
          }
        >
          <div className="compare">
            <div className="cmp-row">
              <span className="cmp-label">Avant, taux de 30 %</span>
              <span className="cmp-bar">
                <span style={{ width: '100%' }} />
              </span>
              <strong>{euro(before)}</strong>
            </div>
            <div className="cmp-row">
              <span className="cmp-label">Après, taux de 20 %</span>
              <span className="cmp-bar">
                <span style={{ width: `${(after / before) * 100}%` }} />
                <span className="cmp-gap" style={{ width: `${((before - after) / before) * 100}%` }} />
              </span>
              <strong>{euro(after)}</strong>
            </div>
          </div>
          <p className="delta">
            <span className="loss">{euro(after - before, true)}</span> par an
          </p>
          <p className="muted small">
            Calcul : {euro(spend)} de dépenses × taux. Règle « taux CII 2027 » validée le 29 nov. par Sarah Benali.
          </p>
          <dl className="impact-stats">
            <div>
              <dt>Déjà engagé en 2026</dt>
              <dd>{euro(spend * 0.65)}</dd>
            </div>
            <div>
              <dt>Encore modulable</dt>
              <dd>{euro(spend * 0.35)}</dd>
            </div>
            <div>
              <dt>Récupérable avant le 31 déc.</dt>
              <dd className="gain">{euro(spend * 0.03, true)}</dd>
            </div>
          </dl>
        </Card>

        <Card title="Mesures qui touchent ce client">
          <ul className="linked">
            {linked.map(({ m, amount }) => (
              <li key={m.id}>
                <Link to={`/mesures/${m.id}`}>
                  <span className="lk-top">
                    <strong>{m.short}</strong>
                    <span className={amount === null ? 'muted' : amount < 0 ? 'loss' : 'gain'}>{amount === null ? 'À chiffrer' : euro(amount, true)}</span>
                  </span>
                  <span className="lk-title">{m.title}</span>
                  <LawTrack stage={m.stage} compact />
                </Link>
              </li>
            ))}
          </ul>
        </Card>
      </div>

      <div className="row-main-side">
        <Card title="Actions proposées" action={<span className="count-note">Triées par montant et délai</span>}>
          <ol className="actions">
            {ACTIONS.map((a) => {
              const d = decisions[a.id]
              const s = !d ? 'todo' : d.decision === 'accepter' ? 'accepted' : 'dismissed'
              return (
                <li key={a.id} className={`action is-${s}`}>
                  <span className="action-rank" aria-hidden="true">
                    {s === 'accepted' ? <Icon name="check" size={16} stroke={2.4} /> : a.id}
                  </span>
                  <div className="action-body">
                    <strong>{a.title}</strong>
                    <span className="muted">{a.detail}</span>
                    <Pill tone={a.id === 1 ? 'urgent' : 'quiet'} icon="clock">
                      {a.due}
                    </Pill>
                  </div>
                  {d ? (
                    <div className="decided">
                      <Pill tone={d.decision === 'accepter' ? 'ok' : 'quiet'} icon={d.decision === 'accepter' ? 'checkCircle' : 'clock'}>
                        {decisionLisible(d)}
                      </Pill>
                      {d.motif && <span className="muted small">{d.motif}</span>}
                    </div>
                  ) : (
                    <DecisionPanel
                      action={{
                        action_id: null, // identifiant de la table action du lot 4, quand elle sera branchée
                        action_libelle: a.title,
                        contexte: { client: c.name, mesure: 'PLF 2027, article 12', montant: c.atStake ? -c.atStake : null },
                      }}
                      onDecide={(ligne) => setDecisions((p) => ({ ...p, [a.id]: ligne }))}
                    />
                  )}
                </li>
              )
            })}
          </ol>
        </Card>

        <Card title="Autre option" action={<Pill tone="amber">À étudier</Pill>} className="option-card">
          <p className="option-title">
            <Icon name="route" size={20} />
            Basculer une partie des projets vers le crédit d’impôt recherche
          </p>
          <dl className="option-facts">
            <div>
              <dt>Gain net estimé</dt>
              <dd className="gain">+22 000 €</dd>
            </div>
            <div>
              <dt>Délai</dt>
              <dd>8 semaines</dd>
            </div>
            <div>
              <dt>Conditions</dt>
              <dd>Travaux de R&amp;D éligibles, dossier technique</dd>
            </div>
            <div>
              <dt>Risque</dt>
              <dd>Moyen</dd>
            </div>
          </dl>
          <p className="quote">L’outil propose, le consultant décide. Leypilot ne contacte jamais le client.</p>
          <Button kind="soft" icon="arrow">
            Étudier cette option
          </Button>
        </Card>
      </div>
    </>
  )
}
