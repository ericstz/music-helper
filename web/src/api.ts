// Client for the Python server (server/src/music_helper_server/app.py). Types mirror its models.
// All paths are relative: the server serves this app, and `npm run dev` proxies /api.

export type JobState = 'queued' | 'downloading' | 'decoding' | 'chords' | 'beats' | 'done' | 'error'

export interface Job {
  id: string
  state: JobState
  progress: number | null
  title: string
  song_id: string | null
  error: string | null
}

export interface KeyInfo {
  tonic: number
  mode: 'major' | 'minor'
  name: string
  spelling: 'flat' | 'sharp'
  confidence: number
}

export interface Segment {
  start: number
  end: number
  chord: string
  simple: string
}

/** pipeline/analysis.py, schema_version 1. Times in seconds. */
export interface Analysis {
  schema_version: 1
  duration: number
  tempo_bpm: number
  beats_per_bar: number
  key: KeyInfo | null
  beats: number[]
  downbeats: number[]
  chords: string[]
  chords_simple: string[]
  segments: Segment[]
  models: Record<string, string>
}

export interface SongSummary {
  id: string
  source: 'youtube' | 'file'
  title: string
  artist: string
  thumbnail: string | null
  duration: number
  key: string | null
  tempo_bpm: number
  beats_per_bar: number
  created_at: number
}

export interface SongDetail extends SongSummary {
  source_ref: string
  transpose: number
  capo: number
  speed: number
  simplify: boolean
  audio_url: string
  analysis: Analysis
}

export interface KeyboardInfo {
  state: 'disabled' | 'disconnected' | 'connected' | 'busy' | 'error'
  port: string | null
  error: string | null
}

export interface Health {
  status: string
  version: string
  cuda: boolean
  gpu: string | null
  pending_jobs: number
  host: string
  keyboard: KeyboardInfo
}

export interface AnalyzeResponse {
  job: Job | null
  song: SongSummary | null
}

/** GET /api/search: a YouTube video (yt-dlp search on the PC). */
export interface SearchResult {
  id: string
  title: string
  channel: string
  duration: number
  thumbnail: string
  url: string
  /** already analyzed: picking it opens the song */
  in_library: boolean
}

export class ApiError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

/** Requests give up after this: with the PC on and the server stopped, Windows Firewall drops the
 * connection instead of refusing it, and the browser would wait for minutes. */
export const REQUEST_TIMEOUT_MS = 6000

async function request<T>(path: string, init?: RequestInit, timeoutMs: number | null = REQUEST_TIMEOUT_MS): Promise<T> {
  let res: Response
  try {
    res = await fetch(path, timeoutMs === null ? init : { ...init, signal: AbortSignal.timeout(timeoutMs) })
  } catch (e) {
    if (e instanceof DOMException && e.name === 'TimeoutError') throw new Error('The PC did not answer.', { cause: e })
    throw e
  }
  if (!res.ok) {
    let message = `${res.status} ${res.statusText}`
    try {
      const body: unknown = await res.json()
      const detail = (body as { detail?: unknown }).detail
      if (typeof detail === 'string') message = detail
      else if (Array.isArray(detail) && detail.length) message = String(detail[0]?.msg ?? message)
    } catch {
      /* not JSON */
    }
    throw new ApiError(res.status, message)
  }
  return (res.status === 204 ? undefined : await res.json()) as T
}

const json = (method: string, body: unknown): RequestInit => ({
  method,
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
})

export const api = {
  health: () => request<Health>('/api/health'),
  songs: () => request<SongSummary[]>('/api/songs'),
  song: (id: string) => request<SongDetail>(`/api/songs/${encodeURIComponent(id)}`),
  /** about 1 s on the PC, more when YouTube is slow */
  search: (q: string) =>
    request<SearchResult[]>(`/api/search?${new URLSearchParams({ q, limit: '12' })}`, undefined, 20000),
  analyzeLink: (url: string) => request<AnalyzeResponse>('/api/songs', json('POST', { url })),
  upload: (file: File) => {
    const form = new FormData()
    form.append('file', file)
    return request<AnalyzeResponse>('/api/songs/upload', { method: 'POST', body: form }, null) // big files
  },
  patchSong: (id: string, patch: Partial<Pick<SongDetail, 'title' | 'transpose' | 'capo' | 'speed' | 'simplify'>>) =>
    request<SongDetail>(`/api/songs/${encodeURIComponent(id)}`, json('PATCH', patch)),
  deleteSong: (id: string) => request<void>(`/api/songs/${encodeURIComponent(id)}`, { method: 'DELETE' }),
}

/** SWR fetcher: the key is the API path. */
export const fetcher = <T,>(path: string): Promise<T> => request<T>(path)

/** Follow a job's Server-Sent Events until done/error. Returns a function that stops listening. */
export function watchJob(id: string, onUpdate: (job: Job) => void): () => void {
  const source = new EventSource(`/api/jobs/${encodeURIComponent(id)}/events`)
  source.onmessage = (e: MessageEvent<string>) => {
    const job = JSON.parse(e.data) as Job
    onUpdate(job)
    if (job.state === 'done' || job.state === 'error') source.close()
  }
  return () => source.close()
}
