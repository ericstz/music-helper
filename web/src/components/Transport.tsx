import { Pause, Play, RotateCcw, Tv, Volume2 } from 'lucide-react'
import { formatDuration } from '../format'
import type { PlayerMode } from '../player/types'

interface Props {
  playing: boolean
  time: number
  duration: number
  mode: PlayerMode
  videoAvailable: boolean
  onToggle: () => void
  onSeek: (seconds: number) => void
  onBack: () => void
  onMode: (mode: PlayerMode) => void
}

export function Transport({ playing, time, duration, mode, videoAvailable, onToggle, onSeek, onBack, onMode }: Props) {
  return (
    <div className="flex items-center gap-4 rounded-2xl border border-line bg-surface px-4 py-3">
      <button
        onClick={onToggle}
        className="grid size-14 shrink-0 place-items-center rounded-full bg-accent text-accent-ink"
        aria-label={playing ? 'Pause' : 'Play'}
      >
        {playing ? <Pause size={28} aria-hidden /> : <Play size={28} className="translate-x-0.5" aria-hidden />}
      </button>
      <button onClick={onBack} className="rounded-lg p-2 text-muted hover:text-ink" aria-label="Back 5 seconds">
        <RotateCcw aria-hidden />
      </button>
      <span className="w-12 text-right tabular-nums text-muted">{formatDuration(time)}</span>
      <input
        type="range"
        min={0}
        max={Math.max(1, duration)}
        step={0.1}
        value={Math.min(time, duration)}
        onChange={(e) => onSeek(Number(e.target.value))}
        className="h-2 flex-1 accent-(--color-accent)"
        aria-label="Position"
      />
      <span className="w-12 tabular-nums text-muted">{formatDuration(duration)}</span>
      {videoAvailable && (
        <div className="flex rounded-lg border border-line" role="group" aria-label="Player">
          <button
            onClick={() => onMode('video')}
            aria-pressed={mode === 'video'}
            className={`flex items-center gap-1 rounded-l-lg px-3 py-2 ${mode === 'video' ? 'bg-surface-2 text-ink' : 'text-muted'}`}
          >
            <Tv size={18} aria-hidden /> Video
          </button>
          <button
            onClick={() => onMode('audio')}
            aria-pressed={mode === 'audio'}
            className={`flex items-center gap-1 rounded-r-lg px-3 py-2 ${mode === 'audio' ? 'bg-surface-2 text-ink' : 'text-muted'}`}
          >
            <Volume2 size={18} aria-hidden /> Audio
          </button>
        </div>
      )}
    </div>
  )
}
