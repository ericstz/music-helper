import { act, render } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { PlayerHandle } from '../player/types'
import { useWait } from './useWait'
import { LEAD_S } from './wait'

let now = 0.2
let playing = true
const calls: string[] = []
const player = {
  current: {
    getTime: () => now,
    isPlaying: () => playing,
    pause: () => {
      playing = false
      calls.push('pause')
    },
    play: () => {
      playing = true
      calls.push('play')
    },
    seek: (t: number) => {
      now = t
      calls.push(`seek ${t.toFixed(2)}`)
    },
  } as unknown as PlayerHandle,
}
const beats = [0, 0.5, 1.0, 1.5]
const shown = ['N', 'C', 'C', 'G']

let waiting: number | null = null
const keep = (w: number | null) => {
  waiting = w
}
function Probe({ held, onWaiting }: { held: number[]; onWaiting: (w: number | null) => void }) {
  onWaiting(useWait({ enabled: true, player, beats, shown, full: shown, held }))
  return null
}

describe('useWait', () => {
  beforeEach(() => vi.useFakeTimers())
  afterEach(() => vi.useRealTimers())

  it('pauses before the change and resumes on the right chord', async () => {
    const { rerender } = render(<Probe held={[]} onWaiting={keep} />)
    await act(() => vi.advanceTimersByTimeAsync(25))
    now = 0.48 // the C is due
    await act(() => vi.advanceTimersByTimeAsync(25))
    expect(calls).toEqual(['pause', `seek ${(0.5 - LEAD_S).toFixed(2)}`])
    expect(waiting).toBe(1)
    rerender(<Probe held={[55, 59, 62]} onWaiting={keep} />) // G: wrong
    await act(() => vi.advanceTimersByTimeAsync(25))
    expect(waiting).toBe(1)
    rerender(<Probe held={[48, 52, 55]} onWaiting={keep} />) // C
    await act(() => vi.advanceTimersByTimeAsync(25))
    expect(calls.at(-1)).toBe('play')
    expect(waiting).toBeNull()
  })
})
