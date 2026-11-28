// Keeps playback inside the A-B loop (story F2): at the loop's end, `onWrap` runs (grading, speed
// ramp), then playback jumps back to its start.
import { useEffect, useRef, type RefObject } from 'react'
import type { PlayerHandle } from '../player/types'

const TICK_MS = 20

export function useLoop(
  times: { start: number; end: number } | null,
  player: RefObject<PlayerHandle | null>,
  onWrap: () => void,
): void {
  const wrap = useRef(onWrap)
  useEffect(() => {
    wrap.current = onWrap
  }, [onWrap])

  const start = times?.start ?? null
  const end = times?.end ?? null
  useEffect(() => {
    if (start === null || end === null) return
    const timer = window.setInterval(() => {
      const p = player.current
      if (!p || !p.isPlaying()) return
      const t = p.getTime()
      if (t >= end || t < start - 0.25) {
        // past the end (a pass), or a seek out of the loop: back to its start
        if (t >= end && t < end + 0.5) wrap.current()
        p.seek(start)
      }
    }, TICK_MS)
    return () => window.clearInterval(timer)
  }, [start, end, player])
}
