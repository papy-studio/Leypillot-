import { Link } from 'react-router-dom'
import { Card, LawTrack, PageHeader, Pill } from '../components/ui'
import { euro, measures, DISPOSITIF_LABEL } from '../data'
import { useSession } from '../useSession'
import { ListeMesuresReelles } from './MesuresReelles'

export default function Mesures() {
  const { mode } = useSession()
  const toValidate = measures.filter((m) => !m.validated)
  if (mode === 'api')
    return (
      <>
        <PageHeader title="Mesures" intro="Chaque texte suivi est traduit en mesure : ce qui change, pour qui, à partir de quand, et combien." />
        <ListeMesuresReelles />
      </>
    )
  return (
    <>
      <PageHeader title="Mesures" intro="Chaque texte suivi est traduit en mesure : ce qui change, pour qui, à partir de quand, et combien." />

      <div className="measure-grid">
        {measures.map((m) => (
          <Card as="article" key={m.id} className="measure-card">
            <div className="mc-top">
              <Pill tone="quiet">{DISPOSITIF_LABEL[m.dispositif]}</Pill>
              {m.validated ? (
                <Pill tone="ok" icon="checkCircle">
                  Chiffrage validé
                </Pill>
              ) : m.impact === null ? (
                <Pill tone="quiet">Pas encore chiffrable</Pill>
              ) : (
                <Pill tone="amber" icon="clock">
                  En attente de validation
                </Pill>
              )}
            </div>
            <h2 className="mc-title">
              <Link to={`/mesures/${m.id}`}>{m.title}</Link>
            </h2>
            <p className="muted">
              {m.short}, {m.source}
            </p>
            <LawTrack stage={m.stage} />
            <div className="mc-foot">
              <span>
                <strong className={m.impact && m.impact < 0 ? 'loss' : m.impact ? 'gain' : ''}>{m.impact === null ? 'À chiffrer' : euro(m.impact, true)}</strong>
                <span className="muted"> sur {m.clients} clients</span>
              </span>
              {m.effective && <span className="muted">En vigueur le {m.effective}</span>}
            </div>
          </Card>
        ))}
        <Card className="measure-card mc-summary" title="À valider">
          <ul className="todo-rules">
            {toValidate.map((t) => (
              <li key={t.id}>
                <Link to={`/mesures/${t.id}`}>
                  {t.short}
                  <span className="muted">{t.dispositif}</span>
                </Link>
              </li>
            ))}
          </ul>
          <p className="muted small">Tant qu’une règle n’est pas validée, le chiffrage reste indicatif et n’entre pas dans vos alertes urgentes.</p>
        </Card>
      </div>
    </>
  )
}
