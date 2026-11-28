import { useEffect, useImperativeHandle, useRef, type Ref } from 'react'
import type { PlayerHandle } from './types'

interface Props {
  src: string
  /** position to start from (seconds), e.g. when switching from the video */
  startAt?: number
  /** playback rate (pitch kept) */
  rate?: number
  ref: Ref<PlayerHandle>
  onPlayingChange: (playing: boolean) => void
}

/** The analyzed audio file itself, served by the PC with HTTP Range (seeking). */
export function AudioPlayer({ src, startAt = 0, rate = 1, ref, onPlayingChange }: Props) {
  const audio = useRef<HTMLAudioElement>(null)
  const applyRate = (el: HTMLAudioElement | null) => {
    if (!el) return
    el.preservesPitch = true
    el.playbackRate = rate
  }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => applyRate(audio.current), [rate])

  useImperativeHandle(ref, () => ({
    getTime: () => audio.current?.currentTime ?? 0,
    isPlaying: () => !!audio.current && !audio.current.paused,
    play: () => void audio.current?.play(),
    pause: () => audio.current?.pause(),
    seek: (t) => {
      if (audio.current) audio.current.currentTime = Math.max(0, t)
    },
  }))

  return (
    <audio
      ref={audio}
      src={src}
      preload="auto"
      data-testid="audio-player"
      onLoadedMetadata={(e) => {
        if (startAt > 0) e.currentTarget.currentTime = startAt
        applyRate(e.currentTarget)
      }}
      onPlay={() => onPlayingChange(true)}
      onPause={() => onPlayingChange(false)}
      onEnded={() => onPlayingChange(false)}
    />
  )
}
