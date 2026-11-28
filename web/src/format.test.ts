import { describe, expect, it, vi } from 'vitest'
import { formatDuration, hasYouTubeLink, jobFraction, jobLabel, songMeta } from './format'
import { parseHash } from './router'

describe('format', () => {
  it('formats durations', () => {
    expect(formatDuration(213.1)).toBe('3:33')
    expect(formatDuration(59.6)).toBe('1:00')
    expect(formatDuration(0)).toBe('0:00')
  })

  it('labels job states for people', () => {
    expect(jobLabel({ state: 'downloading', progress: 0.354, error: null })).toBe('Downloading 35%')
    expect(jobLabel({ state: 'chords', progress: null, error: null })).toBe('Recognizing chords…')
    expect(jobLabel({ state: 'error', progress: null, error: 'This video is private.' })).toBe('This video is private.')
  })

  it('progress only moves forward through the stages', () => {
    const order = ['queued', 'downloading', 'decoding', 'chords', 'beats', 'done'] as const
    const values = order.map((state) => jobFraction({ state, progress: state === 'downloading' ? 1 : null }))
    expect([...values].sort((a, b) => a - b)).toEqual(values)
  })

  it('summarizes a song', () => {
    expect(songMeta({ key: 'Ab major', tempo_bpm: 113.63, beats_per_bar: 4, duration: 213.1 })).toBe(
      'Ab major · 114 BPM · 4/4 · 3:33',
    )
    expect(songMeta({ key: null, tempo_bpm: 90, beats_per_bar: 3, duration: 60 })).toBe('90 BPM · 3/4 · 1:00')
  })

  it('finds YouTube links in shared text', () => {
    expect(hasYouTubeLink('Check this https://youtu.be/dQw4w9WgXcQ?si=x')).toBe(true)
    expect(hasYouTubeLink('https://www.youtube.com/watch?feature=share&v=dQw4w9WgXcQ')).toBe(true)
    expect(hasYouTubeLink('https://music.youtube.com/watch?v=dQw4w9WgXcQ')).toBe(true)
    expect(hasYouTubeLink('https://example.com/watch?v=abc')).toBe(false)
  })
})

describe('router', () => {
  it('parses hashes', () => {
    expect(parseHash('')).toEqual({ name: 'library' })
    expect(parseHash('#/')).toEqual({ name: 'library' })
    expect(parseHash('#/song/yt-dQw4w9WgXcQ')).toEqual({ name: 'song', id: 'yt-dQw4w9WgXcQ' })
  })
})

describe('requests', () => {
  it('give up when the PC does not answer', async () => {
    const { api } = await import('./api')
    const fetch = vi.spyOn(globalThis, 'fetch').mockImplementation((_input, init) => {
      expect(init?.signal).toBeInstanceOf(AbortSignal) // AbortSignal.timeout(REQUEST_TIMEOUT_MS)
      return Promise.reject(new DOMException('signal timed out', 'TimeoutError'))
    })
    await expect(api.health()).rejects.toThrow('The PC did not answer.')
    fetch.mockRestore()
  })
})
