// Résultat du test d'éligibilité (CIR, CII, JEI) : un encart par dispositif, chaque
// condition avec sa source légale. Utilisé à l'ajout d'un client et sur sa fiche.
import { Card, Pill } from './ui'
import Icon from './Icon'
import type { EligibiliteApi } from '../api'
import { euro } from '../data'

const STATUT: Record<EligibiliteApi['statut'], { label: string; tone: 'ok' | 'amber' | 'quiet'; icon: string }> = {
  eligible: { label: 'Éligible', tone: 'ok', icon: 'checkCircle' },
  a_verifier: { label: 'À vérifier', tone: 'amber', icon: 'clock' },
  non_eligible: { label: 'Non éligible', tone: 'quiet', icon: 'info' },
}

const MARQUE: Record<'oui' | 'non' | 'inconnu', { texte: string; cls: string; lu: string }> = {
  oui: { texte: '✓', cls: 'cond-oui', lu: 'Remplie' },
  non: { texte: '✕', cls: 'cond-non', lu: 'Non remplie' },
  inconnu: { texte: '?', cls: 'cond-inconnu', lu: 'À vérifier' },
}

export default function Eligibilite({ resultats }: { resultats: EligibiliteApi[] }) {
  return (
    <div className="row-3">
      {resultats.map((r) => {
        const s = STATUT[r.statut]
        return (
          <Card
            key={r.dispositif}
            className="elig"
            title={
              <>
                {r.dispositif} <span className="muted elig-nom">{r.nom}</span>
              </>
            }
            action={
              <Pill tone={s.tone} icon={s.icon}>
                {s.label}
              </Pill>
            }
          >
            {r.estimation !== null ? (
              <p className="elig-estimation">
                <strong>{euro(r.estimation)}</strong> <span className="muted small">par an, estimés : {r.estimation_libelle}</span>
              </p>
            ) : r.dispositif === 'JEI' ? (
              <p className="muted small">{r.voie ? `Voie du 3° ${r.voie}. ` : ''}Exonérations sociales : montant selon la paie, non estimé.</p>
            ) : null}
            <ul className="conditions">
              {r.conditions.map((c) => (
                <li key={c.libelle}>
                  <span className={`cond-marque ${MARQUE[c.etat].cls}`} aria-label={MARQUE[c.etat].lu} title={MARQUE[c.etat].lu}>
                    {MARQUE[c.etat].texte}
                  </span>
                  <span>
                    <strong>{c.libelle}</strong>
                    <span className="muted small">
                      {' '}
                      {c.detail}{' '}
                      <a href={c.reference} target="_blank" rel="noreferrer">
                        source
                      </a>
                    </span>
                  </span>
                </li>
              ))}
            </ul>
            {r.a_confirmer.length > 0 && (
              <details className="trace">
                <summary>À confirmer avec le client</summary>
                <ul>
                  {r.a_confirmer.map((a) => (
                    <li key={a}>{a}</li>
                  ))}
                </ul>
              </details>
            )}
          </Card>
        )
      })}
      <p className="muted small elig-note">
        <Icon name="info" size={14} /> Premier tri d’après les articles 244 quater B et 44 sexies-0 A du CGI en vigueur : l’éligibilité définitive dépend de la nature des travaux, que le consultant vérifie.
      </p>
    </div>
  )
}
