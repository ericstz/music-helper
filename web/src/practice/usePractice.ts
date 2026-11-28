// Play-along scoring in the song view (story F1): MIDI events -> held notes in song time ->
// a grade per beat, given as playback leaves the beat.
import { useEffect, useRef, useState, type RefObject } from 'react'
import { beatIndexAt } from '../music/grid'
import { useMidi, type MidiEvent, type MidiState } from '../midi/useMidi'
import type { PlayerHandle } from '../player/types'
import { eventSongTime, gradeBeat, HeldTimeline, summarize, type Grade, type PassSummary } from './score'

interface Args {
  enabled: boolean
  player: RefObject<PlayerHandle | null>
  beats: number[]
  /** chord label per beat as shown (Transpose applied, Simplify if on; no capo: this is piano) */
  shown: string[]
  /** the same before Simplify */
  full: string[]
  rate: number
}

export interface Practice {
  midi: MidiState
  grades: (Grade | null)[]
  summary: PassSummary
}

const TICK_MS = 50

export function usePractice({ enabled, player, beats, shown, full, rate }: Args): Practice {
  const timeline = useRef(new HeldTimeline())
  const held = useRef<number[]>([])
  // grades belong to the chords they were scored against: Transpose / Simplify start a new pass
  const [scored, setScored] = useState<{ against: string[]; grades: (Grade | null)[] }>({
    against: [],
    grades: [],
  })

  const midi = useMidi({
    enabled,
    onEvent: (event: MidiEvent, ageMs: number) => {
      held.current = event.held
      const p = player.current
      if (p) timeline.current.push(eventSongTime(p.getTime(), ageMs, rate), event.held)
    },
  })

  useEffect(() => {
    if (!enabled) return
    let last = -2
    const tick = () => {
      const p = player.current
      if (!p) return
      const t = p.getTime()
      const beat = beatIndexAt(beats, t)
      const prev = last
      last = beat
      if (prev === -2 || beat === prev) {
        if (prev === -2) timeline.current.restart(t, held.current)
        return
      }
      if (beat === prev + 1 || beat === prev + 2) {
        const done: [number, Grade | null][] = []
        for (let i = Math.max(prev, 0); i < beat; i++) {
          done.push([i, gradeBeat([...timeline.current.entries], beats, i, shown, full)])
        }
        timeline.current.prune(beats[Math.max(beat - 1, 0)])
        setScored((s) => {
          const grades = s.against === shown ? [...s.grades] : []
          for (const [i, g] of done) grades[i] = g
          return { against: shown, grades }
        })
      } else {
        timeline.current.restart(t, held.current) // seek or loop: start over from here
      }
    }
    const timer = window.setInterval(tick, TICK_MS)
    return () => window.clearInterval(timer)
  }, [enabled, player, beats, shown, full])

  const grades = enabled && scored.against === shown ? scored.grades : []
  return { midi, grades, summary: summarize(grades) }
}
