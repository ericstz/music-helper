# Music Helper

A personal Chordify-style practice app for piano. Give it a YouTube link or an audio file: the
PC works out the chords, beats and bars, and the tablet shows the chord grid following the music.
With the Roland JUNO-DS88 plugged into the PC, the app hears what you play: it scores you, loops
the hard bars, and can wait for you at each chord.

Two versions live in this repository:

- **v2** (this branch, `pc-backend`): a server on the PC (GPU chord and beat models, the
  keyboard over USB MIDI) and a web app installed on the tablet. This README is about v2.
- **v0.1** (`master`): the first, offline Android app. See [v0.1](#v01-offline-android-app) at
  the end.

```
 JUNO-DS88 ──USB MIDI──► PC: server (FastAPI, RTX 5080) ◄──USB cable or Wi-Fi──► Tablet: app (Chrome)
                         chords, beats, library, MIDI            https://gill:8443
```

## Every day

1. **On the PC**, open **Music Helper** (desktop icon, or search it in the Start menu). The
   monitor window opens and starts the server. It shows whether the tablet and the keyboard are
   connected, the GPU, the analyses and the server log. Closing the window stops the server.
2. **On the tablet**, open one of the two installed apps:
   - **Music Helper (USB)** when the tablet is plugged into the PC by cable: lowest keyboard
     latency (about 25 ms). The monitor sets up the cable link on its own.
   - **Music Helper** over Wi-Fi, from anywhere in the house.

   Either shows "PC offline" until the server answers, then carries on.
3. **Add a song**: type its name in the library's box and pick a YouTube result (songs you
   already have open directly). Or, in the YouTube app, **Share → Music Helper**; or paste a link,
   or pick an audio file. The analysis takes a few seconds (plus the download).

### In a song

| Control | What it does |
|---|---|
| Video / Audio | Play the YouTube video, or the analyzed audio. Audio is smoother for loops and wait mode (YouTube re-buffers at each jump) |
| Transpose, Capo, Speed, Simplify | Saved per song on the PC. Simplify reduces chords to plain major/minor triads |
| Piano / Guitar / Ukulele | Instrument of the chord diagrams (remembered per device) |
| Grid | Tap a bar to jump there. Chord names follow the song's key (B♭, not A♯, in F major) |
| **Score** | Grades what you play on the JUNO, beat by beat: green right, amber close, red missed |
| **Loop** | Pick a start and end bar to repeat them. **Ramp +5%** speeds up after each clean pass |
| **Wait** | Stops before each chord change until you play that chord. Tap Play to skip one |

**Free play** (header) shows the notes and chord you play, plus the key-to-screen latency.

### If something is wrong

| Symptom | Fix |
|---|---|
| Tablet says "PC offline" | Start the server in the monitor. Over Wi-Fi the PC and the tablet must be on the home network |
| The video does not show ("playing the analyzed audio instead") | Open the app as `https://gill:8443`, not by IP address (YouTube refuses IP pages); the link in the message does it |
| Monitor shows "The tablet app is older than its source" | Run `.\scripts\setup.ps1` (after a `git pull`) |
| Keyboard "not plugged in" | Plug the JUNO's USB into the PC. It reconnects within seconds, no restart needed |
| YouTube links stop downloading | `uv lock --directory server --upgrade-package yt-dlp`, then `.\scripts\setup.ps1` |
| Certificate warning on the tablet after a network change | `.\scripts\make-cert.ps1`, then restart the server |

## Setup (once), and updating

Everything runs natively on Windows (no WSL). From this folder, in PowerShell:

```powershell
.\scripts\setup.ps1                 # tools check, packages, models, tablet app, certificate, shortcuts
.\scripts\setup.ps1 -InstallTools   # also install missing tools (uv, Node, ffmpeg, deno, mkcert) with winget
.\scripts\setup.ps1 -AtLogin        # also open Music Helper when you log in to Windows (minimized)
```

Run it again after each `git pull`: it skips what is already done and rebuilds the tablet app.
Stop the server first (monitor: **Stop**); a running server locks files.

The script prints the remaining one-time steps when they are needed:

- **Firewall** (Wi-Fi only): an admin command that opens port 8443 to the home network.
- **Certificate on the tablet**: copy `%LOCALAPPDATA%\MusicHelper\certs\MusicHelper-CA.crt` to
  the tablet, then Settings → Security and privacy → More security settings → Install from device
  storage → CA certificate.
- **Install the apps on the tablet**: in Chrome, open `https://gill:8443` → menu → Add to home
  screen → Install. For the cable version: plug the tablet in, open `https://localhost:8443` and
  install it the same way (it is named "Music Helper (USB)").

Opening at log-in can be turned off with `.\scripts\install-shortcut.ps1 -RemoveAtLogin`; the
monitor's "Start the server when this window opens" box is remembered.

## How it works

- **Chords**: BTC (Park et al., ISMIR 2019), large vocabulary: 12 roots × 14 qualities (7ths,
  sus, dim, aug...). Results: [docs/results-b2-btc.md](docs/results-b2-btc.md).
- **Beats and bars**: Beat This! (CPJKU, ISMIR 2024) plus a dynamic-programming tracker, 3/4 or
  4/4. Results: [docs/results-b4-beats.md](docs/results-b4-beats.md).
- **Keyboard**: read through Windows' `winmm.dll`; notes and the chord you hold stream to the
  tablet over a WebSocket. The tablet syncs its clock with the PC to place each note in song time.
- **Tablet app**: an installable web app (PWA) with a YouTube share target. It opens offline and
  reconnects when the PC comes back.

Design and decisions: [docs/plan-pc-backend.md](docs/plan-pc-backend.md). Backlog:
`python product/backlog.py list` (or open `product/backlog-app.html`).

| Path | What |
|---|---|
| `server/` | Python 3.14 (uv): FastAPI API, analysis pipeline, MIDI, PC monitor, tests |
| `web/` | Tablet app: Vite, React 19, TypeScript, Tailwind |
| `scripts/` | `setup.ps1`, shortcuts, model download, certificate, firewall rule |
| `reference/` | Reference implementations and measurements for the models |
| `docs/`, `product/` | Plan, measured results, backlog |

Your data (library, analyses, YouTube cache, uploads, certificates) lives in
`%LOCALAPPDATA%\MusicHelper`, outside the repository.

## Development

```powershell
uv run --directory server music-helper-server   # the server in a console (instead of the monitor)
npm --prefix web run dev                        # web app with hot reload: http://localhost:5173
uv run --directory server pytest -q             # server tests (+ ruff check ., mypy src tests)
npm --prefix web test                           # web tests (+ run lint, run typecheck)
uv run --directory server mh analyze "<youtube link | audio file>"   # chord sheet in the console
```

All commands and the project rules: [CLAUDE.md](CLAUDE.md).

## v0.1: offline Android app

On `master`: an Android app (Jetpack Compose) that does the whole analysis on the tablet, with
a Kotlin port of madmom's major/minor chord model and an Ellis beat tracker. Its code is still in
this branch, unchanged:

| Path | What |
|---|---|
| `reference/` | Python reference implementation; writes the model files and golden test data |
| `engine/` | Kotlin analysis engine, unit-tested on the PC against `reference/` |
| `ytsource/` | YouTube link → audio download (NewPipeExtractor) |
| `app/` | Android UI, decoding, microphone, player |

```powershell
.\gradlew.bat :engine:test                      # engine tests against the Python golden data
.\gradlew.bat :app:assembleRelease              # build the APK
adb install -r app\build\outputs\apk\release\app-release.apk   # install / update on the tablet
```
