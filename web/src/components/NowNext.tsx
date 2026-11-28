interface Props {
  now: string | null
  next: string | null
  /** beats until the next chord, when known */
  inBeats: number | null
}

/** The chord to play now, big enough to read from the bench, and the one coming next. */
export function NowNext({ now, next, inBeats }: Props) {
  return (
    <div className="flex h-full items-stretch gap-4 rounded-2xl border border-line bg-surface p-5" aria-live="polite">
      <div className="flex-1">
        <p className="text-sm font-semibold tracking-widest text-muted">NOW</p>
        <p className="mt-1 text-6xl leading-none font-black text-accent" data-testid="now-chord">
          {now ?? '–'}
        </p>
      </div>
      <div className="w-40 border-l border-line pl-5">
        <p className="text-sm font-semibold tracking-widest text-muted">NEXT</p>
        <p className="mt-2 text-4xl leading-none font-bold" data-testid="next-chord">
          {next ?? ''}
        </p>
        {inBeats != null && next && <p className="mt-2 text-muted">in {inBeats} beat{inBeats === 1 ? '' : 's'}</p>}
      </div>
    </div>
  )
}
