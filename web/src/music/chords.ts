// Chord labels from the analysis (BTC / mir_eval: "C", "A#:min7", "N", "X") -> what musicians read.
// Mirrors server pipeline/vocab.py display_name.

const SHARP = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']
const FLAT = ['C', 'Db', 'D', 'Eb', 'E', 'F', 'Gb', 'G', 'Ab', 'A', 'Bb', 'B']
const SUFFIX: Record<string, string> = {
  maj: '', min: 'm', dim: 'dim', aug: 'aug', min6: 'm6', maj6: '6', min7: 'm7', minmaj7: 'm(maj7)',
  maj7: 'maj7', '7': '7', dim7: 'dim7', hdim7: 'm7b5', sus2: 'sus2', sus4: 'sus4',
}

/** Pitch class of the root (C = 0), or null for N / X. */
export function rootOf(label: string): number | null {
  if (label === 'N' || label === 'X') return null
  const root = label.split(':')[0]
  const i = SHARP.indexOf(root)
  return i >= 0 ? i : null
}

/** "A#:min7" -> "A#m7", or "Bbm7" with flats; "N" -> "N.C."; "X" -> "?". */
export function displayName(label: string, flats = false): string {
  if (label === 'N') return 'N.C.'
  if (label === 'X') return '?'
  const [root, quality = 'maj'] = label.split(':')
  const pc = SHARP.indexOf(root)
  const name = pc >= 0 && flats ? FLAT[pc] : root
  return name + (SUFFIX[quality] ?? `:${quality}`)
}
