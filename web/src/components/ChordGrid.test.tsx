import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { displayName } from '../music/chords'
import { buildBars } from '../music/grid'
import { ChordGrid } from './ChordGrid'
import { NowNext } from './NowNext'

const chords = ['N', 'D#:min7', 'G#', 'G#', 'G#', 'F:min', 'F:min', 'A#:min', 'A#:min']
const names = chords.map((c) => displayName(c, { tonic: 8, minor: false })) // Ab major
const bars = buildBars(chords.length, [1, 5], 4)

describe('ChordGrid', () => {
  it('names chords where they change and marks the playing beat', () => {
    render(<ChordGrid bars={bars} chords={chords} names={names} currentBeat={3} onSeekBeat={vi.fn()} />)
    const cells = screen.getAllByRole('button')
    expect(cells).toHaveLength(chords.length) // padding slots are not buttons
    expect(cells.map((c) => c.textContent)).toEqual(['N.C.', 'Ebm7', 'Ab', 'Ab', '', 'Fm', '', 'Bbm', ''])
    // beat 4 (index 3) shows its chord because it is playing; beat 5 starts a bar: faint reminder
    expect(screen.getByRole('button', { current: true })).toHaveAccessibleName('Beat 4: Ab')
  })

  it('seeks to a tapped beat', async () => {
    const onSeek = vi.fn()
    render(<ChordGrid bars={bars} chords={chords} names={names} currentBeat={-1} onSeekBeat={onSeek} />)
    await userEvent.click(screen.getByRole('button', { name: 'Beat 6: Fm' }))
    expect(onSeek).toHaveBeenCalledWith(5)
  })
})

describe('NowNext', () => {
  it('shows the current and next chord', () => {
    render(<NowNext now={{ label: 'D#:min7', name: 'Ebm7' }} next={{ label: 'G#', name: 'Ab' }} inBeats={1} />)
    expect(screen.getByTestId('now-chord')).toHaveTextContent('Ebm7')
    expect(screen.getByTestId('next-chord')).toHaveTextContent('Ab')
    expect(screen.getByText('in 1 beat')).toBeInTheDocument()
  })
})
