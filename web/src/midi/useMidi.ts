// Live keyboard over /ws/midi (server midi/hub.py): keyboard state, notes held, the chord they make,
// and the key-to-display latency (story E3). Reconnects by itself (server restarts, Wi-Fi).
import { useEffect, useRef, useState } from 'react'
import type { KeyboardInfo } from '../api'
import type { HeldChord } from '../music/chords'
import { bestOffset, clockSample, latencyStats, type ClockSample, type LatencyStats } from './latency'

export interface MidiState {
  connection: 'connecting' | 'open' | 'closed'
  keyboard: KeyboardInfo | null
  held: number[]
  chord: HeldChord | null
  latency: LatencyStats | null
}

type ServerMessage =
  | ({ type: 'keyboard'; held?: number[]; chord?: HeldChord | null } & KeyboardInfo)
  | { type: 'note'; note: number; velocity: number; on: boolean; t: number; held: number[]; chord?: HeldChord | null }
  | { type: 'pedal'; on: boolean; t: number; held: number[]; chord?: HeldChord | null }
  | { type: 'pong'; t0: number; t: number }

// Also keeps the tablet's Wi-Fi awake: with a ping every 2 s, Android's power saving let the access
// point hold packets (key-to-screen p95 109 ms); every 250 ms: p95 45 ms (measured, story E3).
const PING_MS = 250
const RECONNECT_MS = 1500
const KEEP = 100 // latency samples kept

export function midiSocketUrl(loc: Pick<Location, 'protocol' | 'host'> = window.location): string {
  return `${loc.protocol === 'https:' ? 'wss' : 'ws'}://${loc.host}/ws/midi`
}

export type MidiEvent = Extract<ServerMessage, { type: 'note' } | { type: 'pedal' }>

interface Options {
  /** connect only while true (default true) */
  enabled?: boolean
  /** every note / pedal event, with how long ago the PC received it (clock-synced, ms) */
  onEvent?: (event: MidiEvent, ageMs: number) => void
}

export function useMidi({ enabled = true, onEvent }: Options = {}): MidiState {
  const [state, setState] = useState<MidiState>({
    connection: 'connecting',
    keyboard: null,
    held: [],
    chord: null,
    latency: null,
  })
  const clock = useRef<ClockSample[]>([])
  const latencies = useRef<number[]>([])
  const pendingT = useRef<number | null>(null) // server time of the event not yet on screen
  const eventHandler = useRef(onEvent)
  useEffect(() => {
    eventHandler.current = onEvent
  }, [onEvent])

  useEffect(() => {
    if (!enabled) return
    let ws: WebSocket | null = null
    let closed = false
    let retry: number | undefined
    let ping: number | undefined

    const connect = () => {
      ws = new WebSocket(midiSocketUrl())
      ws.onopen = () => {
        setState((s) => ({ ...s, connection: 'open' }))
        const send = () => ws?.readyState === WebSocket.OPEN && ws.send(JSON.stringify({ type: 'ping', t0: Date.now() }))
        send()
        ping = window.setInterval(send, PING_MS)
      }
      ws.onmessage = (e: MessageEvent<string>) => {
        const msg = JSON.parse(e.data) as ServerMessage
        if (msg.type === 'pong') {
          clock.current = [...clock.current.slice(-19), clockSample(msg.t0, msg.t, Date.now())]
          return
        }
        if (msg.type === 'keyboard') {
          const keyboard: KeyboardInfo = { state: msg.state, port: msg.port, error: msg.error }
          const { held, chord } = msg
          setState((s) => ({ ...s, keyboard, held: held ?? s.held, chord: chord === undefined ? s.chord : chord }))
          return
        }
        pendingT.current = msg.t
        const sync = bestOffset(clock.current)
        eventHandler.current?.(msg, sync ? Date.now() + sync.offset - msg.t : 0)
        setState((s) => ({ ...s, held: msg.held, chord: msg.chord ?? null }))
      }
      ws.onclose = () => {
        window.clearInterval(ping)
        if (closed) return
        setState((s) => ({ ...s, connection: 'closed' }))
        retry = window.setTimeout(connect, RECONNECT_MS)
      }
    }
    connect()
    return () => {
      closed = true
      window.clearTimeout(retry)
      window.clearInterval(ping)
      ws?.close()
    }
  }, [enabled])

  // once the new notes are drawn: how long since the PC received the key press
  useEffect(() => {
    const t = pendingT.current
    if (t === null) return
    pendingT.current = null
    const frame = requestAnimationFrame(() => {
      const sync = bestOffset(clock.current)
      if (!sync) return
      latencies.current = [...latencies.current.slice(-(KEEP - 1)), Date.now() + sync.offset - t]
      setState((s) => ({ ...s, latency: latencyStats(latencies.current) }))
    })
    return () => cancelAnimationFrame(frame)
  }, [state.held])

  return state
}
