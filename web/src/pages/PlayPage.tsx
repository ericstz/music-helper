import { Keyboard88 } from '../components/Keyboard88'
import { chordSymbol, midiNoteName } from '../music/chords'
import { linkOf } from '../midi/link'
import { useMidi, type MidiState } from '../midi/useMidi'

const TARGET_MS = 50 // story E3: key press to tablet display

/** Free play: what you hold on the JUNO, named, big enough to read from the bench. */
export function PlayPage() {
  return <PlayView midi={useMidi()} link={linkOf(window.location.hostname)} />
}

export function PlayView({ midi, link = 'wifi' }: { midi: MidiState; link?: 'usb' | 'wifi' }) {
  const { connection, keyboard, held, chord, latency } = midi
  const status =
    connection !== 'open'
      ? { text: connection === 'connecting' ? 'Connecting to the PC…' : 'PC offline: reconnecting…', ok: false }
      : !keyboard || keyboard.state === 'disconnected'
        ? { text: 'No keyboard: plug the JUNO into the PC (USB) and switch it on', ok: false }
        : keyboard.state === 'connected'
          ? { text: `${keyboard.port} connected`, ok: true }
          : keyboard.state === 'busy'
            ? { text: `${keyboard.port}: ${keyboard.error}`, ok: false }
            : { text: keyboard.error ?? 'MIDI is not available on this PC', ok: false }

  return (
    <section className="flex h-full flex-col gap-6 pb-6" aria-live="polite">
      <p className={status.ok ? 'text-accent' : 'text-warm'} data-testid="keyboard-status">
        {status.text}
      </p>
      <div className="flex flex-1 flex-col items-center justify-center gap-4 rounded-2xl border border-line bg-surface p-6">
        <p className="text-[clamp(4rem,14vw,9rem)] leading-none font-black text-accent" data-testid="held-chord">
          {chord ? chordSymbol(chord) : held.length ? '' : '–'}
        </p>
        <p className="min-h-8 text-2xl text-muted" data-testid="held-notes">
          {held.map((n) => midiNoteName(n)).join('  ')}
        </p>
      </div>
      <Keyboard88 held={held} root={chord?.root ?? null} className="h-36 w-full shrink-0" />
      <p className="text-sm text-muted" data-testid="latency">
        {latency ? (
          <>
            Key → screen ({link === 'usb' ? 'USB cable' : 'Wi-Fi'}): median {Math.round(latency.median)} ms · p95{' '}
            <span className={latency.p95 <= TARGET_MS ? 'text-accent' : 'text-warm'}>{Math.round(latency.p95)} ms</span>{' '}
            ({latency.count} notes)
            {link === 'wifi' && latency.p95 > TARGET_MS && (
              <span className="block text-warm">
                Faster over the USB cable: plug the tablet into the PC and open https://localhost:8443
              </span>
            )}
          </>
        ) : (
          'Key → screen latency: play a few notes'
        )}
      </p>
    </section>
  )
}
