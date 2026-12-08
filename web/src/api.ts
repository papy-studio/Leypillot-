// Accès à l'API FastAPI (leypilot/api). Le jeton du consultant est gardé dans le navigateur.

export type Decision = 'accepter' | 'reporter' | 'rejeter'

export interface Profil {
  id: number
  email: string
  nom: string
  role: 'consultant'
}

export interface LigneJournal {
  id: number
  action_id: number | null
  action_libelle: string
  contexte: Record<string, string | number | null>
  decision: Decision
  motif: string | null
  reporter_au: string | null
  decide_le: string
}

export interface NouvelleDecision {
  action_id?: number | null
  action_libelle: string
  contexte?: Record<string, string | number | null>
  decision: Decision
  motif?: string | null
  reporter_au?: string | null
}

export interface ResumeApi {
  texte: string
  citation: string
  a_verifier: boolean
  cree_le: string
}

export interface MesureApi {
  id: number
  dispositif: string
  article_vise: string
  parametre: string
  statut: 'proposee' | 'votee' | 'publiee' | 'appliquee' | 'abandonnee'
  date_entree_vigueur: string | null
  nature_date: 'certaine' | 'estimee' | null
  a_revoir: boolean
  resume: ResumeApi | null
}

export interface MesureApiDetail extends MesureApi {
  dossier_legislatif: string | null
  numeros_amendement: string[]
  nor: string | null
  eli: string | null
  date_publication: string | null
  clause_entree_vigueur: string | null
  etapes: { de_statut: string | null; vers_statut: string; evenement: string; date_evenement: string }[]
}

export interface EtatSource {
  source: string
  dernier_passage: string | null
  statut: string | null
  message: string | null
  nb_manquants: number | null
  alerte: string | null
}

// Portefeuille du consultant (leypilot/api/routes_portefeuille.py), au format de data.ts.
export interface PortefeuilleApi {
  thresholds: { amount: number; weeks: number }
  clients: ClientApi[]
  measures: MesureVueApi[]
  alerts: AlerteVueApi[]
}

export interface ClientApi {
  id: string
  name: string
  sector: string
  city: string
  initials: string
  dispositifs: string[]
  activeMeasures: number
  atStake: number
  weeks: number | null
  priority: 'urgent' | 'suivre' | 'sous-seuil'
  tag: string | null
  profilComplet: boolean
}

export interface MesureVueApi {
  id: string
  title: string
  short: string
  source: string
  ref: string
  stage: 'proposee' | 'votee' | 'publiee' | 'appliquee'
  dispositif: string
  clients: number
  detected: string
  impact: number | null
  validated: boolean
  effective: string | null
  resume: string | null
}

export interface AlerteVueApi {
  id: string
  clientId: string | null
  clientName: string | null
  measureId: string
  priority: 'urgent' | 'suivre' | 'sous-seuil'
  title: string
  detail: string
  amount: number | null
  weeks: number | null
  status: 'urgentes' | 'a-traiter' | 'traitees'
  nbClients: number
}

export interface EtapeCalcul {
  libelle: string
  valeur: string
  source: string
}

export interface ImpactApi {
  measureId: string
  title: string
  short: string
  stage: MesureVueApi['stage']
  dispositif: string
  parametre: string
  ancienneValeur: string | null
  nouvelleValeur: string | null
  effective: string | null
  aideActuelle: number | null
  aideReforme: number | null
  ecart: number | null
  statut: string
  motif: string | null
  provisoire: boolean
  champsManquants: string[]
  traceActuelle: EtapeCalcul[]
  traceReforme: EtapeCalcul[]
  calculeLe: string | null
}

export interface ActionApi {
  id: number
  type: string
  libelle: string
  texte: string
  score: number
  echeance: string | null
  measureId: string
  aTraiter: boolean
}

export interface ConditionApi {
  libelle: string
  etat: 'oui' | 'non' | 'inconnu'
  detail: string
  reference: string
}

export interface EligibiliteApi {
  dispositif: 'CIR' | 'CII' | 'JEI'
  nom: string
  statut: 'eligible' | 'non_eligible' | 'a_verifier'
  conditions: ConditionApi[]
  a_confirmer: string[]
  estimation: number | null
  estimation_libelle: string | null
  voie: string | null
}

// Profil saisi par le consultant (bouton « Ajouter un client ») ; null = non renseigné.
export interface ProfilSaisi {
  effectif: number | null
  chiffre_affaires: number | null
  total_bilan: number | null
  date_creation: string | null
  cloture_exercice: string
  regime_reel: boolean | null
  depenses_recherche: number | null
  depenses_innovation: number | null
  charges_deductibles: number | null
  capital_personnes_physiques: boolean | null
  creation_nouvelle: boolean | null
  dirigee_par_chercheurs: boolean | null
}

export interface NouveauClient extends ProfilSaisi {
  raison_sociale: string
  siren: string | null
  secteur_naf: string | null
  aide_jei: number | null
}

export interface FicheClientApi {
  client: ClientApi
  impacts: ImpactApi[]
  actions: ActionApi[]
  eligibilite: { teste_le: string; resultats: EligibiliteApi[] } | null
}

export type MotifPasUtile = 'deja_connu' | 'client_non_concerne' | 'montant_trop_faible' | 'trop_tot' | 'information_erronee' | 'autre'

export class ErreurApi extends Error {
  readonly statut: number

  constructor(statut: number, message: string) {
    super(message)
    this.statut = statut
  }
}

const CLE_JETON = 'leypilot.jeton'

export function lireJeton(): string | null {
  try {
    return localStorage.getItem(CLE_JETON)
  } catch {
    return null
  }
}

export function garderJeton(jeton: string | null) {
  try {
    if (jeton) localStorage.setItem(CLE_JETON, jeton)
    else localStorage.removeItem(CLE_JETON)
  } catch {
    // stockage indisponible (navigation privée) : la session dure le temps de l'onglet
  }
}

async function requete<T>(chemin: string, options: RequestInit = {}): Promise<T> {
  const jeton = lireJeton()
  let reponse: Response
  try {
    reponse = await fetch(`/api${chemin}`, {
      ...options,
      headers: {
        ...(options.body ? { 'Content-Type': 'application/json' } : {}),
        ...(jeton ? { Authorization: `Bearer ${jeton}` } : {}),
        ...options.headers,
      },
    })
  } catch {
    throw new ErreurApi(0, 'Serveur Leypilot injoignable.')
  }
  if (!reponse.ok) {
    let message = `Erreur ${reponse.status}`
    try {
      const corps = await reponse.json()
      if (typeof corps.detail === 'string') message = corps.detail
      else if (Array.isArray(corps.detail) && corps.detail[0]?.msg) message = String(corps.detail[0].msg).replace(/^Value error, /, '')
    } catch {
      // corps non JSON
    }
    throw new ErreurApi(reponse.status, message)
  }
  return reponse.status === 204 ? (undefined as T) : ((await reponse.json()) as T)
}

export const api = {
  connexion: (email: string, mot_de_passe: string) =>
    requete<{ jeton: string; expire_dans_secondes: number; consultant: Profil }>('/auth/connexion', {
      method: 'POST',
      body: JSON.stringify({ email, mot_de_passe }),
    }),
  moi: () => requete<Profil>('/moi'),
  mesures: () => requete<MesureApi[]>('/mesures'),
  mesure: (id: number) => requete<MesureApiDetail>(`/mesures/${id}`),
  motifs: () => requete<Record<'reporter' | 'rejeter', string[]>>('/decisions/motifs'),
  decider: (decision: NouvelleDecision) => requete<LigneJournal>('/decisions', { method: 'POST', body: JSON.stringify(decision) }),
  journal: () => requete<LigneJournal[]>('/journal'),
  clePush: () => requete<{ cle: string }>('/push/cle-publique'),
  abonnerPush: (abonnement: PushSubscriptionJSON) => requete<void>('/push/abonnements', { method: 'POST', body: JSON.stringify(abonnement) }),
  desabonnerPush: (endpoint: string) => requete<void>('/push/desabonnement', { method: 'POST', body: JSON.stringify({ endpoint }) }),
  supervision: () => requete<EtatSource[]>('/supervision/collecte'),
  portefeuille: () => requete<PortefeuilleApi>('/portefeuille'),
  ficheClient: (id: string) => requete<FicheClientApi>(`/portefeuille/clients/${id}`),
  testerEligibilite: (profil: ProfilSaisi) => requete<EligibiliteApi[]>('/portefeuille/eligibilite', { method: 'POST', body: JSON.stringify(profil) }),
  ajouterClient: (client: NouveauClient) =>
    requete<{ id: string; code: string }>('/portefeuille/clients', { method: 'POST', body: JSON.stringify(client) }),
  alerteLue: (id: string) => requete<void>(`/alertes/${id}/lue`, { method: 'POST' }),
  avisAlerte: (id: string, utile: boolean, motif: MotifPasUtile | null = null) =>
    requete<void>(`/alertes/${id}/avis`, { method: 'POST', body: JSON.stringify({ utile, motif }) }),
  actionsAFaire: () => requete<{ id: number; client_id: number; texte: string; echeance: string | null }[]>('/alertes/actions'),
  indicateurs: () => requete<{ part_alertes_utiles: number | null }>('/alertes/indicateurs'),
}
