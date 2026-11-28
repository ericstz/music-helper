import { Check, FolderOpen, Link2, Loader2, Search, X } from 'lucide-react'
import { useRef, useState, type FormEvent } from 'react'
import { api, ApiError, type AnalyzeResponse, type SearchResult } from '../api'
import { formatDuration, hasYouTubeLink } from '../format'

interface Props {
  /** A job was started, or the song already exists (response.song). */
  onSubmitted: (response: AnalyzeResponse) => void
}

interface Found {
  query: string
  results: SearchResult[]
}

const failure = (e: unknown) => (e instanceof ApiError ? e.message : 'The PC did not answer. Is the server running?')

/** Search YouTube by name, paste a YouTube link (or any shared text containing one), or pick an audio file. */
export function AddSong({ onSubmitted }: Props) {
  const [text, setText] = useState('')
  const [busy, setBusy] = useState<'link' | 'search' | string | null>(null) // string: a result's id
  const [error, setError] = useState<string | null>(null)
  const [found, setFound] = useState<Found | null>(null)
  const fileInput = useRef<HTMLInputElement>(null)
  const input = useRef<HTMLInputElement>(null)
  const isLink = hasYouTubeLink(text)

  async function run(what: string, call: () => Promise<AnalyzeResponse>) {
    setBusy(what)
    setError(null)
    try {
      onSubmitted(await call())
      setText('')
      setFound(null)
    } catch (e) {
      setError(failure(e))
    } finally {
      setBusy(null)
    }
  }

  async function search(query: string) {
    setBusy('search')
    setError(null)
    try {
      setFound({ query, results: await api.search(query) })
    } catch (e) {
      setError(failure(e))
    } finally {
      setBusy(null)
    }
  }

  function submit(e: FormEvent) {
    e.preventDefault()
    const query = text.trim()
    if (isLink) void run('link', () => api.analyzeLink(text))
    else if (query.length >= 2) {
      input.current?.blur() // hide the on-screen keyboard: the results are below it
      void search(query)
    }
    else setError('Type a song name, or paste a YouTube link.')
  }

  return (
    <section className="rounded-2xl border border-line bg-surface p-6" aria-labelledby="add-title">
      <h2 id="add-title" className="text-2xl font-semibold">
        Get the chords of a song
      </h2>
      <p className="mt-1 text-muted">Search YouTube, paste a link, or share a video to Music Helper from the YouTube app.</p>
      <form onSubmit={submit} className="mt-5 flex flex-wrap gap-3">
        <label className="flex min-w-72 flex-1 items-center gap-3 rounded-xl border border-line bg-surface-2 px-4 focus-within:border-accent">
          {isLink ? <Link2 className="shrink-0 text-muted" aria-hidden /> : <Search className="shrink-0 text-muted" aria-hidden />}
          <input
            ref={input}
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="Song, artist or YouTube link"
            aria-label="Song name or YouTube link"
            className="h-14 w-full bg-transparent text-lg outline-none placeholder:text-muted/60"
            autoComplete="off"
            enterKeyHint={isLink ? 'go' : 'search'}
          />
        </label>
        <button
          type="submit"
          disabled={busy !== null || !text.trim()}
          className="inline-flex h-14 items-center gap-2 rounded-xl bg-accent px-6 text-lg font-semibold text-accent-ink disabled:opacity-40"
        >
          {(busy === 'link' || busy === 'search') && <Loader2 className="animate-spin" size={20} aria-hidden />}
          {isLink ? 'Get chords' : 'Search'}
        </button>
        <button
          type="button"
          disabled={busy !== null}
          onClick={() => fileInput.current?.click()}
          className="inline-flex h-14 items-center gap-2 rounded-xl border border-line bg-surface-2 px-5 text-lg disabled:opacity-40"
        >
          <FolderOpen size={20} aria-hidden /> Audio file
        </button>
        <input
          ref={fileInput}
          type="file"
          accept="audio/*,video/mp4,video/webm"
          className="hidden"
          data-testid="file-input"
          onChange={(e) => {
            const file = e.target.files?.[0]
            e.target.value = ''
            if (file) void run('file', () => api.upload(file))
          }}
        />
      </form>
      {error && (
        <p role="alert" className="mt-3 text-danger">
          {error}
        </p>
      )}
      {found && (
        <SearchResults
          found={found}
          busy={busy}
          onPick={(r) => void run(r.id, () => api.analyzeLink(r.url))}
          onClose={() => setFound(null)}
        />
      )}
    </section>
  )
}

interface ResultsProps {
  found: Found
  busy: string | null
  onPick: (r: SearchResult) => void
  onClose: () => void
}

function SearchResults({ found, busy, onPick, onClose }: ResultsProps) {
  return (
    <div className="mt-5">
      <div className="flex items-center justify-between gap-3">
        <h3 className="text-muted">
          {found.results.length ? (
            <>
              YouTube results for <i>{found.query}</i>
            </>
          ) : (
            <>
              Nothing found on YouTube for <i>{found.query}</i>.
            </>
          )}
        </h3>
        <button onClick={onClose} className="rounded-lg p-2 text-muted hover:text-ink" aria-label="Close the results">
          <X size={20} aria-hidden />
        </button>
      </div>
      <ul className="mt-2 grid gap-2 lg:grid-cols-2" aria-label="YouTube results">
        {found.results.map((r) => (
          <li key={r.id}>
            <button
              onClick={() => onPick(r)}
              disabled={busy !== null}
              aria-label={r.in_library ? `Open ${r.title}` : `Get the chords of ${r.title}`}
              className="flex w-full items-center gap-4 rounded-xl p-2 text-left hover:bg-surface-2 disabled:opacity-60"
            >
              <div className="relative aspect-video w-36 shrink-0 overflow-hidden rounded-lg bg-surface-2">
                <img src={r.thumbnail} alt="" loading="lazy" className="size-full object-cover" />
                <span className="absolute right-1 bottom-1 rounded bg-black/75 px-1.5 text-sm text-white">
                  {formatDuration(r.duration)}
                </span>
                {busy === r.id && (
                  <span className="absolute inset-0 grid place-items-center bg-black/50">
                    <Loader2 className="animate-spin text-white" size={28} aria-hidden />
                  </span>
                )}
              </div>
              <div className="min-w-0">
                <p className="line-clamp-2 font-semibold leading-snug">{r.title}</p>
                <p className="truncate text-muted">{r.channel}</p>
                {r.in_library && (
                  <p className="mt-0.5 flex items-center gap-1 text-sm text-accent">
                    <Check size={14} aria-hidden /> In your library
                  </p>
                )}
              </div>
            </button>
          </li>
        ))}
      </ul>
    </div>
  )
}
