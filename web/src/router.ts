// Hash routing (#/ and #/song/<id>): no server-side fallback needed, works from the PWA too.
import { useSyncExternalStore } from 'react'

export type Route = { name: 'library' } | { name: 'song'; id: string }

export function parseHash(hash: string): Route {
  const m = /^#\/song\/(.+)$/.exec(hash)
  return m ? { name: 'song', id: decodeURIComponent(m[1]) } : { name: 'library' }
}

const subscribe = (onChange: () => void) => {
  window.addEventListener('hashchange', onChange)
  return () => window.removeEventListener('hashchange', onChange)
}

export function useRoute(): Route {
  const hash = useSyncExternalStore(subscribe, () => window.location.hash)
  return parseHash(hash)
}

export const go = {
  library: () => {
    window.location.hash = '#/'
  },
  song: (id: string) => {
    window.location.hash = `#/song/${encodeURIComponent(id)}`
  },
}
