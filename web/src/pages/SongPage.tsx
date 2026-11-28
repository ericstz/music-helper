import { ArrowLeft } from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import useSWR from 'swr'
import { fetcher, type Health, type SongDetail } from '../api'
import { ChordGrid } from '../components/ChordGrid'
import { NowNext } from '../components/NowNext'
import { Transport } from '../components/Transport'
import { songMeta } from '../format'
import { displayName } from '../music/chords'
import { buildBars, nextChange } from '../music/grid'
import { AudioPlayer } from '../player/AudioPlayer'
import type { PlayerHandle, PlayerMode } from '../player/types'
import { usePlaybackClock } from '../player/usePlaybackClock'
import { videoIdOf } from '../player/videoId'
import { YouTubePlayer } from '../player/YouTubePlayer'
import { go } from '../router'

const MODE_KEY = 'mh.playerMode'

function savedMode(): PlayerMode {
  try {
    return localStorage.getItem(MODE_KEY) === 'audio' ? 'audio' : 'video'
  } catch {
    return 'video'
  }
}

export function SongPage({ id }: { id: string }) {
  const { data: song, error } = useSWR<SongDetail>(`/api/songs/${encodeURIComponent(id)}`, fetcher)
  return (
    <div className="flex h-full flex-col gap-4">
      <div className="flex items-center gap-4">
        <button onClick={go.library} className="rounded-lg p-2 text-muted hover:text-ink" aria-label="Back to the library">
          <ArrowLeft aria-hidden />
        </button>
        {song && (
          <div className="min-w-0">
            <h2 className="truncate text-2xl font-semibold">{song.title}</h2>
            <p className="truncate text-muted">{[song.artist, songMeta(song)].filter(Boolean).join(' · ')}</p>
          </div>
        )}
      </div>
      {error && <p className="text-danger">{String(error.message ?? error)}</p>}
      {song && <SongView key={song.id} song={song} />}
    </div>
  )
}

const IP_HOST = /^\d{1,3}(\.\d{1,3}){3}$|^\[/

/** Why the video is not shown; YouTube refuses embeds on pages opened by IP: link to the PC's name. */
function VideoProblem({ reason }: { reason: string }) {
  const byIp = IP_HOST.test(window.location.hostname)
  const { data: health } = useSWR<Health>(byIp ? '/api/health' : null, fetcher)
  const named = health ? window.location.href.replace(window.location.hostname, health.host) : null
  return (
    <p className="shrink-0 text-warm">
      {reason}: playing the analyzed audio instead.
      {named && (
        <>
          {' '}
          YouTube refuses videos in pages opened by IP address: open{' '}
          <a className="underline" href={named}>
            {named.split('#')[0]}
          </a>{' '}
          instead.
        </>
      )}
    </p>
  )
}

function SongView({ song }: { song: SongDetail }) {
  const a = song.analysis
  const videoId = song.source === 'youtube' ? videoIdOf(song.source_ref) : null
  const [mode, setMode] = useState<PlayerMode>(videoId ? savedMode() : 'audio')
  const [videoProblem, setVideoProblem] = useState<string | null>(null)
  const [playing, setPlaying] = useState(false)
  const [resumeAt, setResumeAt] = useState(0)
  const player = useRef<PlayerHandle>(null)
  const { beatIndex, time } = usePlaybackClock(player, a.beats)

  const flats = a.key?.spelling === 'flat'
  const names = useMemo(() => a.chords.map((c) => displayName(c, flats)), [a.chords, flats])
  const bars = useMemo(() => buildBars(a.beats.length, a.downbeats, a.beats_per_bar), [a])
  const next = nextChange(a.chords, beatIndex)

  const seek = useCallback((t: number) => player.current?.seek(t), [])
  const toggle = useCallback(() => {
    const p = player.current
    if (!p) return
    if (p.isPlaying()) p.pause()
    else p.play()
  }, [])
  const switchMode = (m: PlayerMode) => {
    setResumeAt(player.current?.getTime() ?? 0)
    setPlaying(false)
    setMode(m)
    try {
      localStorage.setItem(MODE_KEY, m)
    } catch {
      /* private mode: not remembered */
    }
  }

  // space bar: play / pause (when not typing)
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.code === 'Space' && !(e.target instanceof HTMLInputElement)) {
        e.preventDefault()
        toggle()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [toggle])

  const useVideo = mode === 'video' && videoId !== null && videoProblem === null
  return (
    <>
      <div className="flex shrink-0 flex-wrap gap-4">
        {useVideo && (
          <div className="w-[22rem] max-w-full">
            <YouTubePlayer
              ref={player}
              videoId={videoId}
              startAt={resumeAt}
              onPlayingChange={setPlaying}
              onUnavailable={(why) => {
                setResumeAt(0)
                setVideoProblem(why)
              }}
            />
          </div>
        )}
        <div className="min-w-72 flex-1">
          <NowNext
            now={beatIndex >= 0 ? names[beatIndex] : null}
            next={next >= 0 ? names[next] : null}
            inBeats={next >= 0 ? next - Math.max(beatIndex, 0) : null}
          />
        </div>
      </div>
      {videoProblem && <VideoProblem reason={videoProblem} />}
      {!useVideo && <AudioPlayer ref={player} src={song.audio_url} startAt={resumeAt} onPlayingChange={setPlaying} />}
      <div className="min-h-0 flex-1">
        <ChordGrid
          bars={bars}
          chords={a.chords}
          names={names}
          currentBeat={beatIndex}
          onSeekBeat={(b) => {
            seek(a.beats[b])
            player.current?.play()
          }}
        />
      </div>
      <div className="shrink-0 pb-3">
        <Transport
          playing={playing}
          time={time}
          duration={a.duration}
          mode={useVideo ? 'video' : 'audio'}
          videoAvailable={videoId !== null && videoProblem === null}
          onToggle={toggle}
          onSeek={seek}
          onBack={() => seek(Math.max(0, (player.current?.getTime() ?? 0) - 5))}
          onMode={switchMode}
        />
      </div>
    </>
  )
}
