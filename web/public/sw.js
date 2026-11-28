// Music Helper service worker: makes the app installable and lets it open while the PC is off
// (it then shows "PC offline"). Never touches /api (live data, audio with Range) or /share.
//
// - Pages: the network, but only for NAVIGATE_TIMEOUT_MS. Windows Firewall drops connections to a
//   closed port instead of refusing them, so with the PC on and the server stopped a fetch hangs
//   for minutes: give up early and open the cached app.
// - /assets/*: hashed file names (a new build = new names), so the cache can answer first.
// - Everything else (icons, manifest): network, cache as a fallback.
const CACHE = 'mh-shell-v3'
const NAVIGATE_TIMEOUT_MS = 2500

self.addEventListener('install', (event) => {
  self.skipWaiting()
  event.waitUntil(
    (async () => {
      const cache = await caches.open(CACHE)
      const page = await fetch('/', { cache: 'no-cache' })
      const html = await page.clone().text()
      // the build's script and stylesheet, so the very first offline start works
      const assets = [...new Set(html.match(/\/assets\/[^"']+/g) ?? [])]
      await cache.put('/', page)
      await cache.addAll(['/manifest.webmanifest', '/icons/favicon-64.png', ...assets])
    })(),
  )
})

self.addEventListener('activate', (event) => {
  event.waitUntil(
    (async () => {
      for (const key of await caches.keys()) if (key !== CACHE) await caches.delete(key)
      await self.clients.claim()
    })(),
  )
})

async function save(key, response) {
  if (response.ok) await (await caches.open(CACHE)).put(key, response.clone())
  return response
}

function withTimeout(promise, ms) {
  return Promise.race([promise, new Promise((_, reject) => setTimeout(() => reject(new Error('timeout')), ms))])
}

self.addEventListener('fetch', (event) => {
  const request = event.request
  const url = new URL(request.url)
  if (request.method !== 'GET' || url.origin !== self.location.origin) return
  if (url.pathname.startsWith('/api/') || url.pathname === '/share') return

  if (request.mode === 'navigate') {
    // the app is one page with hash routes: "/" is the page to keep for offline starts; other
    // navigations (opening /manifest.webmanifest, /docs...) must not replace it
    const network = fetch(request).then((r) => (url.pathname === '/' ? save('/', r) : r))
    event.waitUntil(network.catch(() => undefined)) // a late answer still refreshes the cache
    event.respondWith(
      withTimeout(network, NAVIGATE_TIMEOUT_MS).catch(async () => (await caches.match('/')) ?? Response.error()),
    )
    return
  }
  if (url.pathname.startsWith('/assets/')) {
    event.respondWith(
      (async () => (await caches.match(request)) ?? save(request, await fetch(request)))(),
    )
    return
  }
  event.respondWith(
    fetch(request)
      .then((r) => save(request, r))
      .catch(async () => (await caches.match(request)) ?? Response.error()),
  )
})
