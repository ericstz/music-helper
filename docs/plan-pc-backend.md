# Plan: Music Helper v2, PC backend + tablet client on the LAN

Status: **decisions taken (section 10); work tracked in `product/backlog.md`.** Branch `pc-backend`.
Date: 2026-11-28. Revised the same day: **runs natively on Windows, not in WSL** (section 2).

## 1. Goal

Get richer chords (7ths, maj7, m7, sus, dim, aug, 6ths) by running a larger chord model on this
PC. The tablet becomes a client on the home network. The PC sits in the same room as the piano
and gets switched on before practice. No cloud and no Home Assistant server (too slow).

The v0.1 offline Android app stays on `master` as a fallback for when the PC is off.

## 1b. Product: what it's for

You play **piano**, with a **Roland JUNO-DS88 plugged into this PC over USB**, the tablet on the
music stand, in the same room. So the product is more than a chord viewer: it's a **practice
partner** that hears the song (audio models) and knows exactly what you play (MIDI).

| Journey | What you do | What the app does |
|---|---|---|
| **Learn a song** | Share a YouTube video to the app | Chords with 7ths/sus/etc. on a beat grid with real bars, the video in sync, piano voicings, Simplify toggle, transpose |
| **Play along** | Press play and play the chords | Each beat cell turns **green/orange/red**: right chord / partly right (some chord tones) / wrong. "Now you're playing: Am7/G" shown live |
| **Practice a hard part** | Select bars → loop A–B, slow down to 0.5×, speed up gradually | Loop + speed ramp (+5% per clean pass); optional **wait mode**: the video pauses at each chord change until you play that chord |
| **Review** | After a session | Accuracy per section, the chords you miss most, your takes saved as MIDI |
| **Free play** | Play without a song | The tablet names the chord you play (exact, from MIDI): a chord dictionary at your fingertips |

Design principles: big, glanceable text readable from the bench (the tablet is about 60–80 cm
away), no tiny controls while playing, a dark theme by default, landscape first (the tablet on a
stand).

## 2. Platform: native Windows (exception to dev-setup)

[dev-setup](https://github.com/ericstz/dev-setup) says "code inside WSL". This project is an
explicit exception, because everything it touches is on the Windows side:

| | Native Windows | WSL2 |
|---|---|---|
| USB MIDI (JUNO) | python-rtmidi reads it directly | WSL can't see USB: needs a separate Windows-side bridge process |
| GPU (RTX 5080) | PyTorch CUDA wheels for Windows (cu130, cp314) | Works too, via the Windows driver |
| Tablet reaches the server | One Windows firewall rule | Mirrored networking + Hyper-V firewall rule as well |
| Android tooling (adb, v0.1 app) | Already installed here | USB not visible from WSL |

Dev-setup habits that still apply: uv for Python (pinned **3.14**), Node 24, Vite + React + TS,
ruff/mypy/pytest, SWR, `.gitattributes` with LF. Windows gotchas from dev-setup's notes: **use
`127.0.0.1`, never `localhost`** (IPv6 hang), and **stop the server before `uv sync`/`uv add`**
(a running process locks files on Windows).

Machine (measured 2026-11-28): i7-14700KF (20 cores), **RTX 5080** 16 GB (driver 617), 32 GB RAM,
Wi-Fi `192.168.50.44` (DHCP). Installed with winget for this project: uv 0.13, ffmpeg 9.1,
deno 2.9 (yt-dlp needs it for YouTube), mkcert 1.4. Node 24 and git were already there.

## 3. Architecture

```
 Tablet (Chrome, installed as a PWA)                 PC (Windows, C:\Users\erics\workspace\music_helper)
 ┌──────────────────────────────┐   HTTPS (LAN)    ┌──────────────────────────────────────────┐
 │ web/  Vite + React + TS      │ ───────────────► │ server/  FastAPI (uv, Python 3.14)       │
 │  • library, add link/share   │ ◄─────────────── │  • REST API + SSE job progress           │
 │  • song view: YouTube embed  │   JSON, audio,   │  • serves the built web/ as static files │
 │    or audio, chord grid,     │   WebSocket MIDI │  • job worker (1 at a time, GPU)         │
 │    diagrams, transpose/capo  │                  │     yt-dlp → ffmpeg → models → JSON      │
 │  • play-along scoring        │                  │  • MIDI input (JUNO-DS88 over USB)       │
 └──────────────────────────────┘                  │  • SQLite + files in %LOCALAPPDATA%      │
                                                   └──────────────────────────────────────────┘
```

### Pipeline on the PC

| Step | Tool | Notes |
|---|---|---|
| Download | **yt-dlp** (Python package) + **deno** | More robust than NewPipe, and updated with `uv lock --upgrade-package yt-dlp` |
| Decode | ffmpeg | to mono 22.05 kHz for BTC; the beat tracker's own rate |
| Chords | **BTC large vocabulary** (`jayg996/BTC-ISMIR19`, MIT, `btc_model_large_voca.pt`) | ~170 classes (12 roots × 14 qualities + N + X; check in `idx2voca_chord`). Constant-Q input (22.05 kHz, hop 2048, 144 bins, 24 per octave), 108-frame windows (~10 s). **Fix:** the original runs windows without overlap, so use overlapping windows and keep each window's middle part |
| Beats + downbeats | **Beat This!** (CPJKU 2024, PyTorch) **or** madmom's RNN + DBN downbeat tracker | Benchmarked in story B3 (decision 5). Gives real bar lines and time signature (3/4, 6/8) |
| Grid + key | ported from `engine/` (ChordGrid, KeyEstimator) | Same beat-synchronous majority vote |

BTC is small (8 layers, hidden size 128), so the CPU alone would take a few seconds per song;
the GPU leaves room for bigger models later. Third-party code is read before it is vendored;
checkpoints are loaded with `torch.load(..., weights_only=True)` only, never full pickle loading.

### MIDI (JUNO-DS88, USB)

```
 JUNO-DS88 ──USB──► Windows MIDI ──► server/ (winmm.dll via ctypes, in the server process)
                                        │  note on/off, sustain (CC64), timestamps
                                        ▼
                         WebSocket /ws/midi ──► tablet: live chord name, scoring, wait mode
```

- **Chord naming from MIDI** is exact and done on the server: held notes (sustain pedal included)
  → pitch-class set → best match in BTC's chord vocabulary; the lowest note gives the
  inversion (`Am7/G`).
- **Scoring runs on the tablet.** It knows its own player time; MIDI events arrive over Wi-Fi in
  about 5–30 ms, well inside a beat-level tolerance. A calibration step ("play along with 4
  clicks") can correct a constant latency.
- Scoring rule per beat: root + quality right → green; ≥2 chord tones → orange; else red.
  Respects Simplify. Voicing and inversion don't matter.
- **JUNO notes:** use the **GENERIC** USB driver mode (class compliant, set in the synth's system
  menu). Classic Windows MIDI lets only one program open a port at a time, so if a DAW or Roland
  editor holds it, the server reports "MIDI port busy" instead of failing silently. The JUNO has
  no built-in speakers, so a future "demo voicing" (MIDI out) plays through its outputs.
- Microphone live mode becomes optional for piano: MIDI replaces it.

### Why a web app on the tablet (decision 1)

Your own stack (React/TS); updated by refreshing; the official YouTube IFrame player synced with
the grid; no Gradle. Its catch: installable PWA, Share target and microphone **require HTTPS**,
solved by mkcert (section 6).

### API sketch

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/songs` `{url}` or multipart file | create an analysis job → `{job_id}` (returns the existing song if the video is already analyzed) |
| GET | `/api/jobs/{id}/events` | SSE progress: `downloading 35%`, `chords`, `beats`, `done` |
| GET | `/api/songs` | library |
| GET | `/api/songs/{id}` | analysis JSON: beats, downbeats, chord per beat (full and simplified), key, tempo, time signature |
| GET | `/api/songs/{id}/audio` | audio with HTTP Range support (seeking) |
| PATCH / DELETE | `/api/songs/{id}` | transpose/capo/title per song, delete |
| GET | `/api/health` | the tablet shows "PC offline" / "keyboard not connected" |
| WS | `/ws/midi` | live MIDI note on/off + the server's chord name for what you hold |
| POST | `/api/songs/{id}/sessions` | save a practice take: MIDI events + per-beat results, for review |

Storage: **SQLite** (single user) + files under `%LOCALAPPDATA%\MusicHelper`. Deliberate
exception to dev-setup's "Postgres in Docker" default: overkill here.

### Web UI (port of the v0.1 screens)

- **Library** with thumbnails, key, BPM. Add by pasting a link or by sharing from the YouTube app (PWA `share_target`).
- **Song view:** YouTube player (or audio only), NOW/NEXT chord, a strip of the song's chords, a beat grid with real bar lines following the player; tap a beat to seek.
- **Controls:** transpose, capo, speed (pitch preserved), **Simplify** (G7 → G), instrument: piano (default), guitar, ukulele.
- **Diagrams:** SVG. Piano voicings generated from the chord's notes; guitar/ukulele from a shape table per chord quality, with a generated fallback.
- Stack: Vite + React + TS, Tailwind 4, SWR, lucide-react.

## 4. Repo layout on this branch

```
music_helper\
├── app\ engine\ ytsource\ reference\   v0.1 Android app (unchanged)
├── server\              uv project: FastAPI + pipeline + MIDI + tests
│   ├── pyproject.toml   torch from the PyTorch cu130 index ([tool.uv.index]); ruff/mypy/pytest from dev-setup templates
│   ├── src\music_helper_server\{api,pipeline,midi,store}\
│   ├── vendor\btc\      BTC model code (MIT, read and vendored)
│   └── tests\           golden tests, see section 7
├── web\                 Vite + React + TS (.node-version 24)
├── product\             backlog (dev-setup tooling): backlog.md, backlog-app.html, backlog.py
├── scripts\             setup.ps1 (setup and update), install-shortcut.ps1 (launcher: the PC monitor), fetch-models.ps1, make-cert.ps1, firewall-rule.ps1
├── CLAUDE.md            stack, commands, rules for agents
└── docs\plan-pc-backend.md
```

Model weights are downloaded by `scripts\fetch-models.ps1` into a gitignored folder.

## 5. Running it day to day

1. Switch the PC on, then open **"Music Helper"** (desktop or Start menu, or at log-in with
   `scripts\setup.ps1 -AtLogin`; story A2): the PC monitor opens and starts the server; it shows whether
   the tablet is connected, GPU, analyses and library numbers, and the server log. Closing it
   stops the server.
2. On the tablet, open **Music Helper (USB)** when the tablet is plugged into the PC (key-to-screen
   p95 21 ms: the monitor keeps `adb reverse` up, story E4), or **Music Helper** over Wi-Fi.
   Either opens the installed PWA. It shows "PC offline" until the server answers.
3. Find a song in the YouTube app → Share → Music Helper.

## 6. Networking and HTTPS

| Need | How | Who |
|---|---|---|
| Server reachable from the tablet | Server listens on `0.0.0.0:8443`. Windows Defender inbound rule: TCP 8443, **Private** profile, remote address `192.168.50.0/24` only (admin PowerShell; I print the command) | You |
| Stable address | DHCP reservation for this PC on your router | You |
| HTTPS (PWA install, Share target, microphone) | **mkcert** (decision 2): a local CA + a certificate for `192.168.50.44`. Install the CA on the tablet once (Settings → Security → Install certificate → CA certificate) and check Chrome on Android 14 trusts it | Me, plus the tablet step for you |
| App address (found in D2) | **`https://gill:8443`**: YouTube refuses embeds (error 150) when the page origin is an IP address. The router's DNS resolves `gill`; the certificate also covers `gill`. Opened by IP, the song view falls back to the analyzed audio and links to the `gill` address. The PWA (D4) must be installed from `https://gill:8443` | Done |
| Auth | LAN only and firewall-restricted, so none at first. Optional shared token in `.env` | — |

## 7. How we verify (same discipline as v0.1)

- **Chords:** a reference run of BTC's published inference (vendored, read first) on the
  synthetic songs, the madmom test clip and one real song → golden labels; our pipeline must
  match them before the overlap fix; then measure the fix on synthetic songs with known chords
  (extend `reference/synth.py` with 7ths, sus and 3/4).
- **Beats:** beat error < 20 ms and correct downbeats on synthetic songs; benchmark B3.
- **MIDI:** chord naming unit tests (all qualities × inversions × sustain); a replay of recorded
  MIDI events against a synthetic song for scoring.
- **API:** pytest + httpx `TestClient`; SSE job run end to end on a short clip.
- **Web:** vitest for grid/transpose/simplify/scoring logic; screenshots at the tablet's sizes
  (1200×2000, 2000×1200) with headless Chrome, then on the real tablet over adb.
- **Timing:** seconds per stage for a 4-minute song (CPU vs GPU).

## 8. Phases (= backlog epics)

| Epic | Phase | Done when |
|---|---|---|
| A | Environment & LAN: firewall, fixed IP, mkcert CA on the tablet | the tablet opens `https://192.168.50.44:8443/api/health` without a warning |
| B | Analysis pipeline as a CLI: `uv run mh analyze <url\|file>` → JSON | golden tests pass; a real song analyzed with 7ths |
| C | API + job worker + SQLite + audio Range serving | pytest green; the tablet talks to it over LAN |
| D | Web app: library, song view, grid, diagrams, controls, PWA + share target, desktop launcher | Share from the YouTube app on the tablet opens the song |
| E | MIDI: JUNO input, chord naming, live "you're playing" | pressing keys shows the right chord name on the tablet in under 50 ms |
| F | Practice: scoring, loop A–B + speed ramp, wait mode, session review | a recorded take scores correctly against a synthetic song |
| — | Later, if wanted: Demucs "mute the piano" (decision 3), MIDI-out voicing demo, mic mode, chord sheet PDF, offline fallback to v0.1 | per feature |

## 10. Decisions (2026-11-28)

| # | Question | Decision |
|---|---|---|
| 1 | Tablet client | **PWA** (Vite + React), installed from Chrome on the tablet |
| 2 | HTTPS on the LAN | **mkcert** local CA, installed once on the tablet |
| 3 | Demucs stems / "mute the piano" | **Not now.** Revisit after epic F if still wanted |
| 4 | Repo & platform | Private GitHub repo `ericstz/music_helper`. **Native Windows, no WSL** (section 2) |
| 5 | Beat tracker | Benchmark **Beat This!** vs **madmom DBN** in story B3, keep the better one |
| 6 | Keyboard | **Roland JUNO-DS88** (section 3, MIDI) |
| 7 | MIDI access | Directly in the server on Windows. Replaces the planned bridge. Built (E1) on `winmm.dll` through ctypes, not python-rtmidi: no rtmidi wheel for Python 3.14 and no C++ compiler on this PC; winmm is what rtmidi uses on Windows anyway. This Windows build shares MIDI ports between programs (no "busy" seen); the busy path stays for older drivers |
