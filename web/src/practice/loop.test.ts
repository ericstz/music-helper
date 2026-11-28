import { describe, expect, it } from 'vitest'
import { buildBars } from '../music/grid'
import { barOfBeat, isCleanPass, loopBeats, loopOf, loopTimes, nextRampSpeed } from './loop'

// a pickup beat, then 3 bars of 4 at 120 BPM: beats 0..12
const beats = Array.from({ length: 13 }, (_, i) => i * 0.5)
const bars = buildBars(13, [1, 5, 9], 4) // [pickup: 0] [1-4] [5-8] [9-12]

describe('loop', () => {
  it('snaps to whole bars, in either order', () => {
    expect(barOfBeat(bars, 6)).toBe(2)
    expect(barOfBeat(bars, 0)).toBe(0) // the pickup bar
    expect(loopOf(3, 1)).toEqual({ firstBar: 1, lastBar: 3 })
    expect(loopBeats(bars, loopOf(1, 2))).toEqual({ first: 1, last: 8 })
    expect(loopTimes(bars, beats, loopOf(1, 2), 7)).toEqual({ start: 0.5, end: 4.5 })
    expect(loopTimes(bars, beats, loopOf(3, 3), 7)).toEqual({ start: 4.5, end: 7 }) // to the end
  })

  it('a clean pass needs every graded beat right', () => {
    const g = [null, 'good', 'good', null, 'good'] as const
    expect(isCleanPass([...g], 1, 4)).toBe(true) // N.C. beats do not count
    expect(isCleanPass(['good', 'close', 'good'], 0, 2)).toBe(false)
    expect(isCleanPass(['good', 'good'], 0, 2)).toBe(false) // beat 2 not played through
    expect(isCleanPass([null, null], 0, 1)).toBe(false) // nothing graded
  })

  it('ramps 5% per clean pass up to 100%, or along the player speeds', () => {
    expect(nextRampSpeed(0.7, null)).toBe(0.75)
    expect(nextRampSpeed(0.97, null)).toBe(1)
    expect(nextRampSpeed(1, null)).toBeNull()
    expect(nextRampSpeed(0.5, [0.25, 0.5, 0.75, 1, 1.25])).toBe(0.75) // YouTube steps
    expect(nextRampSpeed(1, [0.5, 1, 1.25])).toBeNull()
  })
})
