import { describe, expect, it } from 'vitest'
import type { Analysis } from '../api'
import { displayName, keyName, keyPrefersFlats, parseLabel, rootOf, transposeLabel } from './chords'
import { barsPerRow, beatIndexAt, buildBars, nextChange } from './grid'
import { nearestRate, shownChords, shownKey, soundingKey, type PracticeSettings } from './practice'

describe('chord names', () => {
  it('reads like a lead sheet', () => {
    expect(displayName('C')).toBe('C')
    expect(displayName('A#:min7')).toBe('Bbm7') // C major when the key is unknown
    expect(displayName('A#:maj7', { tonic: 0, minor: false })).toBe('Bbmaj7') // bVII in C
    expect(displayName('F#:min7', { tonic: 0, minor: false })).toBe('F#m7') // #IV in C
    expect(displayName('A#:min7', { tonic: 11, minor: false })).toBe('A#m7') // in B major
    expect(displayName('G#:7', { tonic: 9, minor: true })).toBe('G#7') // leading tone of A minor
    expect(displayName('D#:maj7', { tonic: 8, minor: false })).toBe('Ebmaj7')
    expect(displayName('B:hdim7')).toBe('Bm7b5')
    expect(displayName('G:7')).toBe('G7')
    expect(displayName('N')).toBe('N.C.')
    expect(displayName('X')).toBe('?')
  })

  it('finds roots', () => {
    expect(rootOf('G#:min')).toBe(8)
    expect(rootOf('C')).toBe(0)
    expect(rootOf('N')).toBeNull()
  })
})

describe('grid', () => {
  it('builds bars with a right-aligned pickup and a padded last bar', () => {
    const bars = buildBars(11, [1, 5, 9], 4)
    expect(bars).toEqual([
      { cells: [null, null, null, 0], pickup: true },
      { cells: [1, 2, 3, 4], pickup: false },
      { cells: [5, 6, 7, 8], pickup: false },
      { cells: [9, 10, null, null], pickup: false },
    ])
  })

  it('falls back to regular bars without downbeats', () => {
    expect(buildBars(5, [], 3).map((b) => b.cells)).toEqual([[0, 1, 2], [3, 4]])
  })

  it('finds the beat being played', () => {
    const beats = [1.0, 1.5, 2.0, 2.5]
    expect(beatIndexAt(beats, 0.5)).toBe(-1)
    expect(beatIndexAt(beats, 1.0)).toBe(0)
    expect(beatIndexAt(beats, 1.99)).toBe(1)
    expect(beatIndexAt(beats, 99)).toBe(3)
    expect(beatIndexAt([], 1)).toBe(-1)
  })

  it('finds the next chord change', () => {
    const chords = ['C', 'C', 'G:7', 'G:7', 'A:min']
    expect(nextChange(chords, 0)).toBe(2)
    expect(nextChange(chords, 2)).toBe(4)
    expect(nextChange(chords, 4)).toBe(-1)
    expect(nextChange(chords, -1)).toBe(2)
  })

  it('chooses bars per row from the width', () => {
    expect(barsPerRow(1300)).toBe(4)
    expect(barsPerRow(760)).toBe(2)
    expect(barsPerRow(250)).toBe(1)
  })
})

describe('transposition', () => {
  it('moves roots, keeps qualities, leaves N and X alone', () => {
    expect(transposeLabel('A#:min7', 2)).toBe('C:min7')
    expect(transposeLabel('C', -1)).toBe('B')
    expect(transposeLabel('G:7', 12)).toBe('G:7')
    expect(transposeLabel('N', 3)).toBe('N')
    expect(transposeLabel('X', 3)).toBe('X')
    expect(parseLabel('E:nope')).toBeNull()
  })

  it('names keys like the server', () => {
    expect(keyName(0, false)).toBe('C major')
    expect(keyName(10, false)).toBe('Bb major')
    expect(keyName(2, true)).toBe('D minor') // relative of F major: flats
    expect(keyName(6, true)).toBe('F# minor')
    expect(keyPrefersFlats(2, true)).toBe(true)
  })
})

const analysis = {
  key: { tonic: 0, mode: 'major', name: 'C major', spelling: 'sharp', confidence: 1 },
  chords: ['N', 'C:maj7', 'A:min7', 'G:7'],
  chords_simple: ['N', 'C', 'A:min', 'G'],
} as unknown as Analysis
const base: PracticeSettings = { transpose: 0, capo: 0, speed: 1, simplify: false }

describe('practice settings', () => {
  it('transposes the shown chords and their spelling', () => {
    const s = { ...base, transpose: 3 } // C major -> Eb major: flats
    expect(shownChords(analysis, s, 'piano')).toEqual(['N', 'D#:maj7', 'C:min7', 'A#:7'])
    expect(shownKey(analysis, s, 'piano')).toEqual({ tonic: 3, minor: false })
    expect(soundingKey(analysis, 3)).toBe('Eb major')
  })

  it('shows capo shapes on fretted instruments only', () => {
    const s = { ...base, transpose: 3, capo: 3 }
    expect(shownChords(analysis, s, 'guitar')).toEqual(analysis.chords) // play C shapes, sound Eb
    expect(shownChords(analysis, s, 'piano')[1]).toBe('D#:maj7')
    expect(soundingKey(analysis, s.transpose)).toBe('Eb major')
  })

  it('simplifies with the server triads', () => {
    expect(shownChords(analysis, { ...base, simplify: true, transpose: 2 }, 'piano')).toEqual(['N', 'D', 'B:min', 'A'])
  })

  it('snaps speed to what the player offers', () => {
    expect(nearestRate(0.8, [0.25, 0.5, 0.75, 1, 1.25])).toBe(0.75)
    expect(nearestRate(0.8, null)).toBe(0.8)
  })
})
