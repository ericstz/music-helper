import { useEffect, useLayoutEffect, useMemo, useRef, useState, type CSSProperties } from 'react'
import { rootOf } from '../music/chords'
import { barsPerRow, type Bar } from '../music/grid'
import type { Grade } from '../practice/score'

interface Props {
  bars: Bar[]
  /** chord label per beat (for change detection and colour) */
  chords: string[]
  /** display name per beat */
  names: string[]
  currentBeat: number
  onSeekBeat: (beat: number) => void
  /** play-along scoring per beat (story F1), when on */
  grades?: (Grade | null | undefined)[]
  /** bars inside the A-B loop (story F2), outlined */
  loopBars?: { first: number; last: number } | null
  /** choosing loop bars: a tap selects a bar instead of seeking */
  picking?: boolean
}

const GRADE_COLOUR: Record<Grade, string> = {
  good: 'var(--color-good)',
  close: 'var(--color-warm)',
  miss: 'var(--color-danger)',
}

const FOLLOW_PAUSE_MS = 4000 // after the user scrolls, stop following playback for a moment

function tint(label: string | undefined, alpha: number): CSSProperties | undefined {
  const root = label === undefined ? null : rootOf(label)
  if (root === null) return undefined
  return { backgroundColor: `color-mix(in srgb, var(--color-chord-${root}) ${alpha}%, transparent)` }
}

/** Bars of beats; the playing beat is highlighted and kept in view; tap a beat to jump there. */
export function ChordGrid({ bars, chords, names, currentBeat, onSeekBeat, grades, loopBars = null, picking = false }: Props) {
  const box = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(1200)
  const lastUserScroll = useRef(0)

  useLayoutEffect(() => {
    const el = box.current
    if (!el) return
    const ro = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width))
    ro.observe(el)
    return () => ro.disconnect()
  }, [])

  const perRow = barsPerRow(width)
  const rows = useMemo(() => {
    const out: Bar[][] = []
    for (let i = 0; i < bars.length; i += perRow) out.push(bars.slice(i, i + perRow))
    return out
  }, [bars, perRow])
  const currentRow = rows.findIndex((row) => row.some((bar) => bar.cells.includes(currentBeat)))

  useEffect(() => {
    if (currentRow < 0 || Date.now() - lastUserScroll.current < FOLLOW_PAUSE_MS) return
    box.current
      ?.querySelector<HTMLElement>(`[data-row="${currentRow}"]`)
      ?.scrollIntoView({ block: 'center', behavior: 'smooth' })
  }, [currentRow])

  const userScrolled = () => {
    lastUserScroll.current = Date.now()
  }

  return (
    <div
      ref={box}
      className="h-full overflow-y-auto overscroll-contain pr-1"
      onWheel={userScrolled}
      onTouchMove={userScrolled}
      data-testid="chord-grid"
    >
      <div className="space-y-3 pb-24">
        {rows.map((row, r) => (
          <div key={r} data-row={r} className="grid gap-3" style={{ gridTemplateColumns: `repeat(${perRow}, minmax(0, 1fr))` }}>
            {row.map((bar, b) => {
              const index = r * perRow + b
              const inLoop = loopBars !== null && index >= loopBars.first && index <= loopBars.last
              return (
              <div
                key={b}
                data-bar={index}
                data-loop={inLoop || undefined}
                className={`flex h-20 overflow-hidden rounded-xl border bg-surface ${inLoop ? 'border-accent ring-2 ring-accent/60' : 'border-line'} ${picking ? 'cursor-pointer outline-dashed outline-1 outline-accent/50' : ''}`}
              >
                {bar.cells.map((beat, k) => {
                  if (beat === null) return <div key={k} className="flex-1" />
                  const changed = beat === 0 || chords[beat] !== chords[beat - 1]
                  const firstInBar = bar.cells.findIndex((c) => c !== null) === k
                  const current = beat === currentBeat
                  const grade = grades?.[beat] ?? null
                  return (
                    <button
                      key={k}
                      onClick={() => onSeekBeat(beat)}
                      aria-label={`Beat ${beat + 1}: ${names[beat]}${grade ? `, ${grade}` : ''}`}
                      data-grade={grade ?? undefined}
                      aria-current={current ? 'true' : undefined}
                      className={`relative flex flex-1 items-center border-l border-line/50 pl-3 text-left first:border-l-0 ${
                        current ? 'bg-accent text-accent-ink' : ''
                      }`}
                      style={current ? undefined : tint(chords[beat], changed ? 16 : 7)}
                    >
                      {grade && (
                        <span className="absolute inset-x-1 bottom-1 h-1.5 rounded-full" style={{ background: GRADE_COLOUR[grade] }} aria-hidden />
                      )}
                      {changed && !current && (
                        <span className="absolute inset-y-0 left-0 w-1" style={tint(chords[beat], 100)} aria-hidden />
                      )}
                      {(changed || firstInBar || current) && (
                        <span
                          className={`truncate text-2xl font-bold ${changed || current ? '' : 'opacity-35'}`}
                        >
                          {names[beat]}
                        </span>
                      )}
                    </button>
                  )
                })}
              </div>
              )
            })}
          </div>
        ))}
      </div>
    </div>
  )
}
