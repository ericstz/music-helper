// Chord labels from the analysis (BTC / mir_eval: "C", "A#:min7", "N", "X") -> what musicians read,
// plus transposition. The tables come from the server (pipeline/vocab.py, exported as vocab.json;
// server/tests/test_vocab.py fails when this copy is stale).

import vocab from './vocab.json'

export const ROOTS: readonly string[] = vocab.roots
const FLAT_ROOTS: readonly string[] = vocab.flat_roots
export const QUALITIES: readonly string[] = vocab.qualities
const INTERVALS: Record<string, number[]> = vocab.intervals
const SUFFIX: Record<string, string> = vocab.suffix
const FLAT_MAJOR_TONICS: readonly number[] = vocab.flat_major_tonics
/** ROOT_NAMES[mode][tonic][pc]: how a lead sheet writes a chord root in that key (vocab.root_name) */
const ROOT_NAMES: Record<'major' | 'minor', string[][]> = vocab.root_names

/** A key, for spelling chord names */
export interface KeySig {
  tonic: number
  minor: boolean
}

export interface Chord {
  root: number // pitch class, C = 0
  quality: string // one of QUALITIES
}

/** "A#:min7" -> {root: 10, quality: "min7"}; null for N, X or anything unknown. */
export function parseLabel(label: string): Chord | null {
  const [name, quality = 'maj'] = label.split(':')
  const root = ROOTS.indexOf(name)
  return root >= 0 && quality in INTERVALS ? { root, quality } : null
}

export function labelOf(c: Chord): string {
  return c.quality === 'maj' ? ROOTS[c.root] : `${ROOTS[c.root]}:${c.quality}`
}

/** Pitch class of the root (C = 0), or null for N / X. */
export function rootOf(label: string): number | null {
  return parseLabel(label)?.root ?? null
}

/** Pitch classes of the chord, root first, in interval order. */
export function pitchClasses(c: Chord): number[] {
  return INTERVALS[c.quality].map((i) => (c.root + i) % 12)
}

/** Semitone intervals above the root (root position). */
export function intervalsOf(quality: string): readonly number[] {
  return INTERVALS[quality]
}

/** Move a label by some semitones; N and X are unchanged. */
export function transposeLabel(label: string, semitones: number): string {
  const c = parseLabel(label)
  if (!c || semitones % 12 === 0) return label
  return labelOf({ root: (((c.root + semitones) % 12) + 12) % 12, quality: c.quality })
}

/** Keys spelled with flats (same rule as the server's Key.prefers_flats). */
export function keyPrefersFlats(tonic: number, minor: boolean): boolean {
  return FLAT_MAJOR_TONICS.includes(minor ? (tonic + 3) % 12 : tonic)
}

export function keyName(tonic: number, minor: boolean): string {
  const names = keyPrefersFlats(tonic, minor) ? FLAT_ROOTS : ROOTS
  return `${names[tonic]} ${minor ? 'minor' : 'major'}`
}

/** Chord symbol spelled for a key (C major when unknown): "A#:min7" -> "Bbm7" in C, "A#m7" in
 * B major; "N" -> "N.C."; "X" -> "?". */
export function displayName(label: string, key: KeySig | null = null): string {
  if (label === 'N') return 'N.C.'
  if (label === 'X') return '?'
  const c = parseLabel(label)
  if (!c) return label
  const names = ROOT_NAMES[key?.minor ? 'minor' : 'major'][key?.tonic ?? 0]
  return names[c.root] + SUFFIX[c.quality]
}

/** A pitch class spelled for a key (C major when unknown): 10 -> "Bb" in C, "A#" in B major. */
export function noteName(pc: number, key: KeySig | null = null): string {
  return ROOT_NAMES[key?.minor ? 'minor' : 'major'][key?.tonic ?? 0][((pc % 12) + 12) % 12]
}

/** MIDI note -> "C4" (middle C = 60 = C4). */
export function midiNoteName(note: number, key: KeySig | null = null): string {
  return `${noteName(note % 12, key)}${Math.floor(note / 12) - 1}`
}

/** A chord named from held notes (server midi/chords.py), e.g. "Am7/G". */
export interface HeldChord {
  label: string
  root: number
  quality: string
  bass: number
  slash: boolean
}

export function chordSymbol(chord: HeldChord, key: KeySig | null = null): string {
  const name = displayName(chord.label, key)
  return chord.slash ? `${name}/${noteName(chord.bass, key)}` : name
}
