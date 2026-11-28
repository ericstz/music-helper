import { useState } from 'react'
import useSWR from 'swr'
import { api, fetcher, type AnalyzeResponse, type Job, type SongSummary } from '../api'
import { AddSong } from '../components/AddSong'
import { JobRow } from '../components/JobRow'
import { SongCard } from '../components/SongCard'
import { go } from '../router'

export function LibraryPage() {
  const { data: songs, error, mutate } = useSWR<SongSummary[]>('/api/songs', fetcher)
  const [jobs, setJobs] = useState<Job[]>([])

  function submitted(r: AnalyzeResponse) {
    if (r.song) {
      go.song(r.song.id) // analyzed before: open it straight away
    } else if (r.job) {
      const job = r.job
      setJobs((js) => (js.some((j) => j.id === job.id) ? js : [job, ...js]))
    }
  }

  async function remove(id: string) {
    await api.deleteSong(id)
    await mutate((list) => list?.filter((s) => s.id !== id), { revalidate: true })
  }

  return (
    <div className="space-y-8">
      <AddSong onSubmitted={submitted} />

      {jobs.length > 0 && (
        <ul className="space-y-3" aria-label="Songs being analyzed">
          {jobs.map((j) => (
            <JobRow
              key={j.id}
              initial={j}
              onDone={(done) => {
                void mutate()
                if (done.song_id) go.song(done.song_id) // open the chord sheet as soon as it is ready
              }}
              onDismiss={() => setJobs((js) => js.filter((x) => x.id !== j.id))}
            />
          ))}
        </ul>
      )}

      <section aria-labelledby="library-title">
        <h2 id="library-title" className="mb-4 text-2xl font-semibold">
          Your songs
        </h2>
        {error && <p className="text-danger">Could not load the library: {String(error.message ?? error)}</p>}
        {songs && songs.length === 0 && (
          <p className="text-muted">No songs yet. Paste a YouTube link above to get the first chord sheet.</p>
        )}
        <ul className="grid grid-cols-[repeat(auto-fill,minmax(18rem,1fr))] gap-5">
          {songs?.map((s) => (
            <SongCard key={s.id} song={s} onOpen={() => go.song(s.id)} onDelete={() => void remove(s.id)} />
          ))}
        </ul>
      </section>
    </div>
  )
}
