import { useImperativeHandle, useRef, type Ref } from 'react'
import type { PlayerHandle } from './types'

interface Props {
  src: string
  /** position to start from (seconds), e.g. when switching from the video */
  startAt?: number
  ref: Ref<PlayerHandle>
  onPlayingChange: (playing: boolean) => void
}

/** The analyzed audio file itself, served by the PC with HTTP Range (seeking). */
export function AudioPlayer({ src, startAt = 0, ref, onPlayingChange }: Props) {
  const audio = useRef<HTMLAudioElement>(null)

  useImperativeHandle(ref, () => ({
    getTime: () => audio.current?.currentTime ?? 0,
    isPlaying: () => !!audio.current && !audio.current.paused,
    play: () => void audio.current?.play(),
    pause: () => audio.current?.pause(),
    seek: (t) => {
      if (audio.current) audio.current.currentTime = Math.max(0, t)
    },
    setRate: (r) => {
      if (audio.current) {
        audio.current.playbackRate = r
        audio.current.preservesPitch = true
      }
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
      }}
      onPlay={() => onPlayingChange(true)}
      onPause={() => onPlayingChange(false)}
      onEnded={() => onPlayingChange(false)}
    />
  )
}
