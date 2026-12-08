import { useEffect, useMemo, useState } from 'react'
import { api, type EtatSource } from '../api'
import { Link } from 'react-router-dom'
import { BarList, Card, GaugeCard, Kpi, LawTrack, MoreLink, PageHeader, Pill, SearchField } from '../components/ui'
import Icon from '../components/Icon'
import { sources, STAGES, type Dispositif } from '../data'
import { usePortefeuille } from '../portefeuille'

const NOM_SOURCE: Record<string, string> = { JORF: 'Journal officiel', LEGI: 'Légifrance', AN: 'Assemblée nationale', SENAT: 'Sénat', BOFIP: 'BOFiP-Impôts', DEMO: 'source-demo (fictif)' }

const FILTERS: ('Tous' | Dispositif)[] = ['Tous', 'CIR', 'CII', 'JEI', 'CIC']

export default function Veille() {
  const { reel, measures, clients } = usePortefeuille()
  const [etats, setEtats] = useState<EtatSource[]>([])
  useEffect(() => {
    if (reel) api.supervision().then(setEtats).catch(() => {})
  }, [reel])
  const [filter, setFilter] = useState<(typeof FILTERS)[number]>('Tous')
  const [q, setQ] = useState('')
  const rows = useMemo(
    () =>
      measures.filter(
        (m) => (filter === 'Tous' || m.dispositif === filter) && (q === '' || (m.title + m.source + m.short).toLowerCase().includes(q.toLowerCase())),
      ),
    [filter, q, measures],
  )
  const votees = measures.filter((m) => m.stage === 'votee' || m.stage === 'publiee').length
  const touches = clients.filter((c) => c.activeMeasures > 0).length
  const stageCount = STAGES.map((s) => ({ label: s.label, value: measures.filter((m) => m.stage === s.id).length }))

  return (
    <>
      <PageHeader title="Veille réglementaire" intro={reel ? 'Les textes qui touchent votre portefeuille, du dépôt à l’entrée en vigueur.' : 'Les textes qui touchent votre portefeuille, du dépôt à l’entrée en vigueur. Dernière analyse il y a 12 minutes.'}>
        <SearchField placeholder="Rechercher un texte" value={q} onChange={setQ} />
      </PageHeader>

      {reel ? (
        <div className="row-4">
          <Kpi title="Mesures suivies" value={String(measures.length)} caption="Du dépôt à l’entrée en vigueur" link={{ to: '/parametres', label: 'Voir les sources' }} />
          <Kpi title="Pertinents pour vous" value={String(measures.filter((m) => m.clients > 0).length)} caption="Touchent au moins un de vos clients" link={{ to: '/mesures', label: 'Voir les mesures' }} />
          <Kpi title="Votés, pas en vigueur" value={String(votees)} tone="urgent" caption="La fenêtre pour agir est ouverte" link={{ to: '/alertes', label: 'Voir les actions' }} />
          <GaugeCard title="Portefeuille touché" value={clients.length ? Math.round((touches / clients.length) * 100) : 0} caption={`${touches} clients touchés sur ${clients.length}`} />
        </div>
      ) : (
        <div className="row-4">
          <Kpi title="Textes analysés" value="612" caption="Sur 7 jours, toutes sources confondues" link={{ to: '/historique', label: 'Voir le journal' }} />
          <Kpi title="Pertinents pour vous" value="5" caption="Touchent au moins un de vos clients" link={{ to: '/mesures', label: 'Voir les mesures' }} />
          <Kpi title="Votés, pas en vigueur" value="1" tone="urgent" caption="La fenêtre pour agir est ouverte" link={{ to: '/alertes', label: 'Voir les actions' }} />
          <GaugeCard title="Portefeuille couvert" value={92} caption="22 clients analysés sur 24" />
        </div>
      )}

      <div className="row-main-side">
        <Card
          title="Textes suivis"
          action={
            <div className="segmented" role="group" aria-label="Filtrer par dispositif">
              {FILTERS.map((f) => (
                <button key={f} type="button" aria-pressed={filter === f} onClick={() => setFilter(f)}>
                  {f}
                </button>
              ))}
            </div>
          }
        >
          <div className="table" role="table" aria-label="Textes suivis">
            <div className="tr th" role="row">
              <span role="columnheader">Texte</span>
              <span role="columnheader">Étape</span>
              <span role="columnheader">Dispositif</span>
              <span role="columnheader">Clients</span>
            </div>
            {rows.map((m, i) => (
              <Link to={`/mesures/${m.id}`} className={`tr ${i === 0 && m.stage === 'votee' ? 'is-hl' : ''}`} role="row" key={m.id}>
                <span className="td-main" role="cell">
                  <strong>{m.title}</strong>
                  <span>
                    {m.source}, {m.ref}. Détecté le {m.detected}
                  </span>
                </span>
                <span role="cell">
                  <LawTrack stage={m.stage} compact />
                </span>
                <span role="cell">
                  <Pill tone="quiet">{m.dispositif}</Pill>
                </span>
                <span role="cell" className="num">
                  {m.clients}
                </span>
              </Link>
            ))}
            {rows.length === 0 && <p className="empty">Aucun texte ne correspond. Essayez un autre dispositif ou effacez la recherche.</p>}
          </div>
          <MoreLink to="/historique">Tout le journal de veille</MoreLink>
        </Card>

        <div className="side-col">
          <Card title="Où en sont les textes">
            <BarList items={stageCount} />
            <p className="note">
              <Icon name="info" size={16} />
              Leypilot vous prévient dès le dépôt d’un texte, mais ne propose d’action qu’une fois le texte voté.
            </p>
          </Card>
          <Card title="Sources suivies">
            <ul className="source-list">
              {reel
                ? etats.map((e) => (
                    <li key={e.source}>
                      <span>{NOM_SOURCE[e.source] ?? e.source}</span>
                      <span className="muted">{e.dernier_passage ? new Date(e.dernier_passage).toLocaleString('fr-FR', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }) : 'pas encore collectée'}</span>
                    </li>
                  ))
                : sources.map((s, i) => (
                    <li key={s}>
                      <span>{s}</span>
                      <span className="muted">{['il y a 12 min', 'il y a 1 h', 'il y a 1 h', 'il y a 3 h', 'il y a 12 min'][i]}</span>
                    </li>
                  ))}
            </ul>
          </Card>
        </div>
      </div>
    </>
  )
}
