// Beat grid layout and time lookups for the song view.

/** One bar of the grid: beat indices, null for empty slots (pickup bar padding / short last bar). */
export interface Bar {
  cells: (number | null)[]
  pickup: boolean
}

/** Bars from the analysis' downbeat indices. Beats before the first downbeat form a pickup bar,
 * right-aligned like on a lead sheet. */
export function buildBars(nBeats: number, downbeats: number[], beatsPerBar: number): Bar[] {
  const range = (a: number, b: number) => Array.from({ length: Math.max(0, b - a) }, (_, k) => a + k)
  const starts = [...new Set(downbeats)].filter((i) => i >= 0 && i < nBeats).sort((a, b) => a - b)
  if (starts.length === 0) {
    const bars: Bar[] = []
    for (let s = 0; s < nBeats; s += beatsPerBar) bars.push({ cells: range(s, Math.min(nBeats, s + beatsPerBar)), pickup: false })
    return bars
  }
  const bars: Bar[] = []
  if (starts[0] > 0) {
    const beats = range(0, starts[0])
    const pad = Math.max(0, beatsPerBar - beats.length)
    bars.push({ cells: [...Array<null>(pad).fill(null), ...beats], pickup: true })
  }
  starts.forEach((s, k) => {
    const end = k + 1 < starts.length ? starts[k + 1] : nBeats
    const cells: (number | null)[] = range(s, end)
    while (cells.length < beatsPerBar) cells.push(null)
    bars.push({ cells, pickup: false })
  })
  return bars
}

/** Index of the beat being played at time t (last beat <= t), or -1 before the first beat. */
export function beatIndexAt(beats: number[], t: number): number {
  let lo = 0
  let hi = beats.length - 1
  if (hi < 0 || t < beats[0]) return -1
  while (lo < hi) {
    const mid = (lo + hi + 1) >> 1
    if (beats[mid] <= t) lo = mid
    else hi = mid - 1
  }
  return lo
}

/** Index of the next beat whose chord differs from beat i's, or -1. */
export function nextChange(chords: string[], i: number): number {
  const from = Math.max(0, i)
  const current = chords[from]
  for (let k = from + 1; k < chords.length; k++) if (chords[k] !== current) return k
  return -1
}

/** Bars per grid row for a container width (px): roomy cells for names like "Ebmaj7". */
export function barsPerRow(widthPx: number): number {
  return Math.max(1, Math.min(4, Math.floor(widthPx / 300)))
}
