import { useEffect, useState } from 'react'
import { Button, Card, Chip, PageHeader, Pill, Toggle } from '../components/ui'
import Icon from '../components/Icon'
import { api, ErreurApi, type EtatSource } from '../api'
import { activerPush, desactiverPush, etatPush, type EtatPush } from '../push'
import { euro, sources, DISPOSITIF_LABEL, type Dispositif } from '../data'
import { useSession } from '../useSession'

const NOM_SOURCE: Record<string, string> = {
  JORF: 'Journal officiel',
  LEGI: 'Légifrance (codes)',
  AN: 'Assemblée nationale',
  SENAT: 'Sénat',
  BOFIP: 'BOFiP-Impôts',
  DEMO: 'source-demo (fictif)',
}

const TEXTE_PUSH: Record<EtatPush, string> = {
  actif: 'Activées sur cet appareil : vous êtes prévenu dès qu’une alerte devient urgente',
  inactif: 'Être prévenu sur cet appareil dès qu’une alerte devient urgente',
  refuse: 'Bloquées par le navigateur : autorisez les notifications pour Leypilot dans ses réglages',
  indisponible: 'Ce navigateur ne gère pas les notifications',
}

export default function Parametres() {
  const [amount, setAmount] = useState(20000)
  const [weeks, setWeeks] = useState(8)
  const [disp, setDisp] = useState<Record<Dispositif, boolean>>({ CIR: true, CII: true, JEI: true, CIC: false })
  const [notif, setNotif] = useState({ center: true, weekly: true })
  const [src, setSrc] = useState<Record<string, boolean>>(Object.fromEntries(sources.map((s) => [s, true])))
  const [saved, setSaved] = useState(false)
  const touch = () => setSaved(false)
  const { mode } = useSession()
  const [push, setPush] = useState<EtatPush>('inactif')
  const [pushErreur, setPushErreur] = useState<string | null>(null)
  const [etats, setEtats] = useState<EtatSource[] | null>(null)

  useEffect(() => {
    etatPush().then(setPush).catch(() => setPush('indisponible'))
    if (mode === 'api') api.supervision().then(setEtats).catch(() => setEtats(null))
  }, [mode])

  async function basculerPush(actif: boolean) {
    setPushErreur(null)
    if (mode !== 'api') {
      setPushErreur('Connectez-vous pour recevoir les notifications : la démo n’envoie rien.')
      return
    }
    try {
      setPush(actif ? await activerPush() : await desactiverPush())
    } catch (err) {
      setPushErreur(err instanceof ErreurApi ? err.message : 'Activation impossible.')
    }
  }

  return (
    <>
      <PageHeader title="Paramètres" intro="Réglez Leypilot sur votre portefeuille. Ces réglages ne concernent que vous.">
        <Button icon={saved ? 'check' : undefined} onClick={() => setSaved(true)}>
          {saved ? 'Réglages enregistrés' : 'Enregistrer les réglages'}
        </Button>
      </PageHeader>

      <div className="row-main-side">
        <Card title="Seuils d’urgence">
          <p className="muted">Une alerte passe en urgent dès que l’un des deux seuils est franchi.</p>
          <div className="slider-field">
            <label htmlFor="s-amount">
              Montant en jeu à partir de <strong>{euro(amount)}</strong>
            </label>
            <input id="s-amount" type="range" min={5000} max={100000} step={5000} value={amount} onChange={(e) => (setAmount(+e.target.value), touch())} style={{ ['--p' as string]: `${((amount - 5000) / 95000) * 100}%` }} />
            <span className="slider-scale">
              <span>5 000 €</span>
              <span>100 000 €</span>
            </span>
          </div>
          <div className="slider-field">
            <label htmlFor="s-weeks">
              Échéance dans moins de <strong>{weeks} semaines</strong>
            </label>
            <input id="s-weeks" type="range" min={1} max={26} value={weeks} onChange={(e) => (setWeeks(+e.target.value), touch())} style={{ ['--p' as string]: `${((weeks - 1) / 25) * 100}%` }} />
            <span className="slider-scale">
              <span>1 semaine</span>
              <span>6 mois</span>
            </span>
          </div>
          <p className="note">
            <Icon name="info" size={16} />
            Avec ces réglages, {amount <= 20000 ? 3 : amount <= 30000 ? 2 : 1} alertes seraient urgentes aujourd’hui.
          </p>
        </Card>

        <Card title="Dispositifs suivis">
          <ul className="toggle-list">
            {(Object.keys(disp) as Dispositif[]).map((d) => (
              <li key={d}>
                <span>
                  <strong>{d}</strong>
                  <span className="muted">{DISPOSITIF_LABEL[d]}</span>
                </span>
                <Toggle label={DISPOSITIF_LABEL[d]} checked={disp[d]} onChange={(v) => (setDisp({ ...disp, [d]: v }), touch())} />
              </li>
            ))}
          </ul>
        </Card>
      </div>

      <div className="row-main-side">
        <Card title="Où recevoir les alertes">
          <ul className="toggle-list">
            <li>
              <span>
                <strong>Centre d’alertes Leypilot</strong>
                <span className="muted">Toutes les alertes, rangées par priorité dans l’outil</span>
              </span>
              <Toggle label="Centre d’alertes" checked={notif.center} onChange={(v) => (setNotif({ ...notif, center: v }), touch())} />
            </li>
            <li>
              <span>
                <strong>Point du lundi</strong>
                <span className="muted">Un récapitulatif de la semaine à l’ouverture de Leypilot</span>
              </span>
              <Toggle label="Point du lundi" checked={notif.weekly} onChange={(v) => (setNotif({ ...notif, weekly: v }), touch())} />
            </li>
            <li className={push === 'indisponible' || push === 'refuse' ? 'is-disabled' : ''}>
              <span>
                <strong>
                  <Icon name="bell" size={15} /> Notifications sur cet appareil
                </strong>
                <span className="muted">{TEXTE_PUSH[push]}</span>
                {pushErreur && <span className="form-error">{pushErreur}</span>}
              </span>
              <Toggle label="Notifications sur cet appareil" checked={push === 'actif'} onChange={basculerPush} disabled={push === 'indisponible' || push === 'refuse'} />
            </li>
            <li className="is-disabled">
              <span>
                <strong>
                  <Icon name="mail" size={15} /> E-mail
                </strong>
                <span className="muted">Désactivé : vos alertes restent dans Leypilot et ne s’ajoutent pas à votre boîte mail</span>
              </span>
              <Toggle label="E-mail" checked={false} onChange={() => {}} disabled />
            </li>
          </ul>
        </Card>

        <Card title="Sources de veille">
          <div className="chips">
            {sources.map((s) => (
              <Chip key={s} active={src[s]} onClick={() => (setSrc({ ...src, [s]: !src[s] }), touch())}>
                {s}
              </Chip>
            ))}
          </div>
          <p className="muted small">Leypilot interroge ces sources plusieurs fois par jour. Désactiver une source peut faire manquer un texte.</p>
          {etats && (
            <ul className="sources-state" aria-label="État de la collecte">
              {etats.map((e) => (
                <li key={e.source}>
                  <span>
                    <strong>{NOM_SOURCE[e.source] ?? e.source}</strong>
                    <span className="muted small">
                      {e.alerte ?? `Dernier passage le ${new Date(e.dernier_passage!).toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' })}`}
                    </span>
                  </span>
                  <Pill tone={e.alerte ? 'urgent' : 'ok'} icon={e.alerte ? 'info' : 'checkCircle'}>
                    {e.alerte ? 'À vérifier' : 'OK'}
                  </Pill>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </>
  )
}
