import { Music4, Piano } from 'lucide-react'
import { StatusPill } from './components/StatusPill'
import { LibraryPage } from './pages/LibraryPage'
import { PlayPage } from './pages/PlayPage'
import { SharePage } from './pages/SharePage'
import { SongPage } from './pages/SongPage'
import { go, useRoute } from './router'

export default function App() {
  const route = useRoute()
  const song = route.name === 'song'
  return (
    // full-height shell: the song view lays out its grid in the remaining height
    <div className="mx-auto flex h-dvh max-w-6xl flex-col px-6 pt-4">
      <header className={`flex shrink-0 items-center gap-4 ${song ? 'mb-3' : 'mb-8'}`}>
        <button onClick={go.library} className="flex items-center gap-3" aria-label="Music Helper home">
          <Music4 className="text-accent" size={song ? 24 : 30} aria-hidden />
          <h1 className={`${song ? 'text-lg' : 'text-2xl'} font-bold tracking-tight`}>Music Helper</h1>
        </button>
        <div className="ml-auto flex items-center gap-3">
          <button
            onClick={go.play}
            aria-pressed={route.name === 'play'}
            className={`flex items-center gap-2 rounded-full border px-3 py-1 text-sm ${route.name === 'play' ? 'border-accent text-accent' : 'border-line text-muted hover:text-ink'}`}
          >
            <Piano size={16} aria-hidden /> Free play
          </button>
          <StatusPill />
        </div>
      </header>
      <main className={`min-h-0 flex-1 ${song ? '' : 'overflow-y-auto pb-8'}`}>
        {route.name === 'song' ? (
          <SongPage id={route.id} />
        ) : route.name === 'play' ? (
          <PlayPage />
        ) : route.name === 'share' ? (
          <SharePage text={route.text} />
        ) : (
          <LibraryPage />
        )}
      </main>
    </div>
  )
}
