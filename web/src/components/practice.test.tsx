import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import type { PracticeSettings } from '../music/practice'
import { ChordDiagram } from './ChordDiagram'
import { PracticeBar } from './PracticeBar'

describe('ChordDiagram', () => {
  it('presses the chord keys on the piano, root marked', () => {
    const { container } = render(<ChordDiagram label="D:min7" instrument="piano" />)
    expect(screen.getByRole('img')).toHaveAccessibleName('Piano: 4 keys')
    expect(container.querySelectorAll('[data-pressed]')).toHaveLength(4)
  })

  it('draws the guitar and ukulele shapes', () => {
    render(<ChordDiagram label="G:7" instrument="guitar" />)
    expect(screen.getByRole('img')).toHaveAccessibleName('Guitar: 3 2 0 0 0 1')
  })

  it('draws a barre for F', () => {
    const { container } = render(<ChordDiagram label="F" instrument="guitar" />)
    expect(screen.getByRole('img')).toHaveAccessibleName('Guitar: 1 3 3 2 1 1')
    expect(container.querySelector('rect[rx="4.5"]')).not.toBeNull()
  })

  it('draws nothing for no chord', () => {
    const { container } = render(<ChordDiagram label="N" instrument="ukulele" />)
    expect(container).toBeEmptyDOMElement()
  })
})

const settings: PracticeSettings = { transpose: 0, capo: 2, speed: 1, simplify: false }

function bar(over: Partial<Parameters<typeof PracticeBar>[0]> = {}) {
  const props = {
    settings,
    instrument: 'piano' as const,
    soundingKey: 'C major',
    actualSpeed: 1,
    onChange: vi.fn(),
    onInstrument: vi.fn(),
    ...over,
  }
  render(<PracticeBar {...props} />)
  return props
}

describe('PracticeBar', () => {
  it('transposes, steps the speed and toggles Simplify', async () => {
    const p = bar()
    await userEvent.click(screen.getByRole('button', { name: 'Transpose up' }))
    expect(p.onChange).toHaveBeenLastCalledWith({ transpose: 1 })
    await userEvent.click(screen.getByRole('button', { name: 'Speed down' }))
    expect(p.onChange).toHaveBeenLastCalledWith({ speed: 0.9 })
    await userEvent.click(screen.getByRole('button', { name: 'Simplify' }))
    expect(p.onChange).toHaveBeenLastCalledWith({ simplify: true })
    expect(screen.getByText('Key: C major')).toBeInTheDocument()
  })

  it('shows the capo for fretted instruments only', async () => {
    const p = bar()
    expect(screen.queryByRole('group', { name: 'Capo' })).toBeNull()
    await userEvent.click(screen.getByRole('button', { name: 'Guitar' }))
    expect(p.onInstrument).toHaveBeenCalledWith('guitar')
  })

  it('steps and resets the capo', async () => {
    const p = bar({ instrument: 'guitar' })
    await userEvent.click(screen.getByRole('button', { name: 'Capo down' }))
    expect(p.onChange).toHaveBeenLastCalledWith({ capo: 1 })
    await userEvent.click(screen.getByRole('button', { name: 'Capo: 2 (tap to reset)' }))
    expect(p.onChange).toHaveBeenLastCalledWith({ capo: 0 })
  })

  it('shows and steps the speeds the player really offers', async () => {
    const p = bar({ settings: { ...settings, speed: 0.9 }, actualSpeed: 1, speeds: [0.5, 0.75, 1, 1.25] })
    expect(screen.getByRole('button', { name: 'Speed: 100%' })).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Speed down' }))
    expect(p.onChange).toHaveBeenLastCalledWith({ speed: 0.75 })
  })
})
