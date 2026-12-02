import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { Avatar, BarList, Card, Chip, GaugeCard, Kpi, LawTrack, MoreLink, PriorityPill, Select } from '../components/ui'
import Icon from '../components/Icon'
import { clients, euro, measures, monthlyAtStake, sources, type Dispositif } from '../data'

function AreaChart() {
  const W = 520
  const H = 170
  const max = 200
  const pts = monthlyAtStake.map((d, i) => [40 + (i * (W - 50)) / (monthlyAtStake.length - 1), 10 + H - (d.v / max) * H] as const)
  const line = pts.map((p) => p.join(',')).join(' ')
  const area = `M${pts[0][0]},${H + 10} L${line.replace(/ /g, ' L')} L${pts[pts.length - 1][0]},${H + 10} Z`
  const ticks = [0, 50, 100, 150, 200]
  return (
    <svg className="area-chart" viewBox={`0 0 ${W} ${H + 40}`} role="img" aria-label="Montant en jeu sur les 12 derniers mois, de 12 000 € en décembre à 186 000 € en novembre">
      <defs>
        <linearGradient id="ag" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="var(--amber)" stopOpacity=".55" />
          <stop offset="1" stopColor="var(--amber)" stopOpacity="0" />
        </linearGradient>
      </defs>
      {ticks.map((t) => {
        const y = 10 + H - (t / max) * H
        return (
          <g key={t}>
            <line x1="40" x2={W - 10} y1={y} y2={y} className="grid" />
            <text x="0" y={y + 4} className="axis">{t === 0 ? '0' : t + ' k'}</text>
          </g>
        )
      })}
      {pts.map(([x], i) => (
        <g key={i}>
          <line x1={x} x2={x} y1="10" y2={H + 10} className="grid" />
          {i % 2 === 0 && (
            <text x={x} y={H + 32} textAnchor="middle" className="axis">
              {monthlyAtStake[i].m}
            </text>
          )}
        </g>
      ))}
      <path d={area} fill="url(#ag)" />
      <polyline points={line} className="area-line" />
      <circle cx={pts[pts.length - 1][0]} cy={pts[pts.length - 1][1]} r="5" className="area-dot" />
    </svg>
  )
}

export default function Dashboard() {
  const [sort, setSort] = useState('Plus exposés')
  const sorted = useMemo(() => {
    const list = [...clients]
    if (sort === 'Plus exposés') list.sort((a, b) => b.atStake - a.atStake)
    else list.sort((a, b) => (a.weeks ?? 99) - (b.weeks ?? 99))
    return list.slice(0, 4)
  }, [sort])

  const byDispositif = (['CII', 'CIR', 'JEI', 'CIC'] as Dispositif[]).map((d) => ({
    label: d,
    value: clients.filter((c) => c.dispositifs.includes(d)).reduce((s, c) => s + c.atStake, 0) || 4000,
  }))
  const inProgress = measures.filter((m) => m.stage !== 'appliquee')

  return (
    <div className="grid-dash">
      <Kpi title="Montant en jeu" value="186 k€" trend="up" caption="+38 000 € depuis lundi, sur 7 clients" link={{ to: '/clients', label: 'Voir le portefeuille' }} />
      <Kpi title="Alertes urgentes" value="3" tone="urgent" caption="Au-dessus de vos seuils, sur 7 alertes ouvertes" link={{ to: '/alertes', label: 'Traiter les alertes' }} />
      <GaugeCard title="Chiffrages validés" value={75} caption="18 impacts validés sur 24" link={{ to: '/mesures', label: 'Règles à valider' }} />

      <Card className="span-clients" title="Clients les plus touchés" action={<Select label="Trier" options={['Plus exposés', 'Échéance proche']} value={sort} onChange={setSort} />}>
        <ul className="client-list">
          {sorted.map((c) => (
            <li key={c.id}>
              <Link to={`/clients/${c.id}`} className="client-row">
                <Avatar initials={c.initials} />
                <span className="cr-text">
                  <strong>{c.name}</strong>
                  <span>{c.sector}, {c.dispositifs.join(' et ')}</span>
                </span>
                <span className="cr-amount">{c.atStake ? euro(-c.atStake, true) : 'À chiffrer'}</span>
                <PriorityPill p={c.priority} />
                <span className="row-tools" aria-hidden="true">
                  <Icon name="eye" size={17} />
                  <Icon name="pin" size={17} />
                  <Icon name="more" size={17} />
                </span>
              </Link>
            </li>
          ))}
        </ul>
        <MoreLink to="/clients">Tous les clients</MoreLink>
      </Card>

      <Card className="span-chart" title="Montant en jeu" action={<Select label="Période" options={['12 mois', '6 mois']} value="12 mois" onChange={() => {}} />}>
        <AreaChart />
      </Card>

      <Card className="mini span-m1" title="Mesure la plus lourde">
        <p className="mini-big">Crédit innovation</p>
        <p className="mini-sub">−96 000 € sur 4 clients</p>
      </Card>
      <Card className="mini span-m2" title="Prochaine échéance">
        <p className="mini-big">1er janv.</p>
        <p className="mini-sub">2027, dans 32 jours</p>
      </Card>
      <Card className="mini span-m3" title="Client le plus exposé">
        <Link to="/clients/nova" className="mini-client">
          <Avatar initials="NC" size={30} />
          <strong>Nova Composites</strong>
          <span>Client B, −40 000 €</span>
        </Link>
      </Card>

      <Card className="span-b1" title="Textes en cours" action={<span className="count-note">{inProgress.length} suivis</span>}>
        <ul className="text-mini">
          {inProgress.slice(0, 4).map((m) => (
            <li key={m.id}>
              <Link to={`/mesures/${m.id}`}>
                <span className="tm-title">{m.short}</span>
                <LawTrack stage={m.stage} compact />
              </Link>
            </li>
          ))}
        </ul>
      </Card>

      <Card className="span-b2" title="Dispositifs les plus touchés">
        <BarList items={byDispositif.map((b) => ({ ...b, display: Math.round(b.value / 1000) + ' k€' }))} />
      </Card>

      <Card className="span-b3" title="Sources suivies">
        <div className="chips">
          {sources.map((s) => (
            <Chip key={s} active>
              {s}
            </Chip>
          ))}
          <Chip>Ajouter une source</Chip>
        </div>
      </Card>
    </div>
  )
}
