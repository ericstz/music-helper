import { Minus, Plus } from 'lucide-react'
import type { ReactNode } from 'react'
import { INSTRUMENTS, type Instrument } from '../music/instruments'
import { SPEEDS, type PracticeSettings } from '../music/practice'
import type { PassSummary } from '../practice/score'

interface Props {
  settings: PracticeSettings
  instrument: Instrument
  /** the key you hear after transposing, e.g. "D major" */
  soundingKey: string | null
  /** the speed the player really uses (YouTube offers fixed steps) */
  actualSpeed: number
  /** the speeds the player offers, slowest first */
  speeds?: readonly number[]
  onChange: (patch: Partial<PracticeSettings>) => void
  onInstrument: (instrument: Instrument) => void
  /** play-along scoring (story F1): null when off */
  scoring?: { summary: PassSummary; keyboard: string | null } | null
  onScoring?: (on: boolean) => void
  /** more controls at the end (the A-B loop) */
  children?: ReactNode
}

const NAMES: Record<Instrument, string> = { piano: 'Piano', guitar: 'Guitar', ukulele: 'Ukulele' }
const signed = (n: number) => (n > 0 ? `+${n}` : String(n))
const percent = (r: number) => `${Math.round(r * 100)}%`

/** Transpose, capo, speed and Simplify for this song (saved on the PC), and the diagram instrument. */
export function PracticeBar({
  settings,
  instrument,
  soundingKey,
  actualSpeed,
  speeds = SPEEDS,
  onChange,
  onInstrument,
  scoring = null,
  onScoring,
  children,
}: Props) {
  const { transpose, capo, simplify } = settings
  // step from the speed you hear
  const slower = [...speeds].reverse().find((s) => s < actualSpeed - 1e-6)
  const faster = speeds.find((s) => s > actualSpeed + 1e-6)
  const fretted = instrument !== 'piano'
  return (
    <div className="flex flex-wrap items-center gap-x-6 gap-y-2 rounded-2xl border border-line bg-surface px-4 py-2">
      <div className="flex rounded-lg border border-line" role="group" aria-label="Diagrams">
        {INSTRUMENTS.map((i, k) => (
          <button
            key={i}
            onClick={() => onInstrument(i)}
            aria-pressed={instrument === i}
            className={`px-3 py-1.5 ${k === 0 ? 'rounded-l-lg' : ''} ${k === INSTRUMENTS.length - 1 ? 'rounded-r-lg' : ''} ${instrument === i ? 'bg-surface-2 text-ink' : 'text-muted'}`}
          >
            {NAMES[i]}
          </button>
        ))}
      </div>
      <Stepper
        label="Transpose"
        value={signed(transpose)}
        onDown={transpose > -11 ? () => onChange({ transpose: transpose - 1 }) : undefined}
        onUp={transpose < 11 ? () => onChange({ transpose: transpose + 1 }) : undefined}
        onReset={transpose !== 0 ? () => onChange({ transpose: 0 }) : undefined}
      />
      {fretted && (
        <Stepper
          label="Capo"
          value={capo === 0 ? 'none' : String(capo)}
          onDown={capo > 0 ? () => onChange({ capo: capo - 1 }) : undefined}
          onUp={capo < 11 ? () => onChange({ capo: capo + 1 }) : undefined}
          onReset={capo !== 0 ? () => onChange({ capo: 0 }) : undefined}
        />
      )}
      <Stepper
        label="Speed"
        value={percent(actualSpeed)}
        onDown={slower !== undefined ? () => onChange({ speed: slower }) : undefined}
        onUp={faster !== undefined ? () => onChange({ speed: faster }) : undefined}
        onReset={actualSpeed !== 1 ? () => onChange({ speed: 1 }) : undefined}
      />
      <button
        onClick={() => onChange({ simplify: !simplify })}
        aria-pressed={simplify}
        className={`rounded-lg border px-3 py-1.5 ${simplify ? 'border-accent bg-accent/15 text-accent' : 'border-line text-muted'}`}
      >
        Simplify
      </button>
      {soundingKey && <span className="text-muted">Key: {soundingKey}</span>}
      {onScoring && (
        <div className="flex items-center gap-3">
          <button
            onClick={() => onScoring(!scoring)}
            aria-pressed={!!scoring}
            className={`rounded-lg border px-3 py-1.5 ${scoring ? 'border-good bg-good/15 text-good' : 'border-line text-muted'}`}
          >
            Score
          </button>
          {scoring && <ScoreLine summary={scoring.summary} keyboard={scoring.keyboard} />}
        </div>
      )}
      {children}
    </div>
  )
}

function Stepper(props: { label: string; value: ReactNode; onDown?: () => void; onUp?: () => void; onReset?: () => void }) {
  const btn = 'grid size-9 place-items-center rounded-lg text-ink hover:bg-surface-2 disabled:opacity-30'
  return (
    <div className="flex items-center gap-1" role="group" aria-label={props.label}>
      <span className="mr-1 text-muted">{props.label}</span>
      <button className={btn} onClick={props.onDown} disabled={!props.onDown} aria-label={`${props.label} down`}>
        <Minus size={18} aria-hidden />
      </button>
      <button
        className="min-w-12 rounded-lg px-1 text-center font-semibold tabular-nums"
        onClick={props.onReset}
        disabled={!props.onReset}
        aria-label={`${props.label}: ${String(props.value)}${props.onReset ? ' (tap to reset)' : ''}`}
      >
        {props.value}
      </button>
      <button className={btn} onClick={props.onUp} disabled={!props.onUp} aria-label={`${props.label} up`}>
        <Plus size={18} aria-hidden />
      </button>
    </div>
  )
}

function ScoreLine({ summary, keyboard }: { summary: PassSummary; keyboard: string | null }) {
  if (!keyboard) return <span className="text-warm">No keyboard: plug in the JUNO</span>
  const graded = summary.good + summary.close + summary.miss
  if (!graded) return <span className="text-muted">Play along on the {keyboard}</span>
  return (
    <span className="tabular-nums" data-testid="score">
      <span className="font-semibold text-good">{Math.round(summary.accuracy * 100)}%</span>{' '}
      <span className="text-muted">
        ({summary.good} right · {summary.close} close · {summary.miss} missed)
      </span>
    </span>
  )
}
