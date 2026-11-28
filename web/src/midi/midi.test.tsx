import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { Keyboard88 } from '../components/Keyboard88'
import { chordSymbol, midiNoteName, noteName, type HeldChord } from '../music/chords'
import { PlayView } from '../pages/PlayPage'
import { linkOf } from './link'
import { parseHash } from '../router'
import { bestOffset, clockSample, latencyStats } from './latency'
import { midiSocketUrl, type MidiState } from './useMidi'

describe('clock sync and latency', () => {
  it('estimates the PC clock offset from the fastest ping', () => {
    // client clock 1000 ms behind the server; one slow and one fast round trip
    const slow = clockSample(0, 1040, 80) // server answered at its 1040 = client 40
    const fast = clockSample(100, 1105, 110)
    expect(slow).toEqual({ offset: 1000, rtt: 80 })
    expect(fast).toEqual({ offset: 1000, rtt: 10 })
    expect(bestOffset([slow, fast])).toBe(fast)
    expect(bestOffset([])).toBeNull()
  })

  it('summarizes latencies', () => {
    const values = Array.from({ length: 100 }, (_, i) => i + 1) // 1..100 ms
    expect(latencyStats(values)).toEqual({ count: 100, median: 50, p95: 95, max: 100 })
    expect(latencyStats([12])).toEqual({ count: 1, median: 12, p95: 12, max: 12 })
    expect(latencyStats([])).toBeNull()
  })
})

describe('naming what is held', () => {
  const am7overG: HeldChord = { label: 'A:min7', root: 9, quality: 'min7', bass: 7, slash: true }
  it('writes slash chords and note names', () => {
    expect(chordSymbol(am7overG)).toBe('Am7/G')
    expect(chordSymbol({ label: 'A#', root: 10, quality: 'maj', bass: 10, slash: false })).toBe('Bb')
    expect(noteName(6)).toBe('F#')
    expect(midiNoteName(60)).toBe('C4')
    expect(midiNoteName(21)).toBe('A0')
    expect(midiNoteName(70)).toBe('Bb4')
  })

  it('lights the held keys on the full keyboard', () => {
    const { container } = render(<Keyboard88 held={[43, 57, 60, 64]} root={9} />)
    expect(container.querySelectorAll('rect')).toHaveLength(88)
    expect(container.querySelectorAll('[data-held]')).toHaveLength(4)
    expect(screen.getByRole('img')).toHaveAccessibleName('Keyboard: 4 notes held')
  })
})

const base: MidiState = {
  connection: 'open',
  keyboard: { state: 'connected', port: 'JUNO-DS', error: null },
  held: [],
  chord: null,
  latency: null,
}

describe('PlayView', () => {
  it('shows the chord held and the latency', () => {
    render(
      <PlayView
        midi={{
          ...base,
          held: [43, 57, 60, 64],
          chord: { label: 'A:min7', root: 9, quality: 'min7', bass: 7, slash: true },
          latency: { count: 20, median: 14, p95: 23, max: 31 },
        }}
      />,
    )
    expect(screen.getByTestId('keyboard-status')).toHaveTextContent('JUNO-DS connected')
    expect(screen.getByTestId('held-chord')).toHaveTextContent('Am7/G')
    expect(screen.getByTestId('held-notes')).toHaveTextContent('G2 A3 C4 E4')
    expect(screen.getByTestId('latency')).toHaveTextContent('(Wi-Fi): median 14 ms · p95 23 ms (20 notes)')
    expect(screen.queryByText(/Faster over the USB cable/)).toBeNull() // under 50 ms
  })

  it('says what is wrong', () => {
    const { rerender } = render(<PlayView midi={{ ...base, keyboard: { state: 'disconnected', port: null, error: null } }} />)
    expect(screen.getByTestId('keyboard-status')).toHaveTextContent('plug the JUNO into the PC')
    rerender(<PlayView midi={{ ...base, connection: 'closed' }} />)
    expect(screen.getByTestId('keyboard-status')).toHaveTextContent('PC offline')
    rerender(<PlayView midi={{ ...base, held: [60, 61] }} />)
    expect(screen.getByTestId('held-chord')).toHaveTextContent('') // notes, but no chord
    expect(screen.getByTestId('held-notes')).toHaveTextContent('C4 Db4')
  })
})

describe('USB or Wi-Fi', () => {
  it('names the link and suggests the cable when Wi-Fi is slow', () => {
    expect(linkOf('localhost')).toBe('usb')
    expect(linkOf('gill')).toBe('wifi')
    const slow = { ...base, latency: { count: 50, median: 30, p95: 66, max: 120 } }
    const { rerender } = render(<PlayView midi={slow} link="wifi" />)
    expect(screen.getByText(/Faster over the USB cable/)).toBeInTheDocument()
    rerender(<PlayView midi={slow} link="usb" />)
    expect(screen.getByTestId('latency')).toHaveTextContent('(USB cable)')
    expect(screen.queryByText(/Faster over the USB cable/)).toBeNull()
  })
})

describe('routing and socket', () => {
  it('has a play route and a same-origin socket', () => {
    expect(parseHash('#/play')).toEqual({ name: 'play' })
    expect(midiSocketUrl({ protocol: 'https:', host: 'gill:8443' })).toBe('wss://gill:8443/ws/midi')
    expect(midiSocketUrl({ protocol: 'http:', host: '127.0.0.1:5173' })).toBe('ws://127.0.0.1:5173/ws/midi')
  })
})
