import { useEffect, useRef, useState, type RefObject } from 'react'
import { beatIndexAt } from '../music/grid'
import type { PlayerHandle } from './types'

/** Follows the player every animation frame; re-renders only when the beat changes, and the
 * displayed time at most 4 times per second. */
export function usePlaybackClock(player: RefObject<PlayerHandle | null>, beats: number[]) {
  const [beatIndex, setBeatIndex] = useState(-1)
  const [time, setTime] = useState(0)
  const lastBeat = useRef(-1)
  const lastTick = useRef(0)

  useEffect(() => {
    let frame = 0
    const tick = (now: number) => {
      const t = player.current?.getTime() ?? 0
      const b = beatIndexAt(beats, t)
      if (b !== lastBeat.current) {
        lastBeat.current = b
        setBeatIndex(b)
      }
      if (now - lastTick.current > 250) {
        lastTick.current = now
        setTime(t)
      }
      frame = requestAnimationFrame(tick)
    }
    frame = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(frame)
  }, [player, beats])

  return { beatIndex, time }
}
