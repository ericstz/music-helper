import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { api, ApiError, type SearchResult, type SongSummary } from '../api'
import { AddSong } from './AddSong'
import { SongCard } from './SongCard'

afterEach(() => vi.restoreAllMocks())

describe('AddSong', () => {
  it('sends a shared text containing a link', async () => {
    const response = { job: { id: 'j1', state: 'queued' as const, progress: null, title: '', song_id: null, error: null }, song: null }
    const spy = vi.spyOn(api, 'analyzeLink').mockResolvedValue(response)
    const onSubmitted = vi.fn()
    render(<AddSong onSubmitted={onSubmitted} />)
    await userEvent.type(screen.getByLabelText('Song name or YouTube link'), 'Listen https://youtu.be/dQw4w9WgXcQ')
    await userEvent.click(screen.getByRole('button', { name: /get chords/i }))
    expect(spy).toHaveBeenCalledWith('Listen https://youtu.be/dQw4w9WgXcQ')
    expect(onSubmitted).toHaveBeenCalledWith(response)
    expect(screen.getByLabelText('Song name or YouTube link')).toHaveValue('')
  })

  it('shows server errors', async () => {
    vi.spyOn(api, 'analyzeLink').mockRejectedValue(new ApiError(422, 'No YouTube link found in the text.'))
    render(<AddSong onSubmitted={vi.fn()} />)
    await userEvent.type(screen.getByLabelText('Song name or YouTube link'), 'https://youtu.be/dQw4w9WgXcQ')
    await userEvent.click(screen.getByRole('button', { name: /get chords/i }))
    expect(await screen.findByRole('alert')).toHaveTextContent('No YouTube link found in the text.')
  })

  it('searches YouTube for text without a link, then analyzes or opens the pick', async () => {
    const results: SearchResult[] = [
      { id: 'YrLk4vdY28Q', title: 'Hallelujah (Live)', channel: 'Leonard Cohen', duration: 440,
        thumbnail: 'https://i.ytimg.com/vi/YrLk4vdY28Q/mqdefault.jpg',
        url: 'https://www.youtube.com/watch?v=YrLk4vdY28Q', in_library: false },
      { id: 'ttEMYvpoR-k', title: 'Hallelujah (Audio)', channel: 'Leonard Cohen', duration: 279,
        thumbnail: 'https://i.ytimg.com/vi/ttEMYvpoR-k/mqdefault.jpg',
        url: 'https://www.youtube.com/watch?v=ttEMYvpoR-k', in_library: true },
    ]
    const search = vi.spyOn(api, 'search').mockResolvedValue(results)
    const response = { job: null, song: null }
    const analyze = vi.spyOn(api, 'analyzeLink').mockResolvedValue(response)
    const onSubmitted = vi.fn()
    render(<AddSong onSubmitted={onSubmitted} />)
    await userEvent.type(screen.getByLabelText('Song name or YouTube link'), ' hallelujah cohen {Enter}')
    expect(search).toHaveBeenCalledWith('hallelujah cohen')
    expect(analyze).not.toHaveBeenCalled()
    expect(await screen.findByText('7:20')).toBeInTheDocument()
    expect(screen.getByText('In your library')).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Open Hallelujah (Audio)' }))
    expect(analyze).toHaveBeenCalledWith('https://www.youtube.com/watch?v=ttEMYvpoR-k')
    expect(onSubmitted).toHaveBeenCalledWith(response)
    expect(screen.queryByRole('list', { name: 'YouTube results' })).not.toBeInTheDocument()
  })

  it('says when a search finds nothing', async () => {
    vi.spyOn(api, 'search').mockResolvedValue([])
    render(<AddSong onSubmitted={vi.fn()} />)
    await userEvent.type(screen.getByLabelText('Song name or YouTube link'), 'zzzz')
    await userEvent.click(screen.getByRole('button', { name: 'Search' }))
    expect(await screen.findByText(/Nothing found on YouTube/)).toBeInTheDocument()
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
