/** Video id from a song's YouTube URL (same patterns as the server's sources/youtube.py). */
export function videoIdOf(url: string): string | null {
  const m = /(?:v=|youtu\.be\/|shorts\/|embed\/|live\/)([A-Za-z0-9_-]{11})/.exec(url)
  return m ? m[1] : null
}
