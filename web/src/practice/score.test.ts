import { describe, expect, it } from 'vitest'
import { dominantHeld, eventSongTime, gradeBeat, gradeChord, HeldTimeline, summarize, type Grade } from './score'

const pcs = (...notes: number[]) => new Set(notes.map((n) => n % 12))

describe('gradeChord', () => {
  it('follows the rule: right chord, 2+ chord tones, else miss', () => {
    expect(gradeChord(pcs(60, 64, 67), 'C')).toBe('good')
    expect(gradeChord(pcs(52, 60, 67, 72), 'C')).toBe('good') // inversion, doubled notes
    expect(gradeChord(pcs(57, 60, 64, 67), 'A:min7')).toBe('good')
    expect(gradeChord(pcs(57, 60, 67), 'A:min7')).toBe('good') // no fifth
    expect(gradeChord(pcs(57, 60, 64), 'A:min7')).toBe('close') // the 7th is missing
    expect(gradeChord(pcs(60, 64, 67, 70), 'C')).toBe('close') // C7 for C: an extra note
    expect(gradeChord(pcs(60, 64), 'C')).toBe('close')
    expect(gradeChord(pcs(60), 'C')).toBe('miss')
    expect(gradeChord(pcs(), 'C')).toBe('miss')
    expect(gradeChord(pcs(62, 65, 69), 'C')).toBe('miss') // Dm
    expect(gradeChord(pcs(60, 64, 67), 'N')).toBeNull()
  })

  it('with Simplify, the triad is enough and the full chord is not wrong', () => {
    expect(gradeChord(pcs(55, 59, 62), 'G', 'G:7')).toBe('good')
    expect(gradeChord(pcs(55, 59, 62, 65), 'G', 'G:7')).toBe('good')
    expect(gradeChord(pcs(55, 59, 62, 64), 'G', 'G:7')).toBe('close') // E is not in G7
  })
})

describe('timeline', () => {
  it('takes what was held longest in the beat', () => {
    const t: { start: number; pcs: number[] }[] = [
      { start: 0, pcs: [] },
      { start: 0.2, pcs: [0, 4, 7] },
    ]
    expect([...dominantHeld(t, 0, 0.5)]).toEqual([0, 4, 7]) // 0.3 s of C vs 0.2 s of nothing
    expect([...dominantHeld(t, 0, 0.35)]).toEqual([]) // 0.2 s of nothing vs 0.15 s of C
  })

  it('places events in song time and keeps them sorted', () => {
    expect(eventSongTime(10.0, 20, 1)).toBeCloseTo(9.98)
    expect(eventSongTime(10.0, 20, 0.5)).toBeCloseTo(9.99) // slowed down: less song time per ms
    const tl = new HeldTimeline()
    tl.push(1.0, [60])
    tl.push(2.0, [60, 64])
    tl.push(1.5, [62]) // arrived late
    expect(tl.entries.map((e) => e.start)).toEqual([1.0, 1.5, 2.0])
    tl.prune(1.7)
    expect(tl.entries.map((e) => e.start)).toEqual([1.5, 2.0])
    tl.restart(30, [67])
    expect(tl.entries).toEqual([{ start: 30, pcs: [7] }])
  })
})

/** The server's held-notes rule (midi/events.py Held), to turn a take into `held` messages. */
function replay(take: [number, 'on' | 'off' | 'pedal' | 'up', number?][]): HeldTimeline {
  const down = new Set<number>()
  const sustained = new Set<number>()
  let pedal = false
  const tl = new HeldTimeline()
  tl.push(0, [])
  for (const [t, kind, note] of take) {
    if (kind === 'on') {
      down.add(note!)
      sustained.delete(note!)
    } else if (kind === 'off') {
      down.delete(note!)
      if (pedal) sustained.add(note!)
    } else if (kind === 'pedal') pedal = true
    else {
      pedal = false
      sustained.clear()
    }
    tl.push(t, [...down, ...sustained])
  }
  return tl
}

const chord = (t: number, notes: number[]) => notes.map((n) => [t, 'on', n] as [number, 'on', number])
const release = (t: number, notes: number[]) => notes.map((n) => [t, 'off', n] as [number, 'off', number])

describe('a recorded take against a synthetic song', () => {
  // 4 bars of 4 beats, 120 BPM: N.C. C C C | Am7 x4 | F x4 | G7 x4
  const beats = Array.from({ length: 16 }, (_, i) => i * 0.5)
  const chords = ['N', 'C', 'C', 'C', ...Array(4).fill('A:min7'), ...Array(4).fill('F'), ...Array(4).fill('G:7')]
  const simple = ['N', 'C', 'C', 'C', ...Array(4).fill('A:min'), ...Array(4).fill('F'), ...Array(4).fill('G')]
  const take = replay([
    ...chord(0.53, [48, 52, 55]), // C, a little late
    ...release(1.98, [48, 52, 55]),
    ...chord(2.08, [45, 48, 52]), // A C E: Am7 without its 7th
    [3.0, 'on', 55], // ... G added on beat 7
    ...release(3.95, [45, 48, 52, 55]),
    [4.0, 'pedal'],
    ...chord(4.02, [41, 45, 48]), // F, keys released, the pedal holds it
    ...release(4.2, [41, 45, 48]),
    [5.2, 'up'], // pedal up: silence for the rest of the bar
    ...chord(6.2, [43, 47, 50, 53]), // G7, 0.2 s late in a 0.5 s beat
    ...release(7.45, [43, 47, 50, 53]),
    ...chord(7.55, [48, 52, 55]), // wrong chord on the last beat
  ])
  const grade = (shown: string[], full?: string[]) =>
    beats.map((_, i) => gradeBeat(take.entries as { start: number; pcs: number[] }[], beats, i, shown, full, 8.0))

  it('gives the expected colours', () => {
    const expected: (Grade | null)[] = [
      null, 'good', 'good', 'good', // N.C. (not graded), C held
      'close', 'close', 'good', 'good', // 7th missing, then added
      'good', 'good', 'miss', 'miss', // sustained F; pedal up at 5.2: silence wins beat 10
      'good', 'good', 'good', 'miss', // late G7 still wins its beat; C instead of G7
    ]
    expect(grade(chords)).toEqual(expected)
    expect(summarize(grade(chords))).toEqual({ good: 10, close: 2, miss: 3, accuracy: 10 / 15 })
  })

  it('respects Simplify', () => {
    const g = grade(simple, chords)
    expect(g.slice(4, 8)).toEqual(['good', 'good', 'good', 'good']) // Am, then Am7: both fine
    expect(g.slice(12, 15)).toEqual(['good', 'good', 'good']) // G7 played for G
    expect(g[15]).toBe('miss')
  })
})
