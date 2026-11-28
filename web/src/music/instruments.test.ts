import { describe, expect, it } from 'vitest'
import { QUALITIES, ROOTS, parseLabel, pitchClasses, labelOf, type Chord } from './chords'
import { fingering, pianoKeys, searchShape, shapeCost, shapeFor, soundingPitchClasses, TUNINGS } from './instruments'

const ALL: Chord[] = ROOTS.flatMap((_, root) => QUALITIES.map((quality) => ({ root, quality })))
const sorted = (xs: number[]) => [...new Set(xs)].sort((a, b) => a - b)

describe('piano', () => {
  it('presses exactly the chord tones, root position, inside two octaves', () => {
    expect(ALL).toHaveLength(168)
    for (const c of ALL) {
      const keys = pianoKeys(c)
      expect(keys[0]).toBe(c.root)
      expect(keys.length).toBe(pitchClasses(c).length)
      expect(sorted(keys.map((k) => k % 12))).toEqual(sorted(pitchClasses(c)))
      expect(Math.max(...keys)).toBeLessThan(24)
    }
  })
})

describe.each(['guitar', 'ukulele'] as const)('%s', (instrument) => {
  it('has a playable shape for every chord of the vocabulary', () => {
    for (const c of ALL) {
      const shape = shapeFor(instrument, labelOf(c))
      expect(shape, labelOf(c)).not.toBeNull()
      const frets = shape!.frets
      expect(frets).toHaveLength(TUNINGS[instrument].length)
      // only chord tones; all of them (4-note chords may drop the fifth)
      expect(shapeCost(instrument, c, frets), `${labelOf(c)} ${frets}`).not.toBeNull()
      const missing = pitchClasses(c).filter((pc) => !soundingPitchClasses(instrument, frets).includes(pc))
      expect(missing.length <= (pitchClasses(c).length >= 4 ? 1 : 0)).toBe(true)
      expect(fingering(frets)!.fingers).toBeLessThanOrEqual(4)
    }
  })

  it('draws nothing for N and X', () => {
    expect(shapeFor(instrument, 'N')).toBeNull()
    expect(shapeFor(instrument, 'X')).toBeNull()
  })
})

// standard chord-book shapes, lowest string first (x = muted)
const GUITAR_BOOK: Record<string, string | string[]> = {
  C: 'x32010', G: '320003', D: 'xx0232', A: 'x02220', E: '022100',
  'A:min': 'x02210', 'E:min': '022000', 'D:min': 'xx0231',
  'E:7': '020100', 'A:7': 'x02020', 'D:7': 'xx0212', 'G:7': '320001', 'C:7': 'x32310', 'B:7': 'x21202',
  'A:min7': 'x02010', 'E:min7': '020000', 'D:min7': 'xx0211',
  'C:maj7': 'x32000', 'F:maj7': ['xx3210', '102210'], // either is in chord books
   'A:maj7': 'x02120', 'D:maj7': 'xx0222',
  'D:sus4': 'xx0233', 'D:sus2': 'xx0230', 'A:sus4': 'x02230', 'A:sus2': 'x02200', 'E:sus4': '022200',
}
const UKE_BOOK: Record<string, string> = {
  C: '0003', G: '0232', F: '2010', A: '2100', 'A:min': '2000', 'D:min': '2210',
  'C:7': '0001', 'A:7': '0100', 'G:7': '0212', 'A:min7': '0000', 'C:maj7': '0002',
}
const parse = (s: string) => [...s].map((ch) => (ch === 'x' ? -1 : Number(ch)))

describe('shape search against chord-book shapes', () => {
  it.each(Object.entries(GUITAR_BOOK))('guitar %s = %s', (label, book) => {
    const found = searchShape('guitar', parseLabel(label)!)!.frets
    expect([book].flat().map(parse)).toContainEqual(found)
  })
  it.each(Object.entries(UKE_BOOK))('ukulele %s = %s', (label, book) => {
    expect(searchShape('ukulele', parseLabel(label)!)!.frets).toEqual(parse(book))
  })
})

describe('fingering', () => {
  it('uses a barre only when more than four strings are fretted', () => {
    expect(fingering([1, 3, 3, 2, 1, 1])).toEqual({ fingers: 4, barre: { fret: 1, from: 0, to: 5 } })
    expect(fingering([-1, 3, 2, 0, 1, 0])).toEqual({ fingers: 3, barre: null })
    expect(fingering([1, 2, 3, 4, 5, 6])).toBeNull()
  })
})
