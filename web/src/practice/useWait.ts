// Wait mode in the song view (story F3): stops before each chord change until the JUNO plays it.
import { useEffect, useRef, useState, type RefObject } from 'react'
import type { PlayerHandle } from '../player/types'
import { gradeChord } from './score'
import { changeBeats, LEAD_S, startWait, waitStep, type WaitState } from './wait'

const TICK_MS = 20

interface Args {
  enabled: boolean
  player: RefObject<PlayerHandle | null>
  beats: number[]
  shown: string[] // as Score: piano, Transpose applied, Simplify if on
  full: string[]
  held: number[] // MIDI notes sounding now
}

/** The beat playback is waiting at, or null. */
export function useWait({ enabled, player, beats, shown, full, held }: Args): number | null {
  const [waiting, setWaiting] = useState<number | null>(null)
  const heldRef = useRef(held)
  const args = useRef({ beats, shown, full })
  useEffect(() => {
    heldRef.current = held
  }, [held])
  useEffect(() => {
    args.current = { beats, shown, full }
  }, [beats, shown, full])

  useEffect(() => {
    if (!enabled) return
    let state: WaitState | null = null
    const timer = window.setInterval(() => {
      const p = player.current
      if (!p) return
      const { beats, shown, full } = args.current
      const changes = changeBeats(shown)
      const t = p.getTime()
      state ??= startWait(t, beats, changes)
      const pcs = new Set(heldRef.current.map((n) => n % 12))
      const before = state.waiting
      const { state: next, action } = waitStep(state, {
        t,
        playing: p.isPlaying(),
        beats,
        changes,
        holds: (b) => gradeChord(pcs, shown[b], full[b]) === 'good',
      })
      state = next
      if (action === 'pause') {
        p.pause()
        p.seek(Math.max(0, beats[next.waiting!] - LEAD_S))
      } else if (action === 'resume') {
        p.play()
      }
      if (next.waiting !== before) setWaiting(next.waiting)
    }, TICK_MS)
    return () => {
      window.clearInterval(timer)
      setWaiting(null)
    }
  }, [enabled, player])

  return enabled ? waiting : null
}
