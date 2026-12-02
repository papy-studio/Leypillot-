// Abonnement de cet appareil aux notifications Web Push (alertes urgentes).
import { api } from './api'

export type EtatPush = 'indisponible' | 'refuse' | 'inactif' | 'actif'

function cleEnOctets(base64: string): Uint8Array<ArrayBuffer> {
  const complet = (base64 + '='.repeat((4 - (base64.length % 4)) % 4)).replace(/-/g, '+').replace(/_/g, '/')
  const brut = atob(complet)
  const octets = new Uint8Array(new ArrayBuffer(brut.length))
  for (let i = 0; i < brut.length; i++) octets[i] = brut.charCodeAt(i)
  return octets
}

function pris_en_charge() {
  return 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window
}

export async function etatPush(): Promise<EtatPush> {
  if (!pris_en_charge()) return 'indisponible'
  if (Notification.permission === 'denied') return 'refuse'
  const enregistrement = await navigator.serviceWorker.getRegistration()
  const abonnement = await enregistrement?.pushManager.getSubscription()
  return abonnement ? 'actif' : 'inactif'
}

export async function activerPush(): Promise<EtatPush> {
  if (!pris_en_charge()) return 'indisponible'
  const permission = await Notification.requestPermission()
  if (permission !== 'granted') return 'refuse'
  const { cle } = await api.clePush()
  const enregistrement = await navigator.serviceWorker.ready
  const abonnement =
    (await enregistrement.pushManager.getSubscription()) ??
    (await enregistrement.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: cleEnOctets(cle) }))
  await api.abonnerPush(abonnement.toJSON())
  return 'actif'
}

export async function desactiverPush(): Promise<EtatPush> {
  if (!pris_en_charge()) return 'indisponible'
  const enregistrement = await navigator.serviceWorker.getRegistration()
  const abonnement = await enregistrement?.pushManager.getSubscription()
  if (abonnement) {
    await api.desabonnerPush(abonnement.endpoint)
    await abonnement.unsubscribe()
  }
  return 'inactif'
}
