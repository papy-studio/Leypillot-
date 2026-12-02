import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { Avatar, BarList, Card, GaugeCard, Kpi, MoreLink, PageHeader, Pill, PriorityPill, SearchField, Select } from '../components/ui'
import { clients, euro, thresholds, type Dispositif } from '../data'

export default function Clients() {
  const [q, setQ] = useState('')
  const [sort, setSort] = useState('Montant en jeu')
  const list = useMemo(() => {
    const l = clients.filter((c) => (c.name + c.sector + c.city).toLowerCase().includes(q.toLowerCase()))
    if (sort === 'Montant en jeu') l.sort((a, b) => b.atStake - a.atStake)
    if (sort === 'Échéance') l.sort((a, b) => (a.weeks ?? 99) - (b.weeks ?? 99))
    if (sort === 'Nom') l.sort((a, b) => a.name.localeCompare(b.name))
    return l
  }, [q, sort])

  const byDisp = (['CII', 'CIR', 'JEI', 'CIC'] as Dispositif[]).map((d) => ({
    label: d,
    value: clients.filter((c) => c.dispositifs.includes(d)).length,
    display: (() => { const n = clients.filter((c) => c.dispositifs.includes(d)).length; return n + (n > 1 ? ' clients' : ' client') })(),
  }))

  return (
    <>
      <PageHeader
        title="Mon portefeuille"
        intro={`24 clients suivis. Une alerte devient urgente au-delà de ${euro(thresholds.amount)} ou à moins de ${thresholds.weeks} semaines de l’échéance.`}
      >
        <SearchField placeholder="Rechercher un client" value={q} onChange={setQ} />
      </PageHeader>

      <div className="row-4">
        <Kpi title="Montant en jeu" value="186 k€" caption="Cumul des impacts chiffrés sur 12 mois" trend="up" />
        <Kpi title="Clients urgents" value="3" tone="urgent" caption="Au-dessus d’au moins un de vos seuils" link={{ to: '/alertes', label: 'Voir les alertes' }} />
        <Kpi title="Mesures actives" value="11" caption="Réparties sur 7 clients touchés" link={{ to: '/mesures', label: 'Voir les mesures' }} />
        <GaugeCard title="Chiffrages validés" value={75} caption="18 impacts validés sur 24" />
      </div>

      <Card title="Clients" action={<Select label="Trier par" options={['Montant en jeu', 'Échéance', 'Nom']} value={sort} onChange={setSort} />}>
          <div className="table table-clients" role="table" aria-label="Clients">
            <div className="tr th" role="row">
              <span role="columnheader">Client</span>
              <span role="columnheader">Dispositifs</span>
              <span role="columnheader">Mesures</span>
              <span role="columnheader">En jeu</span>
              <span role="columnheader">Priorité</span>
            </div>
            {list.map((c) => (
              <Link to={`/clients/${c.id}`} className={`tr ${c.id === 'nova' ? 'is-hl' : ''}`} role="row" key={c.id}>
                <span className="td-main with-avatar" role="cell">
                  <Avatar initials={c.initials} />
                  <span>
                    <strong>
                      {c.name} {c.tag && <Pill tone="navy">{c.tag}</Pill>}
                    </strong>
                    <span>
                      {c.sector}, {c.city}
                    </span>
                  </span>
                </span>
                <span role="cell" className="tags">
                  {c.dispositifs.map((d) => (
                    <Pill key={d} tone="quiet">
                      {d}
                    </Pill>
                  ))}
                </span>
                <span role="cell" className="num">
                  {c.activeMeasures}
                </span>
                <span role="cell" className={`num ${c.atStake ? 'loss' : 'muted'}`}>
                  {c.atStake ? euro(-c.atStake, true) : 'À chiffrer'}
                </span>
                <span role="cell">
                  <PriorityPill p={c.priority} />
                </span>
              </Link>
            ))}
            {list.length === 0 && <p className="empty">Aucun client ne correspond à « {q} ».</p>}
          </div>
          <MoreLink to="/clients">Afficher les 17 autres clients</MoreLink>
        </Card>

      <div className="row-2">
        <Card title="Clients par dispositif">
          <BarList items={byDisp} />
        </Card>
        <Card title="Le plus exposé" className="top-buyer">
          <Avatar initials="NC" size={44} />
          <strong>Nova Composites</strong>
          <span className="muted">−40 000 € dans 6 semaines, crédit innovation</span>
          <MoreLink to="/clients/nova">Ouvrir la fiche</MoreLink>
        </Card>
      </div>
    </>
  )
}
