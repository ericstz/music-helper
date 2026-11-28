import { render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { api, type AnalyzeResponse, type SongSummary } from '../api'
import { go, parseHash } from '../router'
import { SharePage } from './SharePage'

describe('share route', () => {
  it('keeps what the YouTube app shares', () => {
    expect(parseHash('#/share?title=Song&text=Watch+https%3A%2F%2Fyoutu.be%2FdQw4w9WgXcQ')).toEqual({
      name: 'share',
      text: 'Song Watch https://youtu.be/dQw4w9WgXcQ',
    })
    expect(parseHash('#/share?url=https%3A%2F%2Fwww.youtube.com%2Fwatch%3Fv%3Dabc')).toEqual({
      name: 'share',
      text: 'https://www.youtube.com/watch?v=abc',
    })
    expect(parseHash('#/share')).toEqual({ name: 'share', text: '' })
    expect(parseHash('#/song/yt-1')).toEqual({ name: 'song', id: 'yt-1' })
  })
})

describe('SharePage', () => {
  afterEach(() => {
    vi.restoreAllMocks()
    window.location.hash = ''
  })

  it('opens a song that is already in the library, replacing the share page', async () => {
    const song = { id: 'yt-dQw4w9WgXcQ' } as SongSummary
    const analyze = vi.spyOn(api, 'analyzeLink').mockResolvedValue({ song, job: null } as AnalyzeResponse)
    const open = vi.spyOn(go, 'song').mockImplementation(() => {})
    render(<SharePage text="Never Gonna https://youtu.be/dQw4w9WgXcQ" />)
    await waitFor(() => expect(open).toHaveBeenCalledWith('yt-dQw4w9WgXcQ', { replace: true }))
    expect(analyze).toHaveBeenCalledTimes(1)
  })

  it('says so when nothing usable was shared', async () => {
    const analyze = vi.spyOn(api, 'analyzeLink')
    render(<SharePage text="just some words" />)
    expect(await screen.findByText('No YouTube link in what was shared.')).toBeInTheDocument()
    expect(analyze).not.toHaveBeenCalled()
  })
})
