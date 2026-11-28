// What to play for a chord: piano keys, guitar and ukulele fingerings.
//
// Fretted instruments: hand-checked shapes for major and minor chords (the v0.1 tables), and a
// small search for every other quality that prefers open strings, few fingers and low positions.

import { intervalsOf, parseLabel, pitchClasses, type Chord } from './chords'

export type Instrument = 'piano' | 'guitar' | 'ukulele'
export const INSTRUMENTS: readonly Instrument[] = ['piano', 'guitar', 'ukulele']

/** Piano keys to press, root position, as semitones from the C of the first of two octaves. */
export function pianoKeys(c: Chord): number[] {
  return intervalsOf(c.quality).map((i) => c.root + i)
}

/** Open-string MIDI notes, lowest string first (ukulele: re-entrant high G). */
export const TUNINGS = {
  guitar: [40, 45, 50, 55, 59, 64], // E A D G B E
  ukulele: [67, 60, 64, 69], // G C E A
} as const
export type Fretted = keyof typeof TUNINGS

export interface Shape {
  /** fret per string, lowest string first; -1 muted, 0 open */
  frets: number[]
  /** index finger across strings from..to (string indices) at this fret */
  barre: { fret: number; from: number; to: number } | null
  /** first fret drawn (1 = the nut is shown) */
  base: number
}

// v0.1 tables, index = root (C = 0)
const CURATED: Record<Fretted, Record<string, number[][]>> = {
  guitar: {
    maj: [
      [-1, 3, 2, 0, 1, 0], [-1, 4, 6, 6, 6, 4], [-1, -1, 0, 2, 3, 2], [-1, 6, 8, 8, 8, 6],
      [0, 2, 2, 1, 0, 0], [1, 3, 3, 2, 1, 1], [2, 4, 4, 3, 2, 2], [3, 2, 0, 0, 0, 3],
      [4, 6, 6, 5, 4, 4], [-1, 0, 2, 2, 2, 0], [-1, 1, 3, 3, 3, 1], [-1, 2, 4, 4, 4, 2],
    ],
    min: [
      [-1, 3, 5, 5, 4, 3], [-1, 4, 6, 6, 5, 4], [-1, -1, 0, 2, 3, 1], [-1, 6, 8, 8, 7, 6],
      [0, 2, 2, 0, 0, 0], [1, 3, 3, 1, 1, 1], [2, 4, 4, 2, 2, 2], [3, 5, 5, 3, 3, 3],
      [4, 6, 6, 4, 4, 4], [-1, 0, 2, 2, 1, 0], [-1, 1, 3, 3, 2, 1], [-1, 2, 4, 4, 3, 2],
    ],
  },
  ukulele: {
    maj: [
      [0, 0, 0, 3], [1, 1, 1, 4], [2, 2, 2, 0], [0, 3, 3, 1], [4, 4, 4, 2], [2, 0, 1, 0],
      [3, 1, 2, 1], [0, 2, 3, 2], [5, 3, 4, 3], [2, 1, 0, 0], [3, 2, 1, 1], [4, 3, 2, 2],
    ],
    min: [
      [0, 3, 3, 3], [1, 1, 0, 4], [2, 2, 1, 0], [3, 3, 2, 1], [0, 4, 3, 2], [1, 0, 1, 3],
      [2, 1, 2, 0], [0, 2, 3, 1], [4, 3, 4, 2], [2, 0, 0, 0], [3, 1, 1, 1], [4, 2, 2, 2],
    ],
  },
}

/** Fingers needed and the barre used, or null when the shape needs more than four fingers. */
export function fingering(frets: number[]): { fingers: number; barre: Shape['barre'] } | null {
  const fretted = frets.filter((f) => f > 0)
  if (fretted.length <= 4) return { fingers: fretted.length, barre: null } // one finger per string
  const low = Math.min(...fretted)
  const atLow = frets.flatMap((f, s) => (f === low ? [s] : []))
  const from = atLow[0]
  const to = atLow[atLow.length - 1]
  // the index finger lies flat across every string from..to: none of them may be open or muted
  if (!frets.slice(from, to + 1).every((f) => f >= low)) return null
  const fingers = 1 + fretted.filter((f) => f > low).length
  return fingers <= 4 ? { fingers, barre: { fret: low, from, to } } : null
}

function base(frets: number[]): number {
  const fretted = frets.filter((f) => f > 0)
  return fretted.length === 0 || Math.max(...fretted) <= 4 ? 1 : Math.min(...fretted)
}

function shapeOf(frets: number[]): Shape {
  const f = fingering(frets)
  return { frets, barre: f?.barre ?? null, base: base(frets) }
}

/** The notes a shape sounds (pitch classes, one per sounding string). */
export function soundingPitchClasses(instrument: Fretted, frets: number[]): number[] {
  return frets.flatMap((f, s) => (f < 0 ? [] : [(TUNINGS[instrument][s] + f) % 12]))
}

/** Cost of a candidate (lower is easier), or null when it does not voice the chord. */
export function shapeCost(instrument: Fretted, c: Chord, frets: number[]): number | null {
  const tuning = TUNINGS[instrument]
  const chordPcs = pitchClasses(c)
  const sounding = soundingPitchClasses(instrument, frets)
  if (sounding.some((pc) => !chordPcs.includes(pc))) return null
  const missing = chordPcs.filter((pc) => !sounding.includes(pc))
  const fifth = (c.root + 7) % 12
  // 4-note chords may drop the fifth; nothing else may be left out
  if (missing.length > 1 || (missing.length === 1 && (missing[0] !== fifth || chordPcs.length < 4))) return null

  let muted = 0
  let muddyBass = false
  if (instrument === 'guitar') {
    // mute only low strings, keep 4+ strings sounding, root in the bass
    muted = frets.findIndex((f) => f >= 0)
    if (muted < 0 || muted > 2 || frets.slice(muted).some((f) => f < 0)) return null
    const bass = tuning[muted] + frets[muted]
    if (bass % 12 !== c.root) return null
    // a 2nd or 4th right above the bass muddies it (chord books avoid E-A-... for Esus4)
    muddyBass = [1, 2, 5].includes(tuning[muted + 1] + frets[muted + 1] - bass)
  } else if (frets.some((f) => f < 0)) {
    return null
  }
  const f = fingering(frets)
  if (!f) return null
  const fretted = frets.filter((x) => x > 0)
  const low = fretted.length ? Math.min(...fretted) : 1
  const span = fretted.length ? Math.max(...fretted) - low : 0
  if (span > 3) return null
  const opensUpHigh = low > 4 && frets.some((x) => x === 0)
  return (
    (low - 1) * 1.0 + // position up the neck
    f.fingers * 0.6 +
    (f.barre ? 1.2 : 0) +
    muted * 0.8 +
    span * span * 0.15 + // a 3-fret stretch is much harder than two 1-fret ones

    missing.length * 2 +
    (opensUpHigh ? 1 : 0) +
    (muddyBass ? 1 : 0)
  )
}

const MAX_POSITION = 10
const cache = new Map<string, Shape | null>()

/** The easiest shape found for a chord (search over 4-fret windows up to fret 13). */
export function searchShape(instrument: Fretted, c: Chord): Shape | null {
  const tuning = TUNINGS[instrument]
  const chordPcs = pitchClasses(c)
  let best: { cost: number; frets: number[] } | null = null
  for (let w = 1; w <= MAX_POSITION; w++) {
    // per string: muted (guitar), open, or a fret in the window that sounds a chord tone
    const options = tuning.map((open) => {
      const o = instrument === 'guitar' ? [-1] : []
      for (const f of [0, w, w + 1, w + 2, w + 3]) if (chordPcs.includes((open + f) % 12)) o.push(f)
      return o
    })
    const frets: number[] = []
    const walk = (s: number) => {
      if (s === tuning.length) {
        const cost = shapeCost(instrument, c, frets)
        if (cost != null && (!best || cost < best.cost - 1e-9)) best = { cost, frets: [...frets] }
        return
      }
      for (const f of options[s]) {
        frets.push(f)
        walk(s + 1)
        frets.pop()
      }
    }
    walk(0)
  }
  const found = best as { cost: number; frets: number[] } | null
  return found ? shapeOf(found.frets) : null
}

/** The shape to draw for a chord label on a fretted instrument, or null (N, X). */
export function shapeFor(instrument: Fretted, label: string): Shape | null {
  const c = parseLabel(label)
  if (!c) return null
  const key = `${instrument}|${label}`
  if (!cache.has(key)) {
    const curated = CURATED[instrument][c.quality]?.[c.root]
    cache.set(key, curated ? shapeOf(curated) : searchShape(instrument, c))
  }
  return cache.get(key) ?? null
}
