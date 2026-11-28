import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
// Fraunces (variable serif: weights 100-900, optical size), bundled so the installed app has it
// offline
import '@fontsource-variable/fraunces/opsz.css'
import '@fontsource-variable/fraunces/opsz-italic.css'
import './index.css'
import App from './App.tsx'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)

// installable app + opens while the PC is off (public/sw.js); not in `npm run dev`, where Vite
// serves modules the worker would cache
if (import.meta.env.PROD && 'serviceWorker' in navigator) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js').catch(() => {
      /* plain HTTP or an old browser: still works as a web page */
    })
  })
}
