// Play-along scoring in the song view (story F1): MIDI events -> held notes in song time ->
// a grade per beat, given as playback leaves the beat.
import { useEffect, useRef, useState, type RefObject } from 'react'
import { beatIndexAt } from '../music/grid'
import { useMidi, type MidiEvent, type MidiState } from '../midi/useMidi'
import type { PlayerHandle } from '../player/types'
import { eventSongTime, gradeBeat, HeldTimeline, summarize, type Grade, type PassSummary } from './score'

interface Args {
  enabled: boolean
  /** keep the keyboard connected even when scoring is off (wait mode needs the notes held) */
  connect?: boolean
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
  /** grade up to the current position now (before a programmatic jump, e.g. the A-B loop) and
   * return all grades of this pass */
  flush: () => (Grade | null)[]
}

const TICK_MS = 50

interface Scored {
  against: string[] // the chords they were scored against: Transpose / Simplify start a new pass
  grades: (Grade | null)[]
}

export function usePractice({ enabled, connect = false, player, beats, shown, full, rate }: Args): Practice {
  const timeline = useRef(new HeldTimeline())
  const held = useRef<number[]>([])
  const lastBeat = useRef(-2) // -2: not started
  const args = useRef({ beats, shown, full })
  const scoredRef = useRef<Scored>({ against: [], grades: [] })
  const [scored, setScored] = useState<Scored>({ against: [], grades: [] })

  useEffect(() => {
    args.current = { beats, shown, full }
  }, [beats, shown, full])

  const midi = useMidi({
    enabled: enabled || connect,
    onEvent: (event: MidiEvent, ageMs: number) => {
      held.current = event.held
      const p = player.current
      if (p) timeline.current.push(eventSongTime(p.getTime(), ageMs, rate), event.held)
    },
  })

  /** Grade the beats left since the last look; a jump (seek, loop) restarts the timeline. */
  const step = (): (Grade | null)[] => {
    const { beats, shown, full } = args.current
    if (scoredRef.current.against !== shown) scoredRef.current = { against: shown, grades: [] }
    const p = player.current
    if (!p) return scoredRef.current.grades
    const t = p.getTime()
    const beat = beatIndexAt(beats, t)
    const prev = lastBeat.current
    lastBeat.current = beat
    if (prev === -2 || beat === prev) {
      if (prev === -2) timeline.current.restart(t, held.current)
      return scoredRef.current.grades
    }
    if (beat === prev + 1 || beat === prev + 2) {
      const grades = [...scoredRef.current.grades]
      for (let i = Math.max(prev, 0); i < beat; i++) {
        grades[i] = gradeBeat([...timeline.current.entries], beats, i, shown, full)
      }
      timeline.current.prune(beats[Math.max(beat - 1, 0)])
      scoredRef.current = { against: shown, grades }
      setScored(scoredRef.current)
    } else {
      timeline.current.restart(t, held.current)
    }
    return scoredRef.current.grades
  }

  /** Grade the beat in progress as if it were over (playback is about to jump away from it). */
  const flush = (): (Grade | null)[] => {
    step()
    const { beats, shown, full } = args.current
    const beat = lastBeat.current
    if (beat >= 0) {
      const grades = [...scoredRef.current.grades]
      grades[beat] = gradeBeat([...timeline.current.entries], beats, beat, shown, full)
      scoredRef.current = { against: shown, grades }
      setScored(scoredRef.current)
    }
    return scoredRef.current.grades
  }

  useEffect(() => {
    if (!enabled) return
    lastBeat.current = -2
    const timer = window.setInterval(() => step(), TICK_MS)
    return () => window.clearInterval(timer)
    // step reads everything through refs
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [enabled])

  const grades = enabled && scored.against === shown ? scored.grades : []
  return { midi, grades, summary: summarize(grades), flush }
}
