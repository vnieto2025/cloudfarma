// Service worker de CloudFarma (09-caja §9.14): la aplicación abre sin internet. Escrito a mano, sin Workbox.
// - Páginas: primero la red; sin red, la copia guardada de la aplicación.
// - Archivos de la aplicación (JS, CSS, fuentes, íconos): la copia guardada y se actualiza por detrás.
// - Nunca guarda la API (/api) ni las fotos: los datos de la caja viven en IndexedDB.
const VERSION = 'cloudfarma-v1'
const BASE = ['/', '/manifest.webmanifest', '/favicon.svg']

self.addEventListener('install', (evento) => {
  evento.waitUntil(caches.open(VERSION).then((cache) => cache.addAll(BASE)).then(() => self.skipWaiting()))
})

self.addEventListener('activate', (evento) => {
  evento.waitUntil(caches.keys()
    .then((llaves) => Promise.all(llaves.filter((k) => k !== VERSION).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()))
})

function guardar(pedido, respuesta) {
  if (respuesta && respuesta.ok && (respuesta.type === 'basic' || respuesta.type === 'cors')) {
    const copia = respuesta.clone()
    caches.open(VERSION).then((cache) => cache.put(pedido, copia))
  }
  return respuesta
}

self.addEventListener('fetch', (evento) => {
  const pedido = evento.request
  if (pedido.method !== 'GET') return
  const url = new URL(pedido.url)
  if (url.pathname.startsWith('/api') || url.pathname.startsWith('/media') || url.protocol.startsWith('ws')) return

  if (pedido.mode === 'navigate') {
    // La aplicación es de una sola página: cualquier ruta (/caja, /c/token…) abre la misma copia de index.html
    evento.respondWith(fetch(pedido).then((r) => guardar('/', r)).catch(() => caches.match('/')))
    return
  }
  evento.respondWith(caches.match(pedido).then((guardada) => {
    const red = fetch(pedido).then((r) => guardar(pedido, r)).catch(() => guardada)
    return guardada || red
  }))
})
