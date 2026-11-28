import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { api, ApiError, type SongSummary } from '../api'
import { AddSong } from './AddSong'
import { SongCard } from './SongCard'

afterEach(() => vi.restoreAllMocks())

describe('AddSong', () => {
  it('sends a shared text containing a link', async () => {
    const response = { job: { id: 'j1', state: 'queued' as const, progress: null, title: '', song_id: null, error: null }, song: null }
    const spy = vi.spyOn(api, 'analyzeLink').mockResolvedValue(response)
    const onSubmitted = vi.fn()
    render(<AddSong onSubmitted={onSubmitted} />)
    await userEvent.type(screen.getByLabelText('YouTube link'), 'Listen https://youtu.be/dQw4w9WgXcQ')
    await userEvent.click(screen.getByRole('button', { name: /get chords/i }))
    expect(spy).toHaveBeenCalledWith('Listen https://youtu.be/dQw4w9WgXcQ')
    expect(onSubmitted).toHaveBeenCalledWith(response)
    expect(screen.getByLabelText('YouTube link')).toHaveValue('')
  })

  it('refuses text without a link, and shows server errors', async () => {
    const spy = vi.spyOn(api, 'analyzeLink').mockRejectedValue(new ApiError(422, 'No YouTube link found in the text.'))
    render(<AddSong onSubmitted={vi.fn()} />)
    await userEvent.type(screen.getByLabelText('YouTube link'), 'hello')
    await userEvent.click(screen.getByRole('button', { name: /get chords/i }))
    expect(screen.getByRole('alert')).toHaveTextContent('Paste a YouTube link')
    expect(spy).not.toHaveBeenCalled()

    await userEvent.clear(screen.getByLabelText('YouTube link'))
    await userEvent.type(screen.getByLabelText('YouTube link'), 'https://youtu.be/dQw4w9WgXcQ')
    await userEvent.click(screen.getByRole('button', { name: /get chords/i }))
    expect(await screen.findByRole('alert')).toHaveTextContent('No YouTube link found in the text.')
  })

  it('uploads a picked file', async () => {
    const spy = vi.spyOn(api, 'upload').mockResolvedValue({ job: null, song: null })
    render(<AddSong onSubmitted={vi.fn()} />)
    const file = new File(['RIFF'], 'song.wav', { type: 'audio/wav' })
    await userEvent.upload(screen.getByTestId('file-input'), file)
    expect(spy).toHaveBeenCalledWith(file)
  })
})

describe('SongCard', () => {
  const song: SongSummary = {
    id: 'yt-x', source: 'youtube', title: 'Never Gonna Give You Up', artist: 'Rick Astley', thumbnail: null,
    duration: 213, key: 'Ab major', tempo_bpm: 113.6, beats_per_bar: 4, created_at: 0,
  }

  it('shows the summary and asks before deleting', async () => {
    const onDelete = vi.fn()
    const onOpen = vi.fn()
    render(<SongCard song={song} onOpen={onOpen} onDelete={onDelete} />)
    expect(screen.getByText('Ab major · 114 BPM · 4/4 · 3:33')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /delete never gonna/i }))
    expect(onDelete).not.toHaveBeenCalled()
    await userEvent.click(screen.getByRole('button', { name: 'Delete' }))
    expect(onDelete).toHaveBeenCalledOnce()
    await userEvent.click(screen.getByRole('button', { name: /open never gonna/i }))
    expect(onOpen).toHaveBeenCalledOnce()
  })
})

describe('StatusPill', () => {
  it('reloads the other data when the PC comes back', async () => {
    const { default: useSWR, SWRConfig } = await import('swr')
    const { StatusPill } = await import('./StatusPill')
    const { fetcher } = await import('../api')
    let up = false
    let songsLoads = 0
    vi.spyOn(globalThis, 'fetch').mockImplementation((input) => {
      const path = String(input)
      if (path === '/api/songs') songsLoads += 1
      if (!up) return Promise.reject(new TypeError('Failed to fetch'))
      const body = path === '/api/health' ? { gpu: 'NVIDIA GeForce RTX 5080', pending_jobs: 0 } : []
      return Promise.resolve(new Response(JSON.stringify(body), { status: 200 }))
    })
    function Songs() {
      useSWR('/api/songs', fetcher, { shouldRetryOnError: false })
      return null
    }
    render(
      <SWRConfig value={{ provider: () => new Map(), dedupingInterval: 0 }}>
        <StatusPill />
        <Songs />
      </SWRConfig>,
    )
    expect(await screen.findByText('PC offline')).toBeInTheDocument()
    const before = songsLoads
    up = true
    expect(await screen.findByText('RTX 5080', {}, { timeout: 7000 })).toBeInTheDocument()
    await waitFor(() => expect(songsLoads).toBeGreaterThan(before))
  }, 10000)
})
