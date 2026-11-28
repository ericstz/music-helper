// A-B loop over whole bars with an optional speed ramp (story F2).

import type { Bar } from '../music/grid'
import type { Grade } from './score'

export interface Loop {
  firstBar: number
  lastBar: number // inclusive
}

/** The bar a beat belongs to, or -1. */
export function barOfBeat(bars: Bar[], beat: number): number {
  return bars.findIndex((b) => b.cells.includes(beat))
}

/** Bars in either order -> a loop. */
export function loopOf(a: number, b: number): Loop {
  return { firstBar: Math.min(a, b), lastBar: Math.max(a, b) }
}

/** First and last beat index of the loop (beats, not empty pickup slots). */
export function loopBeats(bars: Bar[], loop: Loop): { first: number; last: number } {
  const cells = bars.slice(loop.firstBar, loop.lastBar + 1).flatMap((b) => b.cells.filter((c): c is number => c !== null))
  return { first: Math.min(...cells), last: Math.max(...cells) }
}

/** Where the loop starts and where playback jumps back (song time, s). */
export function loopTimes(bars: Bar[], beats: number[], loop: Loop, duration: number): { start: number; end: number } {
  const { first, last } = loopBeats(bars, loop)
  return { start: beats[first], end: last + 1 < beats.length ? beats[last + 1] : duration }
}

/** A clean pass: every graded beat of the loop is right (N.C. beats are not graded). */
export function isCleanPass(grades: (Grade | null | undefined)[], first: number, last: number): boolean {
  let graded = 0
  for (let i = first; i <= last; i++) {
    const g = grades[i]
    if (g === undefined) return false // a beat that was not played through
    if (g === null) continue
    if (g !== 'good') return false
    graded++
  }
  return graded > 0
}

export const RAMP_STEP = 0.05

/** The next speed after a clean pass: +5% (audio), or the next speed the player offers (YouTube),
 * never above 100%; null when already at 100%. */
export function nextRampSpeed(speed: number, available: readonly number[] | null): number | null {
  if (speed >= 1 - 1e-6) return null
  if (available && available.length) {
    const next = available.find((s) => s > speed + 1e-6 && s <= 1 + 1e-6)
    return next ?? null
  }
  return Math.min(1, Math.round((speed + RAMP_STEP) * 100) / 100)
}
