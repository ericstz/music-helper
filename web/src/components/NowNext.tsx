import type { Instrument } from '../music/instruments'
import { ChordDiagram } from './ChordDiagram'

interface Chord {
  /** analysis label (for the diagram), e.g. "A#:min7" */
  label: string
  /** what musicians read, e.g. "Bbm7" */
  name: string
}

interface Props {
  now: Chord | null
  next: Chord | null
  /** beats until the next chord, when known */
  inBeats: number | null
  /** diagrams for this instrument; none when null */
  instrument?: Instrument | null
}

/** The chord to play now, big enough to read from the bench, and the one coming next.
 * Side by side when the panel is wide, NEXT under NOW when it is narrow (beside the video in
 * portrait). */
export function NowNext({ now, next, inBeats, instrument = null }: Props) {
  const piano = instrument === 'piano'
  return (
    <div className="@container h-full rounded-2xl border border-line bg-surface p-5" aria-live="polite">
      <div className="flex h-full flex-col gap-3 @lg:flex-row @lg:items-stretch @lg:gap-4">
        <div className="flex min-w-0 flex-1 flex-wrap items-center gap-x-6 gap-y-2">
          <div>
            <p className="text-sm font-semibold tracking-widest text-muted">NOW</p>
            <p className="mt-1 text-6xl leading-none font-black text-accent" data-testid="now-chord">
              {now?.name ?? '–'}
            </p>
          </div>
          {instrument && now && (
            <ChordDiagram
              label={now.label}
              instrument={instrument}
              className={piano ? 'h-24 w-auto max-w-full' : 'h-40 w-auto shrink-0'}
            />
          )}
        </div>
        <div className="flex shrink-0 flex-wrap items-center gap-x-6 border-t border-line pt-3 @lg:block @lg:w-44 @lg:border-t-0 @lg:border-l @lg:pt-0 @lg:pl-5">
          <div>
            <p className="text-sm font-semibold tracking-widest text-muted">NEXT</p>
            <p className="mt-2 text-4xl leading-none font-bold" data-testid="next-chord">
              {next?.name ?? ''}
            </p>
            {inBeats != null && next && <p className="mt-1 text-muted">in {inBeats} beat{inBeats === 1 ? '' : 's'}</p>}
          </div>
          {instrument && next && (
            <ChordDiagram
              label={next.label}
              instrument={instrument}
              className={`mt-2 opacity-80 ${piano ? 'h-10 w-auto max-w-full' : 'h-24 w-auto'}`}
            />
          )}
        </div>
      </div>
    </div>
  )
}
