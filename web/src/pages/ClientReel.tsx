// Fiche d'un client réel : impacts chiffrés par le moteur (lot 3), trace du calcul,
// actions proposées (lot 4, G4) et décision du consultant (G5, inscrite au journal G6).
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Card, Kpi, LawTrack, PageHeader, Pill, PriorityPill } from '../components/ui'
import Icon from '../components/Icon'
import DecisionPanel from '../components/DecisionPanel'
import Eligibilite from '../components/Eligibilite'
import { decisionLisible } from '../journal'
import { api, ErreurApi, type FicheClientApi, type ImpactApi, type LigneJournal } from '../api'
import { DISPOSITIF_LABEL, euro, type Dispositif } from '../data'

const STATUT_CHIFFRAGE: Record<string, { label: string; tone: 'ok' | 'amber' | 'quiet' | 'urgent' }> = {
  ok: { label: 'Chiffrage validé', tone: 'ok' },
  a_verifier: { label: 'À vérifier', tone: 'amber' },
  en_attente: { label: 'En attente de règle', tone: 'amber' },
  impossible: { label: 'Pas encore chiffrable', tone: 'quiet' },
}

// Les étapes de la JEI ne sont pas toutes des euros : un âge, une condition remplie.
function valeur(v: string, libelle = '') {
  const n = Number(v)
  if (Number.isNaN(n)) return v
  if (libelle.includes('(années)')) return `${n} ans`
  if (libelle.includes('(1 si oui)')) return n ? 'oui' : 'non'
  return n > 0 && n < 1 ? `${Math.round(n * 1000) / 10} %` : euro(n)
}

function dateCourte(iso: string | null) {
  return iso ? new Date(iso).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short', year: 'numeric' }) : null
}

function Impact({ i }: { i: ImpactApi }) {
  const statut = STATUT_CHIFFRAGE[i.statut] ?? { label: i.statut, tone: 'quiet' as const }
  const avant = i.aideActuelle ?? 0
  const apres = i.aideReforme ?? 0
  return (
    <Card
      title={
        <>
          Impact chiffré : <Link to={`/mesures/${i.measureId}`}>{i.title}</Link>
        </>
      }
      action={
        <Pill tone={statut.tone} icon={i.statut === 'ok' ? 'checkCircle' : 'clock'}>
          {statut.label}
        </Pill>
      }
    >
      {i.aideActuelle !== null && i.aideReforme !== null ? (
        <>
          <div className="compare">
            <div className="cmp-row">
              <span className="cmp-label">Loi actuelle{i.ancienneValeur ? `, ${i.ancienneValeur}` : ''}</span>
              <span className="cmp-bar">
                <span style={{ width: '100%' }} />
              </span>
              <strong>{euro(avant)}</strong>
            </div>
            <div className="cmp-row">
              <span className="cmp-label">Avec la mesure{i.nouvelleValeur ? `, ${i.nouvelleValeur}` : ''}</span>
              <span className="cmp-bar">
                <span style={{ width: `${avant ? (apres / avant) * 100 : 0}%` }} />
                <span className="cmp-gap" style={{ width: `${avant ? ((avant - apres) / avant) * 100 : 0}%` }} />
              </span>
              <strong>{euro(apres)}</strong>
            </div>
          </div>
          <p className="delta">
            <span className={apres < avant ? 'loss' : 'gain'}>{euro(apres - avant, true)}</span> par an
            {i.effective ? `, à partir du ${i.effective}` : ''}
          </p>
        </>
      ) : (
        <p className="muted">{i.motif ?? 'Le moteur n’a pas pu chiffrer cette mesure pour ce client.'}</p>
      )}
      {i.champsManquants.length > 0 && <p className="muted small">Champs à compléter dans le profil : {i.champsManquants.join(', ')}.</p>}
      {i.statut !== 'ok' && i.motif && i.aideActuelle !== null && <p className="muted small">{i.motif}</p>}
      {i.traceReforme.length > 0 && (
        <details className="trace">
          <summary>Voir le calcul (moteur déterministe, sources Légifrance)</summary>
          <ol>
            {i.traceReforme.map((e, n) => (
              <li key={n}>
                <span>{e.libelle}</span> <strong>{valeur(e.valeur, e.libelle)}</strong>{' '}
                {e.source.startsWith('http') ? (
                  <a href={e.source} target="_blank" rel="noreferrer" className="muted small">
                    source
                  </a>
                ) : (
                  <span className="muted small">{e.source}</span>
                )}
              </li>
            ))}
          </ol>
          {i.calculeLe && <p className="muted small">Calculé le {dateCourte(i.calculeLe)}. Le LLM ne produit jamais un montant.</p>}
        </details>
      )}
    </Card>
  )
}

export default function ClientReel({ id }: { id: string }) {
  const [fiche, setFiche] = useState<FicheClientApi | null>(null)
  const [erreur, setErreur] = useState<string | null>(null)
  const [decisions, setDecisions] = useState<Record<number, LigneJournal>>({})

  const [relu, setRelu] = useState(0)

  useEffect(() => {
    let actif = true
    api
      .ficheClient(id)
      .then((f) => {
        if (!actif) return
        setFiche(f)
        // Client tout juste ajouté : le chiffrage tourne en arrière-plan, on relit une fois.
        const ajouteAujourdhui = f.eligibilite?.teste_le === new Date().toISOString().slice(0, 10)
        if (ajouteAujourdhui && f.impacts.length === 0 && relu === 0) setTimeout(() => actif && setRelu(1), 2500)
      })
      .catch((e: unknown) => actif && setErreur(e instanceof ErreurApi && e.statut === 404 ? 'Ce client n’est pas dans votre portefeuille.' : String(e instanceof Error ? e.message : e)))
    return () => {
      actif = false
    }
  }, [id, relu])

  if (erreur)
    return (
      <>
        <PageHeader back={{ to: '/clients', label: 'Clients' }} title="Client" />
        <Card>
          <p className="empty">{erreur}</p>
        </Card>
      </>
    )
  if (!fiche)
    return (
      <>
        <PageHeader back={{ to: '/clients', label: 'Clients' }} title="Client" />
        <Card>
          <p className="empty">Chargement de la fiche…</p>
        </Card>
      </>
    )

  const { client: c, impacts, actions } = fiche
  const principal = [...impacts].sort((a, b) => (b.ecart ?? 0) - (a.ecart ?? 0))[0]
  const depenses = principal?.traceActuelle.find((e) => e.libelle.toLowerCase().startsWith('dépenses'))
  const actives = actions.filter((a) => a.aTraiter || decisions[a.id])

  return (
    <>
      <PageHeader
        back={{ to: '/clients', label: 'Clients' }}
        title={
          <>
            {c.name} {c.tag && <Pill tone="navy">{c.tag}</Pill>}
          </>
        }
        intro={`${[c.sector, c.city].filter(Boolean).join(', ')}. Dispositifs : ${c.dispositifs.map((d) => DISPOSITIF_LABEL[d as Dispositif] ?? d).join(', ') || 'aucun déclaré'}.`}
      >
        <PriorityPill p={c.priority} />
      </PageHeader>

      <div className="row-4">
        <Kpi title="Montant en jeu" value={c.atStake ? `−${Math.round(c.atStake / 1000)} k€` : '—'} tone="loss" caption={principal ? principal.title : 'Aucune mesure ne touche ce client'} />
        <Kpi title="Délai pour agir" value={c.weeks ? `${c.weeks} sem.` : '—'} caption={principal?.effective ? `Avant l’entrée en vigueur du ${principal.effective}` : 'Pas de date connue'} />
        <Kpi title="Dépenses déclarées" value={depenses ? `${Math.round(Number(depenses.valeur) / 1000)} k€` : '—'} caption="Dernière année déclarée" />
        <Kpi title="Mesures actives" value={String(c.activeMeasures)} caption={c.profilComplet ? 'Profil complet' : 'Profil incomplet : chiffrage partiel'} />
      </div>

      {impacts.length === 0 && (
        <Card>
          <p className="empty">Aucune mesure suivie ne touche ce client pour l’instant.</p>
        </Card>
      )}
      {fiche.eligibilite && (
        <>
          <h2 className="section-title">
            Éligibilité aux dispositifs <span className="muted small">testée le {dateCourte(fiche.eligibilite.teste_le)}</span>
          </h2>
          <Eligibilite resultats={fiche.eligibilite.resultats} />
        </>
      )}
      {impacts.map((i) => (
        <Impact key={i.measureId} i={i} />
      ))}

      {impacts.length > 0 && (
        <Card title="Mesures qui touchent ce client">
          <ul className="linked">
            {impacts.map((i) => (
              <li key={i.measureId}>
                <Link to={`/mesures/${i.measureId}`}>
                  <span className="lk-top">
                    <strong>{i.short}</strong>
                    <span className={i.ecart === null ? 'muted' : i.ecart > 0 ? 'loss' : 'gain'}>{i.ecart === null ? 'À chiffrer' : euro(-i.ecart, true)}</span>
                  </span>
                  <span className="lk-title">{i.title}</span>
                  <LawTrack stage={i.stage} compact />
                </Link>
              </li>
            ))}
          </ul>
        </Card>
      )}

      <Card title="Actions proposées" action={<span className="count-note">Triées par priorité</span>}>
        {actives.length === 0 ? (
          <p className="empty">Aucune action à décider. Leypilot propose des actions dès qu’une mesure est votée (règle A5).</p>
        ) : (
          <ol className="actions">
            {actives.map((a, rang) => {
              const d = decisions[a.id]
              const s = !d ? 'todo' : d.decision === 'accepter' ? 'accepted' : 'dismissed'
              return (
                <li key={a.id} className={`action is-${s}`}>
                  <span className="action-rank" aria-hidden="true">
                    {s === 'accepted' ? <Icon name="check" size={16} stroke={2.4} /> : rang + 1}
                  </span>
                  <div className="action-body">
                    <strong>{a.libelle}</strong>
                    <span className="muted">{a.texte}</span>
                    {a.echeance && (
                      <Pill tone={rang === 0 ? 'urgent' : 'quiet'} icon="clock">
                        Avant le {dateCourte(a.echeance)}
                      </Pill>
                    )}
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
                        action_id: a.id,
                        action_libelle: a.libelle,
                        contexte: { client: c.name, mesure: impacts.find((i) => i.measureId === a.measureId)?.short ?? null, montant: c.atStake ? -c.atStake : null },
                      }}
                      onDecide={(ligne) => setDecisions((p) => ({ ...p, [a.id]: ligne }))}
                    />
                  )}
                </li>
              )
            })}
          </ol>
        )}
        <p className="quote">L’outil propose, le consultant décide. Leypilot ne contacte jamais le client.</p>
      </Card>
    </>
  )
}
