import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Avatar, Button, Card, GaugeCard, LawTrack, MoreLink, PageHeader, PriorityPill } from '../components/ui'
import Icon from '../components/Icon'
import { api } from '../api'
import { euro } from '../data'
import { usePortefeuille } from '../portefeuille'

interface ActionAFaire {
  id: number
  client_id: number
  texte: string
  echeance: string | null
}

const TABS = [
  { id: 'urgentes', label: 'Urgentes' },
  { id: 'a-traiter', label: 'À traiter' },
  { id: 'traitees', label: 'Traitées' },
] as const

const TODO = [
  'Appeler Nova Composites pour présenter l’impact',
  'Envoyer le chiffrage à BioSynth Lab',
  'Relire la règle « sous-traitance CIR »',
  'Préparer le point mensuel avec Celtix Énergie',
]

export default function Alertes() {
  const { reel, alerts, clientById, measureById, thresholds, erreur } = usePortefeuille()
  const [tab, setTab] = useState<(typeof TABS)[number]['id']>('urgentes')
  const [feedback, setFeedback] = useState<Record<string, 'up' | 'down'>>({})
  const [done, setDone] = useState<Record<number, boolean>>({ 3: true })
  const [handled, setHandled] = useState<Record<string, boolean>>({})
  const [actions, setActions] = useState<ActionAFaire[]>([])
  const [utiles, setUtiles] = useState<number | null>(null)

  useEffect(() => {
    if (!reel) return
    api.indicateurs().then((i) => setUtiles(i.part_alertes_utiles)).catch(() => {})
    api.actionsAFaire().then(setActions).catch(() => {})
  }, [reel])

  // Côté serveur, « traitée » = lue (G2) ; en démo, l'état reste dans la page.
  const traitee = (a: (typeof alerts)[number]) => a.status === 'traitees' || !!handled[a.id]
  const list = alerts.filter((a) => (tab === 'traitees' ? traitee(a) : a.status === tab && !traitee(a)))
  const count = (t: string) =>
    t === 'traitees' ? (reel ? 0 : 12) + alerts.filter(traitee).length : alerts.filter((a) => a.status === t && !traitee(a)).length

  function marquer(id: string) {
    if (reel) {
      if (handled[id]) return
      api.alerteLue(id).then(() => setHandled((h) => ({ ...h, [id]: true }))).catch(() => {})
    } else setHandled((h) => ({ ...h, [id]: !h[id] }))
  }

  function avis(id: string, f: 'up' | 'down') {
    setFeedback((p) => ({ ...p, [id]: f }))
    if (reel) api.avisAlerte(id, f === 'up', f === 'up' ? null : 'autre').catch(() => {})
  }

  return (
    <>
      <PageHeader title="Alertes et actions" intro="Triées par montant en jeu et par délai, selon vos seuils. Une alerte = un client, une mesure, une action possible.">
        <div className="segmented" role="tablist" aria-label="Statut des alertes">
          {TABS.map((t) => (
            <button key={t.id} type="button" role="tab" aria-selected={tab === t.id} aria-pressed={tab === t.id} onClick={() => setTab(t.id)}>
              {t.label} <span className="seg-count">{count(t.id)}</span>
            </button>
          ))}
        </div>
      </PageHeader>

      <div className="row-main-side">
        <div className="alert-list">
          {erreur && (
            <Card>
              <p className="empty">Alertes indisponibles : {erreur}</p>
            </Card>
          )}
          {list.length === 0 && (
            <Card>
              <p className="empty">
                {tab === 'traitees' ? 'Les alertes que vous marquez comme traitées apparaissent ici.' : 'Plus rien dans cette liste. Leypilot vous préviendra au prochain texte qui touche vos clients.'}
              </p>
            </Card>
          )}
          {list.map((a) => {
            const c = clientById(a.clientId)
            const m = measureById(a.measureId)
            const fb = feedback[a.id]
            return (
              <Card as="article" key={a.id} className={`alert alert-${a.priority}`}>
                <div className="al-top">
                  <PriorityPill p={a.priority} />
                  {c && (
                    <Link to={`/clients/${c.id}`} className="al-client">
                      <Avatar initials={c.initials} size={26} />
                      {c.name}
                    </Link>
                  )}
                  <span className={`al-amount ${a.amount ? 'loss' : 'muted'}`}>{a.amount ? euro(a.amount, true) : 'Pas de montant'}</span>
                </div>
                <h2 className="al-title">{a.title}</h2>
                <p className="muted">{a.detail}</p>
                <div className="al-meta">
                  {m && (
                    <>
                      <Link to={`/mesures/${m.id}`} className="al-measure">
                        <Icon name="file" size={15} />
                        {m.short}
                      </Link>
                      <LawTrack stage={m.stage} compact />
                    </>
                  )}
                  {a.weeks && (
                    <span className={`al-weeks ${a.weeks <= thresholds.weeks ? 'urgent' : ''}`}>
                      <Icon name="clock" size={15} />
                      {a.weeks} semaines
                    </span>
                  )}
                </div>
                <div className="al-foot">
                  <div className="btn-row">
                    {c && (
                      <Button to={`/clients/${c.id}`} icon="arrow">
                        Voir l’action proposée
                      </Button>
                    )}
                    {!(reel && traitee(a)) && (
                      <Button kind="ghost" onClick={() => marquer(a.id)}>
                        {handled[a.id] ? 'Remettre à traiter' : 'Marquer comme traitée'}
                      </Button>
                    )}
                  </div>
                  <div className="useful" role="group" aria-label="Cette alerte vous a-t-elle été utile ?">
                    <span>{fb ? 'Merci pour votre retour' : 'Alerte utile ?'}</span>
                    <button type="button" aria-label="Oui, utile" aria-pressed={fb === 'up'} onClick={() => avis(a.id, 'up')}>
                      <Icon name="thumbUp" size={16} />
                    </button>
                    <button type="button" aria-label="Non, pas utile" aria-pressed={fb === 'down'} onClick={() => avis(a.id, 'down')}>
                      <Icon name="thumbDown" size={16} />
                    </button>
                  </div>
                </div>
              </Card>
            )
          })}
        </div>

        <div className="side-col">
          {reel ? (
            <Card title="Ma file d’actions">
              {actions.length === 0 ? (
                <p className="empty">Aucune action à décider. Les actions arrivent avec les mesures votées.</p>
              ) : (
                <ul className="checklist">
                  {actions.slice(0, 6).map((t) => (
                    <li key={t.id}>
                      <Link to={`/clients/${t.client_id}`}>{t.texte}</Link>
                    </li>
                  ))}
                </ul>
              )}
            </Card>
          ) : (
          <Card title="Ma file d’actions">
            <ul className="checklist">
              {TODO.map((t, i) => (
                <li key={t}>
                  <label>
                    <input type="checkbox" checked={!!done[i]} onChange={() => setDone((d) => ({ ...d, [i]: !d[i] }))} />
                    <span>{t}</span>
                  </label>
                </li>
              ))}
            </ul>
          </Card>
          )}
          <Card title="Vos seuils">
            <dl className="thresholds">
              <div>
                <dt>Montant en jeu</dt>
                <dd>dès {euro(thresholds.amount)}</dd>
              </div>
              <div>
                <dt>Délai avant l’échéance</dt>
                <dd>moins de {thresholds.weeks} semaines</dd>
              </div>
            </dl>
            <MoreLink to="/parametres">Modifier mes seuils</MoreLink>
          </Card>
          {reel ? (
            <GaugeCard title="Alertes jugées utiles" value={utiles === null ? 0 : Math.round(utiles * 100)} caption={utiles === null ? 'Pas encore de retour' : 'Sur vos retours'} />
          ) : (
            <GaugeCard title="Alertes jugées utiles" value={87} caption="Sur vos 46 derniers retours" />
          )}
        </div>
      </div>
    </>
  )
}
