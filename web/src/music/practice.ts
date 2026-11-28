// Practice settings (saved per song on the PC) and what they do to the chords shown.

import type { Analysis } from '../api'
import { keyName, transposeLabel, type KeySig } from './chords'
import type { Instrument } from './instruments'

export interface PracticeSettings {
  /** semitones, -11..11: the chords you read (the audio itself is not pitch-shifted) */
  transpose: number
  /** fret, 0..11; guitar/ukulele only: chords are shown as the shapes to play behind the capo */
  capo: number
  /** playback rate */
  speed: number
  /** show the triad family (Analysis.chords_simple, computed by the server) */
  simplify: boolean
}

export const SPEEDS = [0.5, 0.6, 0.7, 0.75, 0.8, 0.9, 1, 1.1, 1.25] as const

/** Semitones between the analyzed chords and the chords shown. */
export function shownShift(s: Pick<PracticeSettings, 'transpose' | 'capo'>, instrument: Instrument): number {
  return s.transpose - (instrument === 'piano' ? 0 : s.capo)
}

const mod12 = (n: number) => ((n % 12) + 12) % 12

/** Chord label per beat, as shown with these settings. */
export function shownChords(a: Analysis, s: PracticeSettings, instrument: Instrument): string[] {
  const src = s.simplify ? a.chords_simple : a.chords
  const shift = shownShift(s, instrument)
  return shift === 0 ? src : src.map((l) => transposeLabel(l, shift))
}

/** The key of the shown chords (it decides their spelling), or null when the song has none. */
export function shownKey(a: Analysis, s: PracticeSettings, instrument: Instrument): KeySig | null {
  if (!a.key) return null
  return { tonic: mod12(a.key.tonic + shownShift(s, instrument)), minor: a.key.mode === 'minor' }
}

/** The key you hear after transposing (capo shapes do not change it), e.g. "D major". */
export function soundingKey(a: Analysis, transpose: number): string | null {
  return a.key ? keyName(mod12(a.key.tonic + transpose), a.key.mode === 'minor') : null
}

/** The closest speed a player offers (YouTube has a fixed list). */
export function nearestRate(speed: number, available: readonly number[] | null): number {
  if (!available?.length) return speed
  return available.reduce((best, r) => (Math.abs(r - speed) < Math.abs(best - speed) ? r : best))
}
