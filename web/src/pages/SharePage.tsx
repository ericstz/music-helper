import { AlertCircle, ArrowLeft, Loader2 } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { api, ApiError, type Job } from '../api'
import { JobRow } from '../components/JobRow'
import { hasYouTubeLink } from '../format'
import { go } from '../router'

/** Something was shared to Music Helper (from the YouTube app): analyze it, then open the song. */
export function SharePage({ text }: { text: string }) {
  const [job, setJob] = useState<Job | null>(null)
  const [failure, setFailure] = useState<string | null>(null)
  const started = useRef<string | null>(null)
  const usable = hasYouTubeLink(text)
  const error = usable ? failure : 'No YouTube link in what was shared.'

  useEffect(() => {
    if (!usable || started.current === text) return // StrictMode runs effects twice: post once
    started.current = text
    api
      .analyzeLink(text)
      .then((r) => {
        if (r.song) go.song(r.song.id, { replace: true })
        else if (r.job) setJob(r.job)
      })
      .catch((e: unknown) =>
        setFailure(e instanceof ApiError ? e.message : 'The PC did not answer. Is the server running?'),
      )
  }, [text, usable])

  return (
    <section className="mx-auto max-w-2xl space-y-5 pt-6" aria-live="polite">
      <h2 className="text-2xl font-semibold">Getting the chords…</h2>
      {!job && !error && (
        <p className="flex items-center gap-3 text-muted">
          <Loader2 className="animate-spin" aria-hidden /> Sending the link to the PC
        </p>
      )}
      {job && (
        <ul>
          <JobRow
            initial={job}
            onDone={(j) => j.song_id && go.song(j.song_id, { replace: true })}
            onDismiss={go.library}
          />
        </ul>
      )}
      {error && (
        <p className="flex items-center gap-3 text-danger">
          <AlertCircle aria-hidden /> {error}
        </p>
      )}
      <button onClick={go.library} className="inline-flex items-center gap-2 text-muted hover:text-ink">
        <ArrowLeft size={18} aria-hidden /> Library
      </button>
    </section>
  )
}
