// Ajouter un client (zone Clients) : profil quantitatif de l'entreprise, test
// d'éligibilité au CIR, au CII et à la JEI, puis enregistrement dans le portefeuille.
import { useState, type FormEvent, type ReactNode } from 'react'
import { useNavigate } from 'react-router-dom'
import { Card, PageHeader } from '../components/ui'
import Eligibilite from '../components/Eligibilite'
import { api, ErreurApi, type EligibiliteApi, type NouveauClient as Saisie } from '../api'

type TroisEtats = '' | 'oui' | 'non'

interface Formulaire {
  raison_sociale: string
  siren: string
  secteur_naf: string
  date_creation: string
  cloture_exercice: string
  effectif: string
  chiffre_affaires: string
  total_bilan: string
  depenses_recherche: string
  depenses_innovation: string
  charges_deductibles: string
  aide_jei: string
  regime_reel: TroisEtats
  capital_personnes_physiques: TroisEtats
  creation_nouvelle: TroisEtats
  dirigee_par_chercheurs: TroisEtats
}

const VIDE: Formulaire = {
  raison_sociale: '',
  siren: '',
  secteur_naf: '',
  date_creation: '',
  cloture_exercice: '12-31',
  effectif: '',
  chiffre_affaires: '',
  total_bilan: '',
  depenses_recherche: '',
  depenses_innovation: '',
  charges_deductibles: '',
  aide_jei: '',
  regime_reel: 'oui',
  capital_personnes_physiques: '',
  creation_nouvelle: '',
  dirigee_par_chercheurs: '',
}

const CLOTURES = [
  ['12-31', '31 décembre'],
  ['03-31', '31 mars'],
  ['06-30', '30 juin'],
  ['09-30', '30 septembre'],
]

// Une date de création ne peut pas être dans le futur (calculée une fois, hors rendu).
const AUJOURDHUI = new Date().toISOString().slice(0, 10)

const nombre = (v: string) => (v.trim() === '' ? null : Number(v.replace(/\s/g, '').replace(',', '.')))
const booleen = (v: TroisEtats) => (v === '' ? null : v === 'oui')

function versApi(f: Formulaire): Saisie {
  return {
    raison_sociale: f.raison_sociale,
    siren: f.siren.replace(/\s/g, '') || null,
    secteur_naf: f.secteur_naf.trim() || null,
    date_creation: f.date_creation || null,
    cloture_exercice: f.cloture_exercice,
    effectif: nombre(f.effectif),
    chiffre_affaires: nombre(f.chiffre_affaires),
    total_bilan: nombre(f.total_bilan),
    depenses_recherche: nombre(f.depenses_recherche),
    depenses_innovation: nombre(f.depenses_innovation),
    charges_deductibles: nombre(f.charges_deductibles),
    aide_jei: nombre(f.aide_jei),
    regime_reel: booleen(f.regime_reel),
    capital_personnes_physiques: booleen(f.capital_personnes_physiques),
    creation_nouvelle: booleen(f.creation_nouvelle),
    dirigee_par_chercheurs: booleen(f.dirigee_par_chercheurs),
  }
}

function Champ({ label, aide, children }: { label: string; aide?: string; children: ReactNode }) {
  return (
    <label className="field">
      <span>{label}</span>
      {children}
      {aide && <span className="muted small field-aide">{aide}</span>}
    </label>
  )
}

export default function NouveauClient() {
  const navigate = useNavigate()
  const [f, setF] = useState<Formulaire>(VIDE)
  const [resultats, setResultats] = useState<EligibiliteApi[] | null>(null)
  const [erreur, setErreur] = useState<string | null>(null)
  const [envoi, setEnvoi] = useState(false)

  const maj = (cle: keyof Formulaire) => (e: { target: { value: string } }) => {
    setF((p) => ({ ...p, [cle]: e.target.value }))
    setResultats(null) // un résultat ne vaut que pour le profil testé
  }

  const montant = (cle: keyof Formulaire, label: string, aide?: string) => (
    <Champ label={label} aide={aide}>
      <input type="number" min={0} step="any" inputMode="decimal" placeholder="€" value={f[cle]} onChange={maj(cle)} />
    </Champ>
  )

  const choix = (cle: keyof Formulaire, label: string, aide?: string) => (
    <Champ label={label} aide={aide}>
      <select value={f[cle]} onChange={maj(cle)}>
        <option value="">Ne sait pas</option>
        <option value="oui">Oui</option>
        <option value="non">Non</option>
      </select>
    </Champ>
  )

  async function tester(e: FormEvent) {
    e.preventDefault()
    setErreur(null)
    setEnvoi(true)
    try {
      setResultats(await api.testerEligibilite(versApi(f)))
    } catch (err) {
      setErreur(err instanceof ErreurApi ? err.message : 'Test impossible.')
    } finally {
      setEnvoi(false)
    }
  }

  async function ajouter() {
    setErreur(null)
    setEnvoi(true)
    try {
      const { id } = await api.ajouterClient(versApi(f))
      navigate(`/clients/${id}`)
    } catch (err) {
      setErreur(err instanceof ErreurApi ? err.message : 'Ajout impossible.')
      setEnvoi(false)
    }
  }

  return (
    <>
      <PageHeader
        back={{ to: '/clients', label: 'Clients' }}
        title="Ajouter un client"
        intro="Renseignez le profil de l’entreprise : Leypilot teste son éligibilité au CIR, au CII et à la JEI, puis chiffre pour elle les mesures déjà suivies."
      />

      <form onSubmit={tester} className="nouveau-client">
        <div className="row-2">
          <Card title="Entreprise">
            <div className="form-grille">
              <Champ label="Raison sociale">
                <input required minLength={2} maxLength={200} value={f.raison_sociale} onChange={maj('raison_sociale')} />
              </Champ>
              <Champ label="SIREN" aide="9 chiffres, facultatif">
                <input inputMode="numeric" pattern="\s*(\d\s*){9}" value={f.siren} onChange={maj('siren')} />
              </Champ>
              <Champ label="Code NAF" aide="Ex. 62.01Z">
                <input maxLength={6} value={f.secteur_naf} onChange={maj('secteur_naf')} />
              </Champ>
              <Champ label="Date de création" aide="JEI : moins de 8 ans">
                <input type="date" max={AUJOURDHUI} value={f.date_creation} onChange={maj('date_creation')} />
              </Champ>
              <Champ label="Clôture de l’exercice">
                <select value={f.cloture_exercice} onChange={maj('cloture_exercice')}>
                  {CLOTURES.map(([v, l]) => (
                    <option key={v} value={v}>
                      {l}
                    </option>
                  ))}
                </select>
              </Champ>
            </div>
          </Card>

          <Card title="Taille (dernier exercice)">
            <div className="form-grille">
              <Champ label="Effectif" aide="Nombre moyen de salariés, groupe compris">
                <input type="number" min={0} step={1} inputMode="numeric" value={f.effectif} onChange={maj('effectif')} />
              </Champ>
              {montant('chiffre_affaires', 'Chiffre d’affaires')}
              {montant('total_bilan', 'Total du bilan')}
            </div>
            <p className="muted small">PME : moins de 250 personnes, et chiffre d’affaires sous 50 M€ ou bilan sous 43 M€.</p>
          </Card>
        </div>

        <div className="row-2">
          <Card title="Recherche et innovation (exercice en cours)">
            <div className="form-grille">
              {montant('depenses_recherche', 'Dépenses de recherche', 'CIR : personnel de recherche, amortissements, sous-traitance agréée')}
              {montant('depenses_innovation', 'Dépenses d’innovation', 'CII : prototypes ou installations pilotes de nouveaux produits')}
              {montant('charges_deductibles', 'Total des charges déductibles', 'JEI : la recherche doit en représenter au moins 20 %')}
              {montant('aide_jei', 'Aide JEI de l’exercice', 'Exonérations sociales, si l’entreprise a déjà le statut')}
            </div>
          </Card>

          <Card title="Situation fiscale et capital">
            <div className="form-grille">
              {choix('regime_reel', 'Imposée d’après son bénéfice réel', 'Activité industrielle, commerciale ou agricole')}
              {choix('capital_personnes_physiques', 'Capital détenu à 50 % au moins par des personnes physiques', 'Ou par d’autres JEI, des fonds de capital-risque, des fondations, des établissements de recherche')}
              {choix('creation_nouvelle', 'Création nouvelle', 'Ni concentration, ni restructuration, ni extension, ni reprise d’activité')}
              {choix('dirigee_par_chercheurs', 'Dirigée ou détenue à 10 % par des étudiants ou chercheurs', 'Jeune entreprise universitaire (voie b de la JEI)')}
            </div>
          </Card>
        </div>

        {erreur && (
          <p className="form-error" role="alert">
            {erreur}
          </p>
        )}
        <div className="btn-row">
          <button type="submit" className="btn btn-primary" disabled={envoi}>
            Tester l’éligibilité
          </button>
          {resultats && (
            <button type="button" className="btn btn-soft" disabled={envoi} onClick={ajouter}>
              Ajouter au portefeuille
            </button>
          )}
        </div>
      </form>

      {resultats && <Eligibilite resultats={resultats} />}
    </>
  )
}
