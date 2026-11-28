// Hash routing (#/, #/song/<id>, #/play, #/share?...): no server-side fallback needed, works from the PWA.
import { useSyncExternalStore } from 'react'

export type Route =
  | { name: 'library' }
  | { name: 'song'; id: string }
  /** free play: the chord held on the keyboard */
  | { name: 'play' }
  /** what another app shared (Android Share -> /share on the server -> here) */
  | { name: 'share'; text: string }

export function parseHash(hash: string): Route {
  const song = /^#\/song\/(.+)$/.exec(hash)
  if (song) return { name: 'song', id: decodeURIComponent(song[1]) }
  if (hash === '#/play') return { name: 'play' }
  const share = /^#\/share(?:\?(.*))?$/.exec(hash)
  if (share) {
    const q = new URLSearchParams(share[1] ?? '')
    // YouTube puts the link in `text`, other apps in `url`: keep everything, the server finds it
    const text = ['title', 'text', 'url'].map((k) => q.get(k) ?? '').filter(Boolean).join(' ')
    return { name: 'share', text }
  }
  return { name: 'library' }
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
  play: () => {
    window.location.hash = '#/play'
  },
  song: (id: string, { replace = false } = {}) => {
    const hash = `#/song/${encodeURIComponent(id)}`
    // replace: Back from the song returns to the library, not to the share page
    if (replace) window.location.replace(hash)
    else window.location.hash = hash
  },
}
