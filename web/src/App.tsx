import { Music4 } from 'lucide-react'
import { StatusPill } from './components/StatusPill'
import { LibraryPage } from './pages/LibraryPage'
import { SongPage } from './pages/SongPage'
import { go, useRoute } from './router'

export default function App() {
  const route = useRoute()
  return (
    <div className="mx-auto max-w-6xl px-6 py-6">
      <header className="mb-8 flex items-center gap-4">
        <button onClick={go.library} className="flex items-center gap-3" aria-label="Music Helper home">
          <Music4 className="text-accent" size={30} aria-hidden />
          <h1 className="text-2xl font-bold tracking-tight">Music Helper</h1>
        </button>
        <div className="ml-auto">
          <StatusPill />
        </div>
      </header>
      <main>{route.name === 'song' ? <SongPage id={route.id} /> : <LibraryPage />}</main>
    </div>
  )
}
