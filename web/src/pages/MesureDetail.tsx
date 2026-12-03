import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { Avatar, Button, Card, Kpi, LawTrack, MoreLink, PageHeader, Pill, PriorityPill } from '../components/ui'
import Icon from '../components/Icon'
import { clients, euro, measureById, measures, DISPOSITIF_LABEL } from '../data'
import { DetailMesureReelle } from './MesuresReelles'

const IMPACTS = [
  { id: 'nova', amount: -40000, weeks: 6 },
  { id: 'biosynth', amount: -28000, weeks: 6 },
  { id: 'optimum', amount: -18000, weeks: 6 },
  { id: 'verdi', amount: -10000, weeks: 6 },
]

export default function MesureDetail() {
  const { id = 'cii-2027' } = useParams()
  // Identifiant numérique : mesure réelle de la base ; sinon, mesure de la démo.
  return /^\d+$/.test(id) ? <DetailMesureReelle /> : <MesureDemo id={id} />
}

function MesureDemo({ id }: { id: string }) {
  const m = measureById(id) ?? measures[0]
  const [validated, setValidated] = useState(m.validated)
  const [following, setFollowing] = useState(true)

  return (
    <>
      <PageHeader back={{ to: '/mesures', label: 'Mesures' }} title={m.title} intro={`${m.short}, ${m.ref}. ${DISPOSITIF_LABEL[m.dispositif]}.`}>
        <Button kind="ghost" icon="bell" onClick={() => setFollowing(!following)}>
          {following ? 'Mesure suivie' : 'Suivre la mesure'}
        </Button>
        <Button icon="users" to="/clients">
          Voir les clients touchés
        </Button>
      </PageHeader>

      <div className="row-4 wide-last">
        <Kpi small title="Taux" value="30 → 20 %" caption="Crédit d’impôt innovation des PME" />
        <Kpi small title="Entrée en vigueur" value="01/01/27" caption="Pour les dépenses engagées à partir de cette date" />
        <Kpi small title="Clients touchés" value="4" tone="loss" caption="−96 000 € cumulés sur un an" />
        <Card className="track-card" title="Parcours du texte">
          <LawTrack stage={m.stage} dates={{ proposee: '14 oct.', votee: '27 nov.', publiee: 'mi-déc.', appliquee: '1er janv.' }} />
          <p className="muted small">Prochaine étape attendue : publication au Journal officiel.</p>
        </Card>
      </div>

      <div className="row-main-side">
        <Card
          title="Ce qui change"
          action={
            <Pill tone="navy" icon="sparkle">
              Résumé rédigé par l’IA, à relire
            </Pill>
          }
        >
          <p className="lead">
            Le taux du crédit d’impôt innovation passe de 30 % à 20 % pour les PME. Le plafond de 400 000 € de dépenses éligibles ne change pas. Les dépenses déjà engagées en 2026 gardent l’ancien taux.
          </p>
          <dl className="facts">
            <div>
              <dt>Qui</dt>
              <dd>Les PME qui déclarent des dépenses d’innovation</dd>
            </div>
            <div>
              <dt>Quoi</dt>
              <dd>Taux de 30 % ramené à 20 %, plafond inchangé</dd>
            </div>
            <div>
              <dt>Quand</dt>
              <dd>Dépenses engagées à partir du 1er janvier 2027</dd>
            </div>
          </dl>
          <hr />
          <div className="source-line">
            <Icon name="file" size={18} />
            <span>
              Projet de loi de finances pour 2027, article 12
              <span className="muted"> — {m.source}</span>
            </span>
            <a className="more-link" href="https://www.legifrance.gouv.fr" target="_blank" rel="noreferrer">
              Lire le texte
              <Icon name="external" size={14} />
            </a>
          </div>
        </Card>

        <Card
          title="Règle de calcul"
          action={
            validated ? (
              <Pill tone="ok" icon="checkCircle">
                Validée
              </Pill>
            ) : (
              <Pill tone="amber" icon="clock">
                Chiffrage en attente de validation
              </Pill>
            )
          }
        >
          <pre className="rule">
            <code>
              <span className="k">crédit</span> = min(dépenses, 400 k€) × taux{'\n'}
              <span className="k">taux</span> = 30 % <span className="arrow">→</span> 20 %{'\n'}
              <span className="c">si engagée après le 01/01/2027</span>
            </code>
          </pre>
          <p className="muted small">L’IA lit et explique le texte, le code calcule. Validez la règle pour que les montants comptent dans vos alertes.</p>
          <div className="btn-row">
            {validated ? (
              <Button kind="ghost" icon="code" onClick={() => setValidated(false)}>
                Revoir la règle
              </Button>
            ) : (
              <>
                <Button icon="check" onClick={() => setValidated(true)}>
                  Valider la règle
                </Button>
                <Button kind="ghost">Signaler une erreur</Button>
              </>
            )}
          </div>
        </Card>
      </div>

      <div className="row-main-side">
        <Card title="Clients touchés" action={<span className="count-note">Trié par montant</span>}>
          <ul className="client-list">
            {IMPACTS.map((imp) => {
              const c = clients.find((x) => x.id === imp.id)!
              return (
                <li key={c.id}>
                  <Link to={`/clients/${c.id}`} className={`client-row ${c.id === 'nova' ? 'is-hl' : ''}`}>
                    <Avatar initials={c.initials} />
                    <span className="cr-text">
                      <strong>{c.name}</strong>
                      <span>{c.sector}</span>
                    </span>
                    <span className="cr-amount loss">{validated ? euro(imp.amount, true) : '≈ ' + euro(imp.amount, true)}</span>
                    <span className="muted cr-weeks">{imp.weeks} semaines</span>
                    <PriorityPill p={c.priority} />
                  </Link>
                </li>
              )
            })}
          </ul>
          <MoreLink to="/clients">Tout le portefeuille</MoreLink>
        </Card>

        <Card title="Historique de la mesure">
          <ol className="timeline">
            <li className="future">
              <strong>Publication au Journal officiel</strong>
              <span>Attendue mi-décembre</span>
            </li>
            <li>
              <strong>Règle de calcul validée</strong>
              <span>29 nov., par Sarah Benali</span>
            </li>
            <li>
              <strong>Texte voté en première lecture</strong>
              <span>27 nov., 4 alertes envoyées</span>
            </li>
            <li>
              <strong>Projet de loi déposé</strong>
              <span>14 oct., signalé en veille</span>
            </li>
          </ol>
        </Card>
      </div>
    </>
  )
}
