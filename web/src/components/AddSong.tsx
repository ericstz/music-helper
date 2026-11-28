import { FolderOpen, Link2, Loader2 } from 'lucide-react'
import { useRef, useState, type FormEvent } from 'react'
import { api, ApiError, type AnalyzeResponse } from '../api'
import { hasYouTubeLink } from '../format'

interface Props {
  /** A job was started, or the song already exists (response.song). */
  onSubmitted: (response: AnalyzeResponse) => void
}

/** Paste a YouTube link (or any shared text containing one), or pick an audio file. */
export function AddSong({ onSubmitted }: Props) {
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const fileInput = useRef<HTMLInputElement>(null)

  async function run(call: () => Promise<AnalyzeResponse>) {
    setBusy(true)
    setError(null)
    try {
      onSubmitted(await call())
      setText('')
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'The PC did not answer. Is the server running?')
    } finally {
      setBusy(false)
    }
  }

  function submit(e: FormEvent) {
    e.preventDefault()
    if (!hasYouTubeLink(text)) {
      setError('Paste a YouTube link (youtube.com/watch?v=… or youtu.be/…).')
      return
    }
    void run(() => api.analyzeLink(text))
  }

  return (
    <section className="rounded-2xl border border-line bg-surface p-6" aria-labelledby="add-title">
      <h2 id="add-title" className="text-2xl font-semibold">
        Get the chords of a song
      </h2>
      <p className="mt-1 text-muted">Paste a YouTube link, or share it to Music Helper from the YouTube app.</p>
      <form onSubmit={submit} className="mt-5 flex flex-wrap gap-3">
        <label className="flex min-w-72 flex-1 items-center gap-3 rounded-xl border border-line bg-surface-2 px-4 focus-within:border-accent">
          <Link2 className="shrink-0 text-muted" aria-hidden />
          <input
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="https://youtu.be/…"
            aria-label="YouTube link"
            className="h-14 w-full bg-transparent text-lg outline-none placeholder:text-muted/60"
            autoComplete="off"
            inputMode="url"
          />
        </label>
        <button
          type="submit"
          disabled={busy || !text.trim()}
          className="inline-flex h-14 items-center gap-2 rounded-xl bg-accent px-6 text-lg font-semibold text-accent-ink disabled:opacity-40"
        >
          {busy && <Loader2 className="animate-spin" size={20} aria-hidden />}
          Get chords
        </button>
        <button
          type="button"
          disabled={busy}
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
            if (file) void run(() => api.upload(file))
          }}
        />
      </form>
      {error && (
        <p role="alert" className="mt-3 text-danger">
          {error}
        </p>
      )}
    </section>
  )
}
