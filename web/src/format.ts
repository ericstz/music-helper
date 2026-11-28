import type { Job, SongSummary } from './api'

export function formatDuration(seconds: number): string {
  const s = Math.max(0, Math.round(seconds))
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`
}

/** What a job is doing, in words for the user. */
export function jobLabel(job: Pick<Job, 'state' | 'progress' | 'error'>): string {
  switch (job.state) {
    case 'queued':
      return 'Waiting…'
    case 'downloading':
      return job.progress != null ? `Downloading ${Math.round(job.progress * 100)}%` : 'Downloading…'
    case 'decoding':
      return 'Reading the audio…'
    case 'chords':
      return 'Recognizing chords…'
    case 'beats':
      return 'Finding the beat and bars…'
    case 'done':
      return 'Ready'
    case 'error':
      return job.error ?? 'Something went wrong'
  }
}

/** Rough overall progress 0..1 for a progress bar (download counts for half). */
export function jobFraction(job: Pick<Job, 'state' | 'progress'>): number {
  switch (job.state) {
    case 'queued':
      return 0.02
    case 'downloading':
      return 0.05 + 0.45 * (job.progress ?? 0)
    case 'decoding':
      return 0.55
    case 'chords':
      return 0.7
    case 'beats':
      return 0.85
    case 'done':
    case 'error':
      return 1
  }
}

/** "Ab major · 114 BPM · 4/4 · 3:33" */
export function songMeta(s: Pick<SongSummary, 'key' | 'tempo_bpm' | 'beats_per_bar' | 'duration'>): string {
  return [s.key, `${Math.round(s.tempo_bpm)} BPM`, `${s.beats_per_bar}/4`, formatDuration(s.duration)]
    .filter(Boolean)
    .join(' · ')
}

/** A YouTube link somewhere in pasted / shared text (same rules as the server's video_id). */
export function hasYouTubeLink(text: string): boolean {
  return /(youtube\.com\/(watch\?(.*&)?v=|shorts\/|embed\/|live\/)|youtu\.be\/)[A-Za-z0-9_-]{11}/.test(text)
}
