/** What the song view needs from a player (HTML audio or the YouTube IFrame player). */
export interface PlayerHandle {
  /** Current position in seconds (same timeline as the analysis). */
  getTime(): number
  isPlaying(): boolean
  play(): void
  pause(): void
  seek(seconds: number): void
  setRate(rate: number): void
}

export type PlayerMode = 'video' | 'audio'
