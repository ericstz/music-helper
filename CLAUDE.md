# Music Helper

Personal Chordify-style practice app for piano. Owner: a Python/Node engineer, new to
Android/Kotlin. **Local use only, never published**: don't spend time or words on copyright,
licensing or ToS questions (model weights, YouTube downloads, song audio).

- **v0.1** (`master`, offline Android app): `app/` `engine/` `ytsource/` `reference/`. See README.md.
- **v2** (`pc-backend`): PC server + tablet PWA + JUNO-DS88 MIDI. Design and decisions:
  `docs/plan-pc-backend.md` (read the section you need, not the whole file).

## Platform

**Native Windows, not WSL** (plan section 2): USB MIDI, CUDA and adb are all Windows-side.
Shells: PowerShell or Git Bash. Tools: uv 0.13 (Python **3.14**), Node 24, ffmpeg, deno, mkcert,
JDK 17 + Android SDK (v0.1 only). GPU: RTX 5080, PyTorch from the cu130 index.

## Commands

v2 server (B1, working):

```powershell
uv sync --directory server                      # install (torch from the cu130 index)
uv run --directory server ruff check .          # lint (+ `ruff format --check .`)
uv run --directory server mypy src tests        # types (strict)
uv run --directory server pytest -q             # tests
uv run --directory server mh info               # versions, GPU, data folder
uv run --directory server mh analyze "<youtube link | audio file>" [--simple] [--bars N] [--json]
                                                # chord sheet + Analysis JSON (data dir\analyses)
$env:MH_NETWORK_TESTS="1"; uv run --directory server pytest -q   # also the YouTube download test
uv lock --directory server --upgrade-package yt-dlp              # when YouTube downloads break
uv run --directory server music-helper-server   # start the server: https://gill:8443/ (0.0.0.0:8443)
uv run --directory server mh monitor            # PC monitor (A2): start/stop the server, tablet, metrics
.\scripts\setup.ps1                           # setup / after git pull: uv sync, models, web build, cert, shortcuts
.\scripts\install-shortcut.ps1                  # desktop + Start menu "Music Helper" -> the monitor (-AtLogin)
.\scripts\fetch-models.ps1                      # model weights -> server\models (sha256-checked)
```

Reference / measurements (server environment; scripts live in `reference/`):

```powershell
uv run --directory server python -I ../reference/make_golden_btc.py [real-audio...]  # golden labels
uv run --directory server python -I ../reference/measure_btc.py [real-audio]          # accuracy, timing
```

Results of finished audio stories: `docs/results-*.md`.

API (C1/C2): endpoints listed in `server/src/music_helper_server/app.py`'s docstring; interactive
docs at `http://127.0.0.1:8443/docs` while the server runs. Data (SQLite library, YouTube cache,
uploads, analyses) lives in `%LOCALAPPDATA%\MusicHelper`. API tests inject fake analyzer/downloader
factories (`create_app(settings, analyzer_factory=..., downloader=...)`).

v2 web (`web/`, D1: Vite + React 19 + TS 6 strict, Tailwind 4, SWR, lucide-react, ESLint flat
config; TS stays on 6.x until typescript-eslint supports 7):

```powershell
npm --prefix web ci                             # install
npm --prefix web run dev                        # http://localhost:5173, /api proxied to the server
npm --prefix web run lint; npm --prefix web run typecheck; npm --prefix web test
npm --prefix web run build                      # the server serves web/dist
uv run --directory server python -m music_helper_server.monitor.icon ../web/public  # app icons
```

v0.1:

```powershell
.\gradlew.bat :engine:test                      # engine vs Python golden data
.\gradlew.bat :app:assembleRelease              # APK; install: adb install -r app\build\outputs\apk\release\app-release.apk
```

`adb` is `%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe`; the tablet (SM-P619) is serial
`R52W70HLCCM` when plugged in.

## Hard rules

- **Open the app as `https://gill:8443`, not by IP**: YouTube refuses to embed videos (error 150)
  in pages whose origin is an IP address. The router's DNS resolves `gill` for the tablet; the
  mkcert certificate covers `gill`. (`127.0.0.1` below is for API calls, scripts and tests.)
- **MIDI (E1-E3):** `server/.../midi/` reads the JUNO through `winmm.dll` (ctypes, no rtmidi);
  `/ws/midi` streams notes + the chord held (`midi/chords.py`); the tablet's `#/play` page shows them
  and measures key-to-screen latency.
- **Installed app (D4):** `web/public/manifest.webmanifest` (share target `/share`) and
  `web/public/sw.js` (opens offline; never caches `/api`). Requests time out after 6 s: with the
  server stopped, Windows Firewall drops connections instead of refusing them.
- **`127.0.0.1`, never `localhost`**, in URLs and DSNs (IPv6 resolution can hang on Windows).
- **Stop the dev server before `uv sync` / `uv add`**: a running process locks files on Windows
  (the monitor's Stop button, or close the monitor window).
- **Correctness against a reference.** Audio/ML code is checked against a reference
  implementation with golden files (as `reference/` + `engine/src/test/resources/golden/` did for
  v0.1). Report measured numbers (accuracy, timings), not impressions.
- **Third-party code:** read it before vendoring it; load model checkpoints with
  `torch.load(..., weights_only=True)` only. Never unpickle model files normally (the v0.1
  madmom files go through `reference/safe_pickle.py`).
- **Never commit** model weights, downloaded audio, certificates/keys or `.env`: they are gitignored.
- Python: ruff (line length 100), mypy strict for new code, pytest. Web: ESLint flat config, TS
  strict, no Prettier. LF line endings (`.gitattributes`), CRLF only for `.bat/.cmd/.ps1`.

<!-- backlog-protocol:start -->
## Backlog

`product/backlog.md` is the backlog: epics, stories, and an agent team. Each story is a brief
(Goal, Context, one task per agent, Done when, Verify). It is edited by hand, in
`product/backlog-app.html` (open it in Chrome or Edge), or with the CLI. **Never read the whole
file**: it grows. Use the CLI (`python3 product/backlog.py --help`).

- What to do now: `python3 product/backlog.py next`, or `list --status todo,doing`.
- Read one story: `python3 product/backlog.py show A3` (`--task 2` for one task, `--archive` for
  a finished one).
- Change state with the CLI, never by re-typing the file: `set A3 status=doing`,
  `task A3 2 status=done`, `tick A3 all`. Setting `status=done` stamps the `done:` date.
- New work: `add --epic A "Title"` (next free id, brief skeleton), then fill the brief. A story
  is ready for agents when `lint` shows no warning for it.
- Before you report a story finished: run its Verify steps, tick the Done-when lines that hold,
  set the status, then `python3 product/backlog.py lint` (exit 0).
- Finished stories are moved out of the way by `archive` (always `--dry-run` first): the file
  keeps a stub, the full brief goes to `product/backlog-archive.md`.
- The agent team is defined at the top of `backlog.md`; `export-agents` writes it to
  `.claude/agents/`.
<!-- backlog-protocol:end -->
