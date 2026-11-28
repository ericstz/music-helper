import { useEffect, useImperativeHandle, useRef, type Ref } from 'react'
import { nearestRate } from '../music/practice'
import type { PlayerHandle } from './types'

// Minimal typing of the YouTube IFrame Player API (https://developers.google.com/youtube/iframe_api_reference)
interface YTPlayer {
  getCurrentTime(): number
  getPlayerState(): number
  playVideo(): void
  pauseVideo(): void
  seekTo(seconds: number, allowSeekAhead: boolean): void
  setPlaybackRate(rate: number): void
  getAvailablePlaybackRates(): number[]
  destroy(): void
}
interface YTNamespace {
  Player: new (
    el: HTMLElement,
    options: {
      videoId: string
      width?: string
      height?: string
      playerVars?: Record<string, string | number>
      events?: {
        onReady?: () => void
        onStateChange?: (e: { data: number }) => void
        onError?: (e: { data: number }) => void
      }
    },
  ) => YTPlayer
}
declare global {
  interface Window {
    YT?: YTNamespace
    onYouTubeIframeAPIReady?: () => void
  }
}

let apiPromise: Promise<YTNamespace> | null = null

function loadApi(): Promise<YTNamespace> {
  if (window.YT?.Player) return Promise.resolve(window.YT)
  apiPromise ??= new Promise((resolve, reject) => {
    window.onYouTubeIframeAPIReady = () => (window.YT ? resolve(window.YT) : reject(new Error('YouTube API missing')))
    const s = document.createElement('script')
    s.src = 'https://www.youtube.com/iframe_api'
    s.onerror = () => reject(new Error('Could not load the YouTube player'))
    document.head.appendChild(s)
  })
  return apiPromise
}

const PLAYING = 1

interface Props {
  videoId: string
  /** position to start from (seconds), e.g. when switching from audio */
  startAt?: number
  /** wanted playback rate; YouTube snaps it to one of its speeds */
  rate?: number
  /** the rate really used, and the rates this video offers */
  onRate?: (rate: number, available: number[]) => void
  ref: Ref<PlayerHandle>
  onPlayingChange: (playing: boolean) => void
  /** Embedding refused (codes 101/150), network error, ...: the page falls back to audio. */
  onUnavailable: (reason: string) => void
}

/** The YouTube video, synced with the grid through the IFrame API. */
export function YouTubePlayer({ videoId, startAt = 0, rate = 1, onRate, ref, onPlayingChange, onUnavailable }: Props) {
  const host = useRef<HTMLDivElement>(null)
  const player = useRef<YTPlayer | null>(null)
  const ready = useRef(false)
  const wanted = useRef({ rate, onRate })
  // reads refs only: safe to call from the player's onReady closure
  const applyRate = () => {
    const p = player.current
    if (!ready.current || !p) return
    const available = p.getAvailablePlaybackRates()
    const r = nearestRate(wanted.current.rate, available)
    p.setPlaybackRate(r)
    wanted.current.onRate?.(r, available)
  }
  useEffect(() => {
    wanted.current = { rate, onRate }
    applyRate()
  }, [rate, onRate])

  useEffect(() => {
    let cancelled = false
    loadApi()
      .then((YT) => {
        if (cancelled || !host.current) return
        const el = document.createElement('div')
        host.current.appendChild(el)
        player.current = new YT.Player(el, {
          videoId,
          width: '100%',
          height: '100%',
          playerVars: { playsinline: 1, rel: 0, modestbranding: 1, origin: window.location.origin },
          events: {
            onReady: () => {
              ready.current = true
              if (startAt > 0) player.current?.seekTo(startAt, true)
              applyRate()
            },
            onStateChange: (e) => onPlayingChange(e.data === PLAYING),
            onError: (e) =>
              onUnavailable(e.data === 101 || e.data === 150 ? 'This video cannot be embedded' : `YouTube error ${e.data}`),
          },
        })
      })
      .catch((e: Error) => !cancelled && onUnavailable(e.message))
    return () => {
      cancelled = true
      player.current?.destroy()
      player.current = null
      ready.current = false
    }
    // callbacks are stable enough for the player's lifetime; recreate only for a new video
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [videoId])

  useImperativeHandle(ref, () => ({
    getTime: () => (ready.current ? (player.current?.getCurrentTime() ?? 0) : 0),
    isPlaying: () => ready.current && player.current?.getPlayerState() === PLAYING,
    play: () => ready.current && player.current?.playVideo(),
    pause: () => ready.current && player.current?.pauseVideo(),
    seek: (t) => ready.current && player.current?.seekTo(Math.max(0, t), true),
  }))

  return <div ref={host} className="aspect-video w-full overflow-hidden rounded-xl bg-black [&>iframe]:size-full" />
}
