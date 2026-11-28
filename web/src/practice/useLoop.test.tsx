import { act, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ChordGrid } from '../components/ChordGrid'
import { LoopControls } from '../components/LoopControls'
import { buildBars } from '../music/grid'
import type { PlayerHandle } from '../player/types'
import { useLoop } from './useLoop'

let now = 1.0
const seek = vi.fn((t: number) => {
  now = t
})
const player = { current: { getTime: () => now, isPlaying: () => true, seek } as unknown as PlayerHandle }

function Looper({ onWrap }: { onWrap: () => void }) {
  useLoop({ start: 0.5, end: 2.5 }, player, onWrap)
  return null
}

describe('useLoop', () => {
  beforeEach(() => vi.useFakeTimers())
  afterEach(() => vi.useRealTimers())

  it('jumps back at the end and counts the pass', async () => {
    const onWrap = vi.fn()
    render(<Looper onWrap={onWrap} />)
    await act(() => vi.advanceTimersByTimeAsync(40))
    expect(seek).not.toHaveBeenCalled()
    now = 2.51
    await act(() => vi.advanceTimersByTimeAsync(40))
    expect(onWrap).toHaveBeenCalledTimes(1)
    expect(seek).toHaveBeenLastCalledWith(0.5)
    now = 9 // a seek far past the loop: back in, but not a pass
    await act(() => vi.advanceTimersByTimeAsync(40))
    expect(onWrap).toHaveBeenCalledTimes(1)
    expect(seek).toHaveBeenLastCalledWith(0.5)
  })
})

describe('loop UI', () => {
  it('guides the bar choice and shows the passes', async () => {
    const onLoop = vi.fn()
    const { rerender } = render(<LoopControls loop={{ state: 'off' }} ramp={false} scoring={false} onLoop={onLoop} onClear={vi.fn()} onRamp={vi.fn()} />)
    await userEvent.click(screen.getByRole('button', { name: 'Loop' }))
    expect(onLoop).toHaveBeenCalled()
    rerender(<LoopControls loop={{ state: 'pick-last', firstBar: 2 }} ramp={false} scoring={false} onLoop={onLoop} onClear={vi.fn()} onRamp={vi.fn()} />)
    expect(screen.getByText(/Bar 3… tap the last bar/)).toBeInTheDocument()
    rerender(
      <LoopControls loop={{ state: 'on', firstBar: 2, lastBar: 4, passes: 3, lastClean: true }} ramp={false} scoring={false} onLoop={onLoop} onClear={vi.fn()} onRamp={vi.fn()} />,
    )
    expect(screen.getByText(/Loop bars 3–5/)).toBeInTheDocument()
    expect(screen.getByTestId('loop-passes')).toHaveTextContent('pass 4 · last pass clean')
    expect(screen.getByRole('button', { name: 'Ramp +5%' })).toBeDisabled() // needs Score
  })

  it('outlines the loop bars in the grid', () => {
    const chords = Array(12).fill('C')
    const { container } = render(
      <ChordGrid bars={buildBars(12, [0, 4, 8], 4)} chords={chords} names={chords} currentBeat={-1} onSeekBeat={vi.fn()} loopBars={{ first: 1, last: 2 }} />,
    )
    expect([...container.querySelectorAll('[data-loop]')].map((e) => e.getAttribute('data-bar'))).toEqual(['1', '2'])
  })
})
