import { Music, Trash2 } from 'lucide-react'
import { useState } from 'react'
import type { SongSummary } from '../api'
import { songMeta } from '../format'

interface Props {
  song: SongSummary
  onOpen: () => void
  onDelete: () => void
}

export function SongCard({ song, onOpen, onDelete }: Props) {
  const [confirming, setConfirming] = useState(false)
  return (
    <li className="group overflow-hidden rounded-2xl border border-line bg-surface">
      <button onClick={onOpen} className="block w-full text-left" aria-label={`Open ${song.title}`}>
        <div className="relative aspect-video bg-surface-2">
          {song.thumbnail ? (
            <img src={song.thumbnail} alt="" loading="lazy" className="size-full object-cover" />
          ) : (
            <Music className="absolute inset-0 m-auto size-12 text-muted" aria-hidden />
          )}
        </div>
        <div className="px-4 pt-3">
          <h3 className="line-clamp-2 text-lg font-semibold leading-snug">{song.title}</h3>
          {song.artist && <p className="truncate text-muted">{song.artist}</p>}
        </div>
      </button>
      <div className="flex items-center gap-2 px-4 pt-1 pb-3">
        <p className="flex-1 truncate text-sm text-muted">{songMeta(song)}</p>
        {confirming ? (
          <span className="flex items-center gap-1 text-sm">
            <button onClick={onDelete} className="rounded-lg bg-danger/15 px-3 py-1.5 font-medium text-danger">
              Delete
            </button>
            <button onClick={() => setConfirming(false)} className="rounded-lg px-3 py-1.5 text-muted">
              Keep
            </button>
          </span>
        ) : (
          <button
            onClick={() => setConfirming(true)}
            className="rounded-lg p-2 text-muted hover:text-danger"
            aria-label={`Delete ${song.title}`}
          >
            <Trash2 size={18} aria-hidden />
          </button>
        )}
      </div>
    </li>
  )
}
