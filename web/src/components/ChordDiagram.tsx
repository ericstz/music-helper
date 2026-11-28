import { parseLabel } from '../music/chords'
import { pianoKeys, shapeFor, TUNINGS, type Fretted, type Instrument, type Shape } from '../music/instruments'

interface Props {
  label: string
  instrument: Instrument
  className?: string
}

/** How to play a chord: piano keys (root position) or a guitar / ukulele chord box. */
export function ChordDiagram({ label, instrument, className = '' }: Props) {
  const chord = parseLabel(label)
  if (!chord) return null
  if (instrument === 'piano') return <Piano keys={pianoKeys(chord)} root={chord.root} className={className} />
  const shape = shapeFor(instrument, label)
  return shape ? <ChordBox instrument={instrument} shape={shape} root={chord.root} className={className} /> : null
}

const WHITE_PCS = [0, 2, 4, 5, 7, 9, 11]
const BLACK_AFTER = [0, 1, 3, 4, 5] // white keys (in an octave) followed by a black key

function Piano({ keys, root, className }: { keys: number[]; root: number; className: string }) {
  const W = 10
  const H = 36
  const whites = Array.from({ length: 14 }, (_, i) => ({ key: Math.floor(i / 7) * 12 + WHITE_PCS[i % 7], x: i * W }))
  const blacks = [0, 1].flatMap((oct) =>
    BLACK_AFTER.map((wi) => ({ key: oct * 12 + WHITE_PCS[wi] + 1, x: (oct * 7 + wi + 1) * W - W * 0.32 })),
  )
  const fill = (k: number, idle: string) => (keys.includes(k) ? (k === root ? 'var(--color-warm)' : 'var(--color-accent)') : idle)
  return (
    <svg viewBox={`-1 -1 ${14 * W + 2} ${H + 2}`} className={className} role="img" aria-label={`Piano: ${keys.length} keys`}>
      {whites.map((w) => (
        <rect key={w.key} x={w.x} y={0} width={W} height={H} rx={1.2} fill={fill(w.key, 'var(--color-ink)')} stroke="var(--color-bg)" strokeWidth={0.8} data-pressed={keys.includes(w.key) || undefined} />
      ))}
      {blacks.map((b) => (
        <rect key={b.key} x={b.x} y={0} width={W * 0.64} height={H * 0.6} rx={1} fill={fill(b.key, 'var(--color-bg)')} stroke="var(--color-bg)" strokeWidth={0.8} data-pressed={keys.includes(b.key) || undefined} />
      ))}
    </svg>
  )
}

function ChordBox({ instrument, shape, root, className }: { instrument: Fretted; shape: Shape; root: number; className: string }) {
  const tuning = TUNINGS[instrument]
  const n = tuning.length
  const FRETS = 4
  const dx = n === 4 ? 15 : 12
  const dy = 14
  const left = 20 // room for the position number
  const top = 14
  const width = (n - 1) * dx
  const x = (s: number) => left + s * dx
  const y = (fret: number) => top + (fret - shape.base + 0.5) * dy
  const isRoot = (s: number, f: number) => (tuning[s] + f) % 12 === root
  const label = shape.frets.map((f) => (f < 0 ? 'x' : f)).join(' ')
  return (
    <svg viewBox={`0 0 ${left + width + 10} ${top + FRETS * dy + 4}`} className={className} role="img" aria-label={`${instrument === 'guitar' ? 'Guitar' : 'Ukulele'}: ${label}`}>
      {shape.base === 1 ? (
        <rect x={left - 1} y={top - 3} width={width + 2} height={3} fill="var(--color-ink)" />
      ) : (
        <text x={left - 7} y={top + dy * 0.75} fontSize={9} textAnchor="end" fill="var(--color-muted)">
          {shape.base}
        </text>
      )}
      {Array.from({ length: FRETS + 1 }, (_, f) => (
        <line key={`f${f}`} x1={left} x2={left + width} y1={top + f * dy} y2={top + f * dy} stroke="var(--color-line)" strokeWidth={1} />
      ))}
      {tuning.map((_, s) => (
        <line key={`s${s}`} x1={x(s)} x2={x(s)} y1={top} y2={top + FRETS * dy} stroke="var(--color-muted)" strokeWidth={0.8} />
      ))}
      {shape.barre && (
        <rect
          x={x(shape.barre.from) - 4.5}
          y={y(shape.barre.fret) - 4.5}
          width={x(shape.barre.to) - x(shape.barre.from) + 9}
          height={9}
          rx={4.5}
          fill="var(--color-accent)"
        />
      )}
      {shape.frets.map((f, s) => {
        if (f < 0)
          return (
            <text key={s} x={x(s)} y={top - 5} fontSize={8} textAnchor="middle" fill="var(--color-muted)">
              ×
            </text>
          )
        if (f === 0)
          return <circle key={s} cx={x(s)} cy={top - 7.5} r={3} fill="none" stroke={isRoot(s, 0) ? 'var(--color-warm)' : 'var(--color-muted)'} strokeWidth={1} />
        const onBarre = shape.barre && f === shape.barre.fret && s >= shape.barre.from && s <= shape.barre.to
        return (onBarre && !isRoot(s, f)) ? null : (
          <circle key={s} cx={x(s)} cy={y(f)} r={4.5} fill={isRoot(s, f) ? 'var(--color-warm)' : 'var(--color-accent)'} />
        )
      })}
    </svg>
  )
}
