import { ArrowLeft } from 'lucide-react'
import useSWR from 'swr'
import { fetcher, type SongDetail } from '../api'
import { songMeta } from '../format'
import { go } from '../router'

/** Placeholder until story D2 (player synced with the chord grid). */
export function SongPage({ id }: { id: string }) {
  const { data: song, error } = useSWR<SongDetail>(`/api/songs/${encodeURIComponent(id)}`, fetcher)
  return (
    <div className="space-y-6">
      <button onClick={go.library} className="inline-flex items-center gap-2 text-muted hover:text-ink">
        <ArrowLeft aria-hidden /> Library
      </button>
      {error && <p className="text-danger">{String(error.message ?? error)}</p>}
      {song && (
        <header>
          <h2 className="text-3xl font-semibold">{song.title}</h2>
          <p className="mt-1 text-lg text-muted">
            {[song.artist, songMeta(song)].filter(Boolean).join(' · ')}
          </p>
          <p className="mt-6 text-muted">
            {song.analysis.beats.length} beats, {song.analysis.downbeats.length} bars analyzed. The player and
            chord grid arrive with story D2.
          </p>
        </header>
      )}
    </div>
  )
}
