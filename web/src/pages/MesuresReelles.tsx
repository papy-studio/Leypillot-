// Mesures réelles, lues dans la base via l'API (tables du lot 2). Le montant en jeu et le nombre
// de clients touchés viennent du portefeuille du consultant (chiffrage du lot 3).
import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { Card, LawTrack, PageHeader, Pill } from '../components/ui'
import { api, ErreurApi, type MesureApi, type MesureApiDetail } from '../api'
import { DISPOSITIF_LABEL, euro, type Dispositif, type Stage } from '../data'
import { usePortefeuille } from '../portefeuille'

const EVENEMENT: Record<string, string> = {
  depot: 'Dépôt',
  adoption: 'Vote',
  adoption_amendement: 'Amendement adopté',
  publication: 'Publication au Journal officiel',
  entree_en_vigueur: 'Entrée en vigueur',
  rejet: 'Rejet',
  suppression: 'Suppression',
  censure: 'Censure',
}

const date = (iso: string | null) => (iso ? new Date(iso).toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' }) : null)
// L'article visé arrive parfois déjà préfixé (« article 244 quater B du CGI ») : ne pas le doubler.
const article = (a: string) => (/^article\b/i.test(a) ? a : `article ${a}`)
const titre = (m: MesureApi) => `${m.parametre[0]!.toUpperCase()}${m.parametre.slice(1)} — ${article(m.article_vise)}`
const libelleDispositif = (d: string) => DISPOSITIF_LABEL[d as Dispositif] ?? d

function Parcours({ m }: { m: MesureApi }) {
  if (m.statut === 'abandonnee') return <Pill tone="quiet">Texte abandonné</Pill>
  return <LawTrack stage={m.statut as Stage} />
}

function Application({ m }: { m: MesureApi }) {
  if (!m.date_entree_vigueur) return <span className="muted">Date d’application inconnue</span>
  return (
    <span className="muted">
      S’applique le {date(m.date_entree_vigueur)}
      {m.nature_date === 'estimee' ? ' (estimée, à confirmer)' : ''}
    </span>
  )
}

function Chiffrage({ m }: { m: MesureApi }) {
  const { measureById, chargement } = usePortefeuille()
  if (m.a_revoir || m.resume?.a_verifier)
    return (
      <Pill tone="amber" icon="info">
        À vérifier
      </Pill>
    )
  if (chargement) return null
  const suivie = measureById(String(m.id))
  if (!suivie) return <Pill tone="quiet">Aucun de vos clients</Pill>
  if (suivie.impact === null) return <Pill tone="quiet">Chiffrage à venir</Pill>
  const n = suivie.clients
  return (
    <Pill tone={suivie.impact < 0 ? 'urgent' : 'quiet'}>
      {euro(suivie.impact, true)} · {n} client{n > 1 ? 's' : ''}
    </Pill>
  )
}

export function ListeMesuresReelles() {
  const [mesures, setMesures] = useState<MesureApi[] | null>(null)
  const [erreur, setErreur] = useState<string | null>(null)

  useEffect(() => {
    api
      .mesures()
      .then(setMesures)
      .catch((e) => setErreur(e instanceof ErreurApi ? e.message : 'Chargement impossible.'))
  }, [])

  if (erreur) return <Card><p className="form-error">{erreur}</p></Card>
  if (!mesures) return <Card><p className="empty">Chargement des mesures…</p></Card>
  if (mesures.length === 0)
    return (
      <Card>
        <p className="empty">Aucune mesure suivie pour l’instant. Elles apparaîtront après la prochaine collecte des textes officiels.</p>
      </Card>
    )
  return (
    <div className="measure-grid">
      {mesures.map((m) => (
        <Card as="article" key={m.id} className="measure-card">
          <div className="mc-top">
            <Pill tone="quiet">{libelleDispositif(m.dispositif)}</Pill>
            <Chiffrage m={m} />
          </div>
          <h2 className="mc-title">
            <Link to={`/mesures/${m.id}`}>{titre(m)}</Link>
          </h2>
          {m.resume && <p className="muted">{m.resume.texte}</p>}
          <Parcours m={m} />
          <div className="mc-foot">
            <Application m={m} />
          </div>
        </Card>
      ))}
    </div>
  )
}

export function DetailMesureReelle() {
  const { id } = useParams()
  const [m, setM] = useState<MesureApiDetail | null>(null)
  const [erreur, setErreur] = useState<string | null>(null)

  useEffect(() => {
    api
      .mesure(Number(id))
      .then(setM)
      .catch((e) => setErreur(e instanceof ErreurApi ? e.message : 'Chargement impossible.'))
  }, [id])

  if (erreur || !m)
    return (
      <>
        <PageHeader back={{ to: '/mesures', label: 'Mesures' }} title="Mesure" />
        <Card>
          <p className={erreur ? 'form-error' : 'empty'}>{erreur ?? 'Chargement…'}</p>
        </Card>
      </>
    )

  const references = [m.dossier_legislatif && `Dossier ${m.dossier_legislatif}`, m.nor && `NOR ${m.nor}`, ...m.numeros_amendement.map((n) => `Amendement ${n}`)].filter(Boolean)

  return (
    <>
      <PageHeader back={{ to: '/mesures', label: 'Mesures' }} title={titre(m)} intro={`${libelleDispositif(m.dispositif)}. ${references.join(', ')}`} />
      <div className="row-main-side">
        <Card title="Ce qui change" action={m.resume?.a_verifier ? <Pill tone="amber" icon="info">À vérifier</Pill> : undefined}>
          {m.resume ? (
            <>
              <p>{m.resume.texte}</p>
              <blockquote className="citation">{m.resume.citation}</blockquote>
              <p className="muted small">Résumé rédigé par l’IA à partir du passage cité ; aucun montant n’est produit par l’IA.</p>
            </>
          ) : (
            <p className="empty">Résumé en attente.</p>
          )}
          {m.eli && (
            <a className="more-link" href={m.eli} target="_blank" rel="noreferrer">
              Lire le texte officiel
            </a>
          )}
        </Card>
        <Card title="Parcours du texte">
          <Parcours m={m} />
          <ul className="log">
            {m.etapes.map((e) => (
              <li key={`${e.evenement}${e.date_evenement}`}>
                <span className="log-text">
                  <strong>{EVENEMENT[e.evenement] ?? e.evenement}</strong>
                  <span className="muted">{date(e.date_evenement)}</span>
                </span>
              </li>
            ))}
          </ul>
          <Application m={m} />
          {m.clause_entree_vigueur && <p className="muted small">« {m.clause_entree_vigueur} »</p>}
        </Card>
      </div>
    </>
  )
}
