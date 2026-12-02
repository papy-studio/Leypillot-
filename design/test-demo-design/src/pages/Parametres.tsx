import { useState } from 'react'
import { Button, Card, Chip, PageHeader, Toggle } from '../components/ui'
import Icon from '../components/Icon'
import { euro, sources, DISPOSITIF_LABEL, type Dispositif } from '../data'

export default function Parametres() {
  const [amount, setAmount] = useState(20000)
  const [weeks, setWeeks] = useState(8)
  const [disp, setDisp] = useState<Record<Dispositif, boolean>>({ CIR: true, CII: true, JEI: true, CIC: false })
  const [notif, setNotif] = useState({ center: true, weekly: true })
  const [src, setSrc] = useState<Record<string, boolean>>(Object.fromEntries(sources.map((s) => [s, true])))
  const [saved, setSaved] = useState(false)
  const touch = () => setSaved(false)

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
        </Card>
      </div>
    </>
  )
}
