// Play-along scoring (story F1): what was held during each beat vs the chord shown for it.
//
// Rule (plan section 3, MIDI): the right chord -> good (green); at least 2 of its notes -> close
// (orange); anything else, silence included -> miss (red). Voicing and inversion do not matter:
// pitch classes are compared. A 4-note chord may leave out its fifth (as the server's chord
// naming, midi/chords.py). With Simplify the shown triad is enough, and the notes of the full
// chord (the 7th of a C7) are not counted as wrong.

import { intervalsOf, parseLabel } from '../music/chords'

export type Grade = 'good' | 'close' | 'miss'

/** Notes sounding from `start` (song time, s) until the next segment. */
export interface HeldAt {
  start: number
  pcs: number[] // pitch classes, sustain included
}

function chordPcs(label: string): Set<number> | null {
  const c = parseLabel(label)
  return c ? new Set(intervalsOf(c.quality).map((i) => (c.root + i) % 12)) : null
}

/** Grade one set of pitch classes against the shown chord (`full`: the chord before Simplify). */
export function gradeChord(played: Set<number>, shown: string, full: string = shown): Grade | null {
  const target = chordPcs(shown)
  if (!target) return null // N.C. / unknown: not graded
  const allowed = new Set([...(chordPcs(full) ?? []), ...target])
  const root = parseLabel(shown)!.root
  const fifth = (root + 7) % 12
  const needed = [...target].filter((pc) => !(target.size >= 4 && pc === fifth))
  const hasAll = needed.every((pc) => played.has(pc))
  const onlyChordTones = [...played].every((pc) => allowed.has(pc))
  if (hasAll && onlyChordTones) return 'good'
  const tones = [...played].filter((pc) => target.has(pc)).length
  return tones >= 2 ? 'close' : 'miss'
}

/** The notes held for the longest time between `from` and `to` (song time). */
export function dominantHeld(timeline: HeldAt[], from: number, to: number): Set<number> {
  let best: number[] = []
  let bestDur = -1
  for (let i = 0; i < timeline.length; i++) {
    const start = Math.max(timeline[i].start, from)
    const end = Math.min(i + 1 < timeline.length ? timeline[i + 1].start : Infinity, to)
    const dur = end - start
    if (dur > bestDur && dur > 0) {
      bestDur = dur
      best = timeline[i].pcs
    }
  }
  return new Set(best)
}

/** Grade beat `i` (from beats[i] to beats[i + 1], or the song end) from the timeline. */
export function gradeBeat(
  timeline: HeldAt[],
  beats: number[],
  i: number,
  shown: string[],
  full: string[] = shown,
  end: number = beats[beats.length - 1] + 0.5,
): Grade | null {
  const to = i + 1 < beats.length ? beats[i + 1] : end
  return gradeChord(dominantHeld(timeline, beats[i], to), shown[i], full[i])
}

/** Song time of a MIDI event: the PC received it `ageMs` ago (clock-synced), the song moves at
 * `rate` song-seconds per second: network and display delays do not make the player late. */
export function eventSongTime(playerTime: number, ageMs: number, rate: number): number {
  return playerTime - (Math.max(0, ageMs) / 1000) * rate
}

/** Held-notes timeline in song time, kept sorted; restarted when the player jumps (seek, loop). */
export class HeldTimeline {
  private items: HeldAt[] = []

  push(songTime: number, notes: number[]): void {
    const pcs = [...new Set(notes.map((n) => n % 12))].sort((a, b) => a - b)
    // events arrive in order; a late event can land just before the last one: keep it sorted
    let i = this.items.length
    while (i > 0 && this.items[i - 1].start > songTime) i--
    this.items.splice(i, 0, { start: songTime, pcs })
  }

  /** Start over from `songTime` with what is held now (after a seek). */
  restart(songTime: number, notes: number[]): void {
    this.items = []
    this.push(songTime, notes)
  }

  get entries(): readonly HeldAt[] {
    return this.items
  }

  /** Forget what is older than `songTime` (keeps the state in force at that time). */
  prune(songTime: number): void {
    let i = 0
    while (i + 1 < this.items.length && this.items[i + 1].start <= songTime) i++
    if (i > 0) this.items = this.items.slice(i)
  }
}

export interface PassSummary {
  good: number
  close: number
  miss: number
  /** share of graded beats that were good, 0..1 */
  accuracy: number
}

export function summarize(grades: (Grade | null | undefined)[]): PassSummary {
  const n = { good: 0, close: 0, miss: 0 }
  for (const g of grades) if (g) n[g]++
  const total = n.good + n.close + n.miss
  return { ...n, accuracy: total ? n.good / total : 0 }
}
