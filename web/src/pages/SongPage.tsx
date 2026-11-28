import { ArrowLeft } from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import useSWR, { mutate } from 'swr'
import { api, fetcher, type Health, type SongDetail } from '../api'
import { ChordGrid } from '../components/ChordGrid'
import { NowNext } from '../components/NowNext'
import { PracticeBar } from '../components/PracticeBar'
import { Transport } from '../components/Transport'
import { songMeta } from '../format'
import { displayName } from '../music/chords'
import { buildBars, nextChange } from '../music/grid'
import { INSTRUMENTS, type Instrument } from '../music/instruments'
import { SPEEDS, shownChords, shownKey, soundingKey, type PracticeSettings } from '../music/practice'
import { AudioPlayer } from '../player/AudioPlayer'
import type { PlayerHandle, PlayerMode } from '../player/types'
import { usePlaybackClock } from '../player/usePlaybackClock'
import { videoIdOf } from '../player/videoId'
import { YouTubePlayer } from '../player/YouTubePlayer'
import { LoopControls, type LoopUi } from '../components/LoopControls'
import { barOfBeat, isCleanPass, loopBeats, loopOf, loopTimes, nextRampSpeed } from '../practice/loop'
import { useLoop } from '../practice/useLoop'
import { useWait } from '../practice/useWait'
import { usePractice } from '../practice/usePractice'
import { go } from '../router'

const MODE_KEY = 'mh.playerMode'
const INSTRUMENT_KEY = 'mh.instrument'
const SAVE_DELAY_MS = 400

// per-device choices (private mode: not remembered)
function load(key: string): string | null {
  try {
    return localStorage.getItem(key)
  } catch {
    return null
  }
}
function store(key: string, value: string) {
  try {
    localStorage.setItem(key, value)
  } catch {
    /* not remembered */
  }
}
const savedMode = (): PlayerMode => (load(MODE_KEY) === 'audio' ? 'audio' : 'video')
const savedInstrument = (): Instrument => INSTRUMENTS.find((i) => i === load(INSTRUMENT_KEY)) ?? 'piano'

/** Practice settings of a song: applied at once, saved on the PC shortly after the last change. */
function useSongSettings(song: SongDetail) {
  const [settings, setSettings] = useState<PracticeSettings>({
    transpose: song.transpose,
    capo: song.capo,
    speed: song.speed,
    simplify: song.simplify,
  })
  const pending = useRef<Partial<PracticeSettings>>({})
  const timer = useRef<number | undefined>(undefined)
  const flush = useCallback(() => {
    window.clearTimeout(timer.current)
    const patch = pending.current
    pending.current = {}
    if (Object.keys(patch).length === 0) return
    const key = `/api/songs/${encodeURIComponent(song.id)}`
    api
      .patchSong(song.id, patch)
      .then((updated) => mutate(key, updated, { revalidate: false }))
      .catch(() => {
        /* offline: kept on screen, saved with the next change */
        pending.current = { ...patch, ...pending.current }
      })
  }, [song.id])
  useEffect(() => flush, [flush]) // leaving the page saves what is pending
  const change = useCallback(
    (patch: Partial<PracticeSettings>) => {
      setSettings((s) => ({ ...s, ...patch }))
      pending.current = { ...pending.current, ...patch }
      window.clearTimeout(timer.current)
      timer.current = window.setTimeout(flush, SAVE_DELAY_MS)
    },
    [flush],
  )
  return [settings, change] as const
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
  const [settings, changeSettings] = useSongSettings(song)
  const [instrument, setInstrument] = useState<Instrument>(savedInstrument)
  const [videoRate, setVideoRate] = useState<{ rate: number; speeds: number[] } | null>(null)
  const player = useRef<PlayerHandle>(null)
  const { beatIndex, time } = usePlaybackClock(player, a.beats)

  const chords = useMemo(() => shownChords(a, settings, instrument), [a, settings, instrument])
  const key = shownKey(a, settings, instrument)
  const keyTonic = key?.tonic ?? null
  const keyMinor = key?.minor ?? false
  const names = useMemo(
    () => chords.map((c) => displayName(c, keyTonic === null ? null : { tonic: keyTonic, minor: keyMinor })),
    [chords, keyTonic, keyMinor],
  )
  const bars = useMemo(() => buildBars(a.beats.length, a.downbeats, a.beats_per_bar), [a])
  const next = nextChange(chords, beatIndex)

  // play-along scoring on the JUNO (story F1): piano, so Transpose counts and the capo does not
  const [scoring, setScoring] = useState(false)
  const scoreShown = useMemo(() => shownChords(a, settings, 'piano'), [a, settings])
  const scoreFull = useMemo(() => shownChords(a, { ...settings, simplify: false }, 'piano'), [a, settings])
  const actualSpeed = mode === 'video' && videoRate ? videoRate.rate : settings.speed
  const [waitMode, setWaitMode] = useState(false)
  const practice = usePractice({
    enabled: scoring,
    connect: waitMode,
    player,
    beats: a.beats,
    shown: scoreShown,
    full: scoreFull,
    rate: actualSpeed,
  })

  // wait mode (story F3): stop at each chord change until the JUNO plays it
  const waitingAt = useWait({
    enabled: waitMode,
    player,
    beats: a.beats,
    shown: scoreShown,
    full: scoreFull,
    held: practice.midi.held,
  })
  const pianoKey = shownKey(a, settings, 'piano')

  // A-B loop over bars, with the speed ramp after clean passes (story F2)
  const [loopUi, setLoopUi] = useState<LoopUi>({ state: 'off' })
  const [ramp, setRamp] = useState(false)
  const loop = loopUi.state === 'on' ? { firstBar: loopUi.firstBar, lastBar: loopUi.lastBar } : null
  const loopRange = useMemo(
    () => (loop ? loopTimes(bars, a.beats, loop, a.duration) : null),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [loop?.firstBar, loop?.lastBar, bars, a],
  )
  useLoop(loopRange, player, () => {
    let clean: boolean | null = null
    if (scoring && loop) {
      const { first, last } = loopBeats(bars, loop)
      clean = isCleanPass(practice.flush(), first, last)
      if (clean && ramp) {
        const next = nextRampSpeed(actualSpeed, mode === 'video' && videoRate?.speeds.length ? videoRate.speeds : null)
        if (next !== null) changeSettings({ speed: next })
      }
    }
    setLoopUi((l) => (l.state === 'on' ? { ...l, passes: l.passes + 1, lastClean: clean } : l))
  })
  const pickBar = (beat: number) => {
    const bar = barOfBeat(bars, beat)
    if (bar < 0) return
    if (loopUi.state === 'pick-first') {
      setLoopUi({ state: 'pick-last', firstBar: bar })
    } else if (loopUi.state === 'pick-last') {
      const l = loopOf(loopUi.firstBar, bar)
      setLoopUi({ state: 'on', ...l, passes: 0, lastClean: null })
      seek(loopTimes(bars, a.beats, l, a.duration).start)
    }
  }
  const picking = loopUi.state === 'pick-first' || loopUi.state === 'pick-last'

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
    setVideoRate(null)
    setMode(m)
    store(MODE_KEY, m)
  }
  const chooseInstrument = (i: Instrument) => {
    setInstrument(i)
    store(INSTRUMENT_KEY, i)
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
        {/* the chords matter more than the picture: in portrait the video gets a third of the width */}
        {useVideo && (
          <div className="w-[min(22rem,34%)] min-w-48">
            <YouTubePlayer
              ref={player}
              videoId={videoId}
              startAt={resumeAt}
              rate={settings.speed}
              onRate={(rate, available) =>
                setVideoRate({ rate, speeds: available.filter((r) => r >= SPEEDS[0] && r <= SPEEDS[SPEEDS.length - 1]) })
              }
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
            now={beatIndex >= 0 ? { label: chords[beatIndex], name: names[beatIndex] } : null}
            next={next >= 0 ? { label: chords[next], name: names[next] } : null}
            inBeats={next >= 0 ? next - Math.max(beatIndex, 0) : null}
            instrument={instrument}
          />
        </div>
      </div>
      {videoProblem && <VideoProblem reason={videoProblem} />}
      {!useVideo && (
        <AudioPlayer ref={player} src={song.audio_url} startAt={resumeAt} rate={settings.speed} onPlayingChange={setPlaying} />
      )}
      <div className="shrink-0">
        <PracticeBar
          settings={settings}
          instrument={instrument}
          soundingKey={soundingKey(a, settings.transpose)}
          actualSpeed={useVideo && videoRate ? videoRate.rate : settings.speed}
          speeds={useVideo && videoRate?.speeds.length ? videoRate.speeds : SPEEDS}
          onChange={changeSettings}
          onInstrument={chooseInstrument}
          scoring={
            scoring
              ? { summary: practice.summary, keyboard: practice.midi.keyboard?.state === 'connected' ? practice.midi.keyboard.port : null }
              : null
          }
          onScoring={(on) => setScoring(on)}
        >
          <button
            onClick={() => setWaitMode(!waitMode)}
            aria-pressed={waitMode}
            className={`rounded-lg border px-3 py-1.5 ${waitMode ? 'border-warm bg-warm/15 text-warm' : 'border-line text-muted'}`}
          >
            Wait
          </button>
          <LoopControls
            loop={loopUi}
            ramp={ramp}
            scoring={scoring}
            onLoop={() => setLoopUi({ state: 'pick-first' })}
            onClear={() => setLoopUi({ state: 'off' })}
            onRamp={setRamp}
          />
        </PracticeBar>
      </div>
      {waitMode && (waitingAt !== null || practice.midi.keyboard?.state !== 'connected') && (
        <p className="shrink-0 rounded-xl border border-warm/60 bg-warm/10 px-4 py-2 text-2xl text-warm" role="status" data-testid="waiting">
          {practice.midi.keyboard?.state !== 'connected' ? (
            'Wait mode: plug in the JUNO'
          ) : (
            <>
              Your turn: play <b className="font-bold">{displayName(scoreShown[waitingAt!], pianoKey)}</b>
              <span className="text-base text-muted"> (or Play to skip)</span>
            </>
          )}
        </p>
      )}
      <div className="min-h-0 flex-1">
        <ChordGrid
          bars={bars}
          chords={chords}
          names={names}
          currentBeat={beatIndex}
          grades={scoring ? practice.grades : undefined}
          loopBars={
            loopUi.state === 'on'
              ? { first: loopUi.firstBar, last: loopUi.lastBar }
              : loopUi.state === 'pick-last'
                ? { first: loopUi.firstBar, last: loopUi.firstBar }
                : null
          }
          picking={picking}
          onSeekBeat={(b) => {
            if (picking) {
              pickBar(b)
              return
            }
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
