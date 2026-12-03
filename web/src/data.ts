// Données fictives du MVP Leypilot (clients et textes inventés pour la démo).

export type Stage = 'proposee' | 'votee' | 'publiee' | 'appliquee'
export type Priority = 'urgent' | 'suivre' | 'sous-seuil'
export type Dispositif = 'CIR' | 'CII' | 'JEI' | 'CIC'

export const STAGES: { id: Stage; label: string }[] = [
  { id: 'proposee', label: 'Proposée' },
  { id: 'votee', label: 'Votée' },
  { id: 'publiee', label: 'Publiée' },
  { id: 'appliquee', label: 'Appliquée' },
]

export const DISPOSITIF_LABEL: Record<Dispositif, string> = {
  CIR: 'Crédit d’impôt recherche',
  CII: 'Crédit d’impôt innovation',
  JEI: 'Jeune entreprise innovante',
  CIC: 'Crédit d’impôt collection',
}

export const consultant = { name: 'Sarah Benali', initials: 'SB', role: 'Consultante' }

export const thresholds = { amount: 20000, weeks: 8 }

export interface Measure {
  id: string
  title: string
  short: string
  source: string
  ref: string
  stage: Stage
  dispositif: Dispositif
  clients: number
  detected: string
  impact: number | null // somme des impacts chiffrés, négatif = perte
  validated: boolean
  effective?: string
}

export const measures: Measure[] = [
  {
    id: 'cii-2027',
    title: 'Taux du crédit d’impôt innovation ramené de 30 % à 20 %',
    short: 'PLF 2027, article 12',
    source: 'Assemblée nationale',
    ref: 'Projet de loi n° 1680',
    stage: 'votee',
    dispositif: 'CII',
    clients: 4,
    detected: '27 nov.',
    impact: -96000,
    validated: true,
    effective: '1er janvier 2027',
  },
  {
    id: 'cir-sous-traitance',
    title: 'Plafonnement des dépenses de sous-traitance du CIR',
    short: 'Proposition de loi',
    source: 'Sénat',
    ref: 'Texte n° 214',
    stage: 'proposee',
    dispositif: 'CIR',
    clients: 6,
    detected: '26 nov.',
    impact: null,
    validated: false,
  },
  {
    id: 'jeunes-docteurs',
    title: 'Nouvelles conditions pour l’embauche de jeunes docteurs',
    short: 'Décret',
    source: 'Journal officiel',
    ref: 'Décret n° 2026-1144',
    stage: 'publiee',
    dispositif: 'CIR',
    clients: 2,
    detected: '22 nov.',
    impact: 14000,
    validated: false,
    effective: '1er mars 2027',
  },
  {
    id: 'jei-doctrine',
    title: 'Mise à jour de la doctrine JEI sur le seuil de dépenses',
    short: 'Doctrine fiscale',
    source: 'BOFiP-Impôts',
    ref: 'BOI-BIC-CHAMP-80-20',
    stage: 'appliquee',
    dispositif: 'JEI',
    clients: 1,
    detected: '18 nov.',
    impact: -8000,
    validated: true,
  },
  {
    id: 'cic-amendement',
    title: 'Extension du crédit d’impôt collection aux métiers d’art',
    short: 'Amendement',
    source: 'Sénat',
    ref: 'Amendement n° 3-112',
    stage: 'proposee',
    dispositif: 'CIC',
    clients: 3,
    detected: '15 nov.',
    impact: null,
    validated: false,
  },
]

export interface Client {
  id: string
  name: string
  sector: string
  city: string
  initials: string
  dispositifs: Dispositif[]
  activeMeasures: number
  atStake: number // perte potentielle en €
  weeks: number | null
  priority: Priority
  tag?: string
}

export const clients: Client[] = [
  { id: 'nova', name: 'Nova Composites', sector: 'Matériaux composites', city: 'Lyon', initials: 'NC', dispositifs: ['CII', 'CIR'], activeMeasures: 3, atStake: 40000, weeks: 6, priority: 'urgent', tag: 'Client B' },
  { id: 'biosynth', name: 'BioSynth Lab', sector: 'Biotechnologies', city: 'Grenoble', initials: 'BL', dispositifs: ['CII', 'JEI'], activeMeasures: 2, atStake: 28000, weeks: 6, priority: 'urgent' },
  { id: 'optimum', name: 'Optimum Robotics', sector: 'Robotique', city: 'Nantes', initials: 'OR', dispositifs: ['CII', 'CIR'], activeMeasures: 2, atStake: 18000, weeks: 6, priority: 'suivre' },
  { id: 'atelier-rhone', name: 'Atelier Mécanique du Rhône', sector: 'Mécanique de précision', city: 'Vienne', initials: 'AR', dispositifs: ['CIR'], activeMeasures: 1, atStake: 22000, weeks: 14, priority: 'urgent' },
  { id: 'verdi', name: 'Verdi Agro', sector: 'Agroalimentaire', city: 'Rennes', initials: 'VA', dispositifs: ['CII'], activeMeasures: 1, atStake: 10000, weeks: 6, priority: 'sous-seuil' },
  { id: 'maison-lune', name: 'Maison Lune', sector: 'Mode et textile', city: 'Paris', initials: 'ML', dispositifs: ['CIC'], activeMeasures: 1, atStake: 0, weeks: null, priority: 'suivre' },
  { id: 'celtix', name: 'Celtix Énergie', sector: 'Énergie', city: 'Brest', initials: 'CE', dispositifs: ['CIR', 'JEI'], activeMeasures: 1, atStake: 8000, weeks: 3, priority: 'sous-seuil' },
]

export interface Alert {
  id: string
  clientId: string
  measureId: string
  priority: Priority
  title: string
  detail: string
  amount: number | null
  weeks: number | null
  status: 'urgentes' | 'a-traiter' | 'traitees'
}

export const alerts: Alert[] = [
  { id: 'a1', clientId: 'nova', measureId: 'cii-2027', priority: 'urgent', title: 'Le crédit innovation de Nova Composites baisse de 40 000 €', detail: 'Le texte est voté. Les dépenses engagées à partir du 1er janvier 2027 seront calculées au taux de 20 %.', amount: -40000, weeks: 6, status: 'urgentes' },
  { id: 'a2', clientId: 'biosynth', measureId: 'cii-2027', priority: 'urgent', title: 'BioSynth Lab perd 28 000 € de crédit innovation', detail: 'Même mesure que Nova Composites. 280 000 € de dépenses prévues sur 2027.', amount: -28000, weeks: 6, status: 'urgentes' },
  { id: 'a3', clientId: 'atelier-rhone', measureId: 'cir-sous-traitance', priority: 'urgent', title: 'La sous-traitance de l’Atelier Mécanique du Rhône pourrait être plafonnée', detail: 'Proposition de loi déposée au Sénat. Estimation provisoire : 22 000 € au-dessus du plafond envisagé.', amount: -22000, weeks: 14, status: 'urgentes' },
  { id: 'a4', clientId: 'optimum', measureId: 'cii-2027', priority: 'suivre', title: 'Optimum Robotics : 18 000 € en jeu sur le crédit innovation', detail: 'Sous votre seuil de montant, mais l’échéance est proche.', amount: -18000, weeks: 6, status: 'a-traiter' },
  { id: 'a5', clientId: 'maison-lune', measureId: 'cic-amendement', priority: 'suivre', title: 'Nouvel amendement sur le crédit d’impôt collection', detail: 'Texte seulement déposé : rien à faire pour l’instant, Leypilot suit son parcours.', amount: null, weeks: null, status: 'a-traiter' },
  { id: 'a6', clientId: 'celtix', measureId: 'jei-doctrine', priority: 'sous-seuil', title: 'Doctrine JEI mise à jour pour Celtix Énergie', detail: 'Effet estimé de 8 000 €, déjà en vigueur.', amount: -8000, weeks: 3, status: 'a-traiter' },
  { id: 'a7', clientId: 'verdi', measureId: 'cii-2027', priority: 'sous-seuil', title: 'Verdi Agro : 10 000 € en jeu sur le crédit innovation', detail: 'Sous vos deux seuils.', amount: -10000, weeks: 6, status: 'a-traiter' },
]

export const monthlyAtStake = [
  { m: 'déc.', v: 12 }, { m: 'janv.', v: 18 }, { m: 'févr.', v: 16 }, { m: 'mars', v: 34 },
  { m: 'avr.', v: 41 }, { m: 'mai', v: 29 }, { m: 'juin', v: 22 }, { m: 'juil.', v: 38 },
  { m: 'août', v: 47 }, { m: 'sept.', v: 92 }, { m: 'oct.', v: 118 }, { m: 'nov.', v: 186 },
]

export const sources = ['Journal officiel', 'Assemblée nationale', 'Sénat', 'BOFiP-Impôts', 'Légifrance']

export const history = [
  { date: '30 nov.', time: '09:12', kind: 'alerte', text: 'Alerte urgente envoyée : Nova Composites, crédit innovation', who: 'Leypilot' },
  { date: '29 nov.', time: '17:40', kind: 'validation', text: 'Règle de calcul « taux CII 2027 » validée', who: 'Sarah Benali' },
  { date: '29 nov.', time: '11:05', kind: 'retour', text: 'Alerte BioSynth Lab jugée utile', who: 'Sarah Benali' },
  { date: '27 nov.', time: '18:22', kind: 'etape', text: 'PLF 2027, article 12 : texte voté en première lecture', who: 'Leypilot' },
  { date: '26 nov.', time: '08:47', kind: 'detection', text: 'Nouveau texte détecté au Sénat : sous-traitance du CIR', who: 'Leypilot' },
  { date: '22 nov.', time: '07:30', kind: 'detection', text: 'Décret jeunes docteurs publié au Journal officiel', who: 'Leypilot' },
  { date: '18 nov.', time: '14:16', kind: 'action', text: 'Rendez-vous planifié avec Celtix Énergie', who: 'Sarah Benali' },
]

export const euro = (n: number, signed = false) => {
  const s = new Intl.NumberFormat('fr-FR', { maximumFractionDigits: 0 }).format(Math.abs(n)) + ' €'
  if (!signed) return s
  return (n < 0 ? '−' : n > 0 ? '+' : '') + s
}

export const clientById = (id: string) => clients.find((c) => c.id === id)!
export const measureById = (id: string) => measures.find((m) => m.id === id)
