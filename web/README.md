# music-helper-web

The tablet app (a PWA from story D4 on). Built with Vite + React + TypeScript; served by the
Python server (`server/`) from `web/dist`. Commands: see `../CLAUDE.md`.

```powershell
npm ci
npm run dev        # http://localhost:5173, /api proxied to the server on 127.0.0.1:8443
npm run build      # -> dist/, served at http://<pc>:8443/
```
