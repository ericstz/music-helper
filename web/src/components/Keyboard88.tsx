// The full piano (A0..C8, MIDI 21..108) with the notes held lit; the chord's root in warm.

const LOW = 21
const HIGH = 108
const BLACK = new Set([1, 3, 6, 8, 10]) // pitch classes of black keys

interface Props {
  held: number[]
  /** pitch class drawn as the root (warm), when a chord is named */
  root?: number | null
  className?: string
}

export function Keyboard88({ held, root = null, className = '' }: Props) {
  const on = new Set(held)
  const W = 10
  const H = 60
  const whites: number[] = []
  const blacks: { note: number; x: number }[] = []
  for (let n = LOW; n <= HIGH; n++) {
    if (BLACK.has(n % 12)) blacks.push({ note: n, x: whites.length * W - W * 0.32 })
    else whites.push(n)
  }
  const fill = (n: number, idle: string) =>
    on.has(n) ? (root !== null && n % 12 === root ? 'var(--color-warm)' : 'var(--color-accent)') : idle
  return (
    <svg
      viewBox={`0 0 ${whites.length * W} ${H}`}
      className={className}
      role="img"
      aria-label={`Keyboard: ${held.length} note${held.length === 1 ? '' : 's'} held`}
      preserveAspectRatio="none"
    >
      {whites.map((n, i) => (
        <rect key={n} x={i * W} y={0} width={W} height={H} rx={1} fill={fill(n, 'var(--color-ink)')} stroke="var(--color-bg)" strokeWidth={0.8} data-held={on.has(n) || undefined} />
      ))}
      {blacks.map(({ note, x }) => (
        <rect key={note} x={x} y={0} width={W * 0.64} height={H * 0.62} rx={1} fill={fill(note, 'var(--color-bg)')} stroke="var(--color-bg)" strokeWidth={0.6} data-held={on.has(note) || undefined} />
      ))}
    </svg>
  )
}
