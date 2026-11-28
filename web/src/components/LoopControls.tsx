import { Repeat, X } from 'lucide-react'

export type LoopUi =
  | { state: 'off' }
  | { state: 'pick-first' }
  | { state: 'pick-last'; firstBar: number }
  | { state: 'on'; firstBar: number; lastBar: number; passes: number; lastClean: boolean | null }

interface Props {
  loop: LoopUi
  ramp: boolean
  /** the ramp needs Score on (it follows the scoring result) */
  scoring: boolean
  onLoop: () => void
  onClear: () => void
  onRamp: (on: boolean) => void
}

/** A-B loop over bars and the speed ramp (story F2). */
export function LoopControls({ loop, ramp, scoring, onLoop, onClear, onRamp }: Props) {
  const label =
    loop.state === 'off'
      ? 'Loop'
      : loop.state === 'pick-first'
        ? 'Tap the first bar'
        : loop.state === 'pick-last'
          ? `Bar ${loop.firstBar + 1}… tap the last bar`
          : loop.firstBar === loop.lastBar
            ? `Loop bar ${loop.firstBar + 1}`
            : `Loop bars ${loop.firstBar + 1}–${loop.lastBar + 1}`
  const active = loop.state !== 'off'
  return (
    <div className="flex items-center gap-3" role="group" aria-label="Loop">
      <button
        onClick={active ? onClear : onLoop}
        aria-pressed={active}
        className={`flex items-center gap-2 rounded-lg border px-3 py-1.5 ${active ? 'border-accent bg-accent/15 text-accent' : 'border-line text-muted'}`}
      >
        <Repeat size={18} aria-hidden /> {label}
        {active && <X size={16} aria-label="Stop the loop" />}
      </button>
      {loop.state === 'on' && (
        <>
          <button
            onClick={() => onRamp(!ramp)}
            aria-pressed={ramp}
            disabled={!scoring}
            title={scoring ? undefined : 'Turn Score on: the ramp follows the scoring'}
            className={`rounded-lg border px-3 py-1.5 disabled:opacity-40 ${ramp ? 'border-good bg-good/15 text-good' : 'border-line text-muted'}`}
          >
            Ramp +5%
          </button>
          <span className="text-muted tabular-nums" data-testid="loop-passes">
            pass {loop.passes + 1}
            {loop.lastClean !== null && (loop.lastClean ? ' · last pass clean' : ' · last pass not clean')}
          </span>
        </>
      )}
    </div>
  )
}
