// Service worker de Leypilot : coque hors ligne et notifications Web Push.
const CACHE_NAME = 'leypilot-shell-v5'
const APP_SHELL = ['/', '/manifest.webmanifest', '/favicon.svg', '/logo-leypilot.svg']

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(CACHE_NAME).then((cache) => cache.addAll(APP_SHELL)))
  self.skipWaiting()
})

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) => Promise.all(keys.filter((key) => key !== CACHE_NAME).map((key) => caches.delete(key)))),
  )
  self.clients.claim()
})

// Réseau d'abord ; le cache ne sert que hors ligne. Les appels à l'API ne sont jamais mis en cache.
self.addEventListener('fetch', (event) => {
  const request = event.request
  const url = new URL(request.url)
  if (request.method !== 'GET' || url.origin !== self.location.origin || url.pathname.startsWith('/api/')) return
  event.respondWith(
    fetch(request)
      .then(async (response) => {
        if (response.ok) {
          const cache = await caches.open(CACHE_NAME)
          await cache.put(request, response.clone())
        }
        return response
      })
      .catch(async () => (await caches.match(request)) || caches.match('/')),
  )
})

// Notification envoyée par l'API (leypilot/api/push.py) : { titre, corps, url, etiquette }.
self.addEventListener('push', (event) => {
  let message = { titre: 'Leypilot', corps: 'Nouvelle alerte', url: '/#/alertes', etiquette: undefined }
  try {
    message = { ...message, ...event.data.json() }
  } catch {
    // charge vide ou illisible : message par défaut
  }
  event.waitUntil(
    self.registration.showNotification(message.titre, {
      body: message.corps,
      icon: '/favicon.svg',
      badge: '/favicon.svg',
      tag: message.etiquette,
      renotify: Boolean(message.etiquette),
      data: { url: message.url },
    }),
  )
})

self.addEventListener('notificationclick', (event) => {
  event.notification.close()
  const cible = new URL(event.notification.data?.url || '/#/alertes', self.location.origin).href
  event.waitUntil(
    self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then((fenetres) => {
      for (const fenetre of fenetres) {
        if (new URL(fenetre.url).origin === self.location.origin) {
          fenetre.navigate(cible)
          return fenetre.focus()
        }
      }
      return self.clients.openWindow(cible)
    }),
  )
})
