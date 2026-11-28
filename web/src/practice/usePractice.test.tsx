import { act, render } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { PlayerHandle } from '../player/types'
import { usePractice, type Practice } from './usePractice'

/** Enough of a WebSocket for useMidi: the test pushes server messages. */
class FakeSocket {
  static last: FakeSocket | null = null
  static OPEN = 1
  readyState = 1
  onopen: (() => void) | null = null
  onmessage: ((e: { data: string }) => void) | null = null
  onclose: (() => void) | null = null
  constructor() {
    FakeSocket.last = this
    setTimeout(() => this.onopen?.(), 0)
  }
  send() {}
  close() {}
  emit(msg: object) {
    this.onmessage?.({ data: JSON.stringify(msg) })
  }
}

let now = 0.6 // player time, s
const player = { current: { getTime: () => now } as unknown as PlayerHandle }
const beats = [0, 0.5, 1.0, 1.5, 2.0]
const shown = ['N', 'C', 'C', 'G', 'G']

let result: Practice
const keep = (p: Practice) => {
  result = p
}
function Probe({ onResult }: { onResult: (p: Practice) => void }) {
  onResult(usePractice({ enabled: true, player, beats, shown, full: shown, rate: 1 }))
  return null
}

describe('usePractice', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    vi.stubGlobal('WebSocket', FakeSocket)
  })
  afterEach(() => {
    vi.useRealTimers()
    vi.unstubAllGlobals()
  })

  it('grades a beat once playback leaves it', async () => {
    render(<Probe onResult={keep} />)
    await act(() => vi.advanceTimersByTimeAsync(60)) // socket open, first tick at 0.6 s
    act(() => FakeSocket.last!.emit({ type: 'note', note: 60, on: true, t: Date.now(), held: [48, 52, 55] }))
    now = 1.1 // beat 2: beat 1 is over
    await act(() => vi.advanceTimersByTimeAsync(60))
    expect(result.grades[1]).toBe('good')
    act(() => FakeSocket.last!.emit({ type: 'note', note: 50, on: true, t: Date.now(), held: [48, 50, 52, 55] }))
    now = 1.6 // beat 3: beat 2 had C + D: close
    await act(() => vi.advanceTimersByTimeAsync(60))
    expect(result.grades[2]).toBe('close')
    expect(result.summary).toMatchObject({ good: 1, close: 1, miss: 0 })
    now = 0.2 // seek back: nothing graded, the timeline restarts
    await act(() => vi.advanceTimersByTimeAsync(60))
    expect(result.summary.good + result.summary.close).toBe(2)
  })
})
