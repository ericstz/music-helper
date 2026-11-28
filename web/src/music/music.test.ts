import { describe, expect, it } from 'vitest'
import { displayName, rootOf } from './chords'
import { barsPerRow, beatIndexAt, buildBars, nextChange } from './grid'

describe('chord names', () => {
  it('reads like a lead sheet', () => {
    expect(displayName('C')).toBe('C')
    expect(displayName('A#:min7')).toBe('A#m7')
    expect(displayName('A#:min7', true)).toBe('Bbm7')
    expect(displayName('D#:maj7', true)).toBe('Ebmaj7')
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
