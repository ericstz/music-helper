import { describe, expect, it } from 'vitest'
import { changeBeats, LEAD_S, startWait, waitStep, type WaitState } from './wait'

// beats every 0.5 s: N.C. | C C | Am Am | Am | F
const beats = [0, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0]
const shown = ['N', 'C', 'C', 'A:min', 'A:min', 'A:min', 'F']
const changes = changeBeats(shown)

function run(s: WaitState, t: number, playing: boolean, held: string | null) {
  return waitStep(s, { t, playing, beats, changes, holds: (b) => shown[b] === held })
}

describe('wait mode', () => {
  it('waits at each change to a real chord', () => {
    expect(changes).toEqual([1, 3, 6]) // N.C. is not waited for
  })

  it('stops before the change and goes on once the right chord is played', () => {
    let s = startWait(0, beats, changes)
    let r = run(s, 0.3, true, null)
    expect(r.action).toBe('none')
    r = run(r.state, 0.5 - LEAD_S, true, null) // the C is due: nothing held
    expect(r.action).toBe('pause')
    expect(r.state.waiting).toBe(1)
    s = r.state
    r = run(s, 0.46, false, 'A:min') // wrong chord: keep waiting
    expect(r.action).toBe('none')
    expect(r.state.waiting).toBe(1)
    r = run(r.state, 0.46, false, 'C') // right chord
    expect(r.action).toBe('resume')
    expect(r.state).toMatchObject({ cleared: 1, waiting: null })
    r = run(r.state, 1.2, true, 'C') // the C bar goes by: no stop
    expect(r.action).toBe('none')
  })

  it('does not stop when the chord is already held, and Play skips a change', () => {
    let r = run(startWait(1.2, beats, changes), 1.5 - LEAD_S, true, 'A:min')
    expect(r.action).toBe('none') // already playing Am at the change
    expect(r.state.cleared).toBe(3)
    r = run(r.state, 3.0 - LEAD_S, true, null)
    expect(r.action).toBe('pause')
    r = run(r.state, 2.96, true, null) // the user pressed Play: go on without the F
    expect(r.action).toBe('none')
    expect(r.state).toMatchObject({ cleared: 6, waiting: null })
  })

  it('re-arms the changes after a jump back (loop)', () => {
    let r = run(startWait(2.8, beats, changes), 2.85, true, null)
    expect(r.state.cleared).toBe(3)
    r = run(r.state, 0.2, true, null) // seek back to the start
    expect(r.state.cleared).toBe(-1)
    r = run(r.state, 0.47, true, null)
    expect(r.action).toBe('pause')
    expect(r.state.waiting).toBe(1)
  })
})
