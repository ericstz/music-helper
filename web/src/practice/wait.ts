// Wait mode (story F3): playback stops at each chord change until the right chord is played.
// A pure step function, driven by a timer in useWait.ts.

import { parseLabel } from '../music/chords'

/** Stop this long before the change, so the new chord starts on time when playback resumes. */
export const LEAD_S = 0.04
const JUMP_S = 0.6 // a position change bigger than this between two looks is a seek / loop

/** Beats where the chord changes to a real chord (N.C. is never waited for). */
export function changeBeats(shown: string[]): number[] {
  const out: number[] = []
  for (let i = 0; i < shown.length; i++) {
    if ((i === 0 || shown[i] !== shown[i - 1]) && parseLabel(shown[i])) out.push(i)
  }
  return out
}

export interface WaitState {
  /** the last change beat passed or played (-1: none) */
  cleared: number
  /** the change beat playback stopped for, or null */
  waiting: number | null
  lastT: number
}

export interface WaitInput {
  t: number // player position, s
  playing: boolean
  beats: number[]
  changes: number[]
  /** is the chord of beat b held right now (Score's "good" rule) */
  holds: (beat: number) => boolean
}

export type WaitAction = 'none' | 'pause' | 'resume'

export function startWait(t: number, beats: number[], changes: number[]): WaitState {
  return { cleared: lastPassed(t, beats, changes), waiting: null, lastT: t }
}

function lastPassed(t: number, beats: number[], changes: number[]): number {
  let cleared = -1
  for (const b of changes) if (beats[b] - LEAD_S < t - 0.001) cleared = b
  return cleared
}

export function waitStep(s: WaitState, input: WaitInput): { state: WaitState; action: WaitAction } {
  const { t, playing, beats, changes, holds } = input
  if (s.waiting !== null) {
    if (holds(s.waiting)) return { state: { cleared: s.waiting, waiting: null, lastT: t }, action: 'resume' }
    if (playing) return { state: { cleared: s.waiting, waiting: null, lastT: t }, action: 'none' } // Play: skip it
    return { state: { ...s, lastT: t }, action: 'none' }
  }
  if (!playing) return { state: { ...s, lastT: t }, action: 'none' }
  let cleared = s.cleared
  if (Math.abs(t - s.lastT) > JUMP_S) cleared = lastPassed(t, beats, changes) // seek or loop
  const next = changes.find((b) => b > cleared)
  if (next !== undefined && t >= beats[next] - LEAD_S) {
    if (holds(next)) return { state: { cleared: next, waiting: null, lastT: t }, action: 'none' }
    return { state: { cleared, waiting: next, lastT: t }, action: 'pause' }
  }
  return { state: { cleared, waiting: null, lastT: t }, action: 'none' }
}
