# Plan: Music Helper v2, PC backend + tablet client on the LAN

Status: **plan only, nothing built yet. Decisions taken (section 10).** Branch `pc-backend`.
Date: 2026-11-28.

## 1. Goal

Get richer chords (7ths, maj7, m7, sus, dim, aug, 6ths) by running a larger chord model on this
PC. The tablet becomes a client on the home network. The PC sits in the same room as the piano
and gets switched on before practice. No cloud and no Home Assistant server (too slow).

The v0.1 offline Android app stays on `master` as a fallback for when the PC is off.

## 1b. Product: what it's for

You play **piano**, with a **USB MIDI keyboard plugged into this PC**, the tablet on the music stand,
in the same room. So the product is more than a chord viewer: it's a **practice partner** that
hears the song (audio models) and knows exactly what you play (MIDI).

| Journey | What you do | What the app does |
|---|---|---|
| **Learn a song** | Share a YouTube video to the app | Chords with 7ths/sus/etc. on a beat grid with real bars, the video in sync, piano voicings, Simplify toggle, transpose |
| **Play along** | Press play and play the chords | Each beat cell turns **green/orange/red**: right chord / partly right (some chord tones) / wrong. "Now you're playing: Am7/G" shown live |
| **Practice a hard part** | Select bars → loop A–B, slow down to 0.5×, speed up gradually | Loop + speed ramp (+5% per clean pass); optional **wait mode**: the video pauses at each chord change until you play that chord |
| **Hear just the band** *(phase 5)* | Turn on "mute piano" | Plays the Demucs stem without piano, so you replace the song's piano part |
| **Review** | After a session | Accuracy per section, the chords you miss most, your takes saved as MIDI |
| **Free play** | Play without a song | The tablet names the chord you play (exact, from MIDI): a chord dictionary at your fingertips |

Design principles: big, glanceable text readable from the bench (the tablet is about 60–80 cm
away), no tiny controls while playing, a dark theme by default, landscape first (the tablet on a
stand).

## 2. The machine (measured 2026-11-28)

| | |
|---|---|
| CPU | Intel i7-14700KF, 20 cores / 28 threads |
| GPU | NVIDIA RTX 5080 (Blackwell: needs CUDA 12.8+ builds of PyTorch) |
| RAM | 32 GB |
| Network | Wi-Fi, `192.168.50.44` (DHCP) |
| WSL | 2.6.3, no `.wslconfig` yet |
| Target dev env | [dev-setup](https://github.com/ericstz/dev-setup): WSL2 Ubuntu 24.04, uv + Python 3.14, Node 24 (fnm), Vite + React, code in `~/code` |

## 3. Architecture

```
 Tablet (Chrome, installed as a PWA)                 PC (WSL2 Ubuntu, ~/code/music_helper)
 ┌──────────────────────────────┐   HTTPS (LAN)    ┌──────────────────────────────────────────┐
 │ web/  Vite + React + TS      │ ───────────────► │ server/  FastAPI (uv, Python)            │
 │  • library, add link/share   │ ◄─────────────── │  • REST API + SSE job progress           │
 │  • song view: YouTube embed  │   JSON, audio    │  • serves the built web/ as static files │
 │    or audio, chord grid,     │                  │  • job worker (1 at a time, uses GPU)    │
 │    diagrams, transpose/capo  │                  │     yt-dlp → ffmpeg → models → JSON      │
 └──────────────────────────────┘                  │  • SQLite + files in ~/music-helper-data │
                                                   └──────────────────────────────────────────┘
```

### MIDI keyboard (USB on the PC)

```
 MIDI keyboard ──USB──► Windows ──► midi-bridge (Windows side, ~50 lines Python: mido + python-rtmidi)
                                        │ WebSocket to 127.0.0.1 (shared with WSL in mirrored mode)
                                        ▼
                                  server/ (WSL) ── WebSocket /ws/midi ──► tablet: live chord name,
                                                                         play-along scoring, wait mode
```

- **Why a Windows-side bridge:** WSL2 doesn't see USB devices. `usbipd-win` can attach the
  keyboard to WSL, but the WSL kernel lacks the USB-audio/ALSA MIDI drivers without a custom
  kernel. Windows' own MIDI stack works without setup.
- The bridge is a single script with inline dependencies (PEP 723) run by **uv for Windows**
  (`uv run --script scripts/midi_bridge.py`); the same desktop launcher starts it. This is the
  one exception to dev-setup's "nothing on the Windows side" rule (a `winget install astral-sh.uv`).
- **Alternative with nothing on Windows:** the Web MIDI API in Chrome on the PC (a tab open at
  `https://localhost`). Rejected as the default: a browser tab has to stay open on the PC.
- **Chord naming from MIDI** is exact and done on the server: held notes → pitch-class set → best
  match in the same chord vocabulary as BTC (+ inversions: `Am7/G`), with sustain-pedal
  handling.
- **Scoring runs on the tablet.** It knows its own player time; MIDI events arrive over the LAN in
  about 5–30 ms (Wi-Fi), well inside a beat-level tolerance. No clock synchronization needed at
  first; a calibration step ("play along with 4 clicks") can measure and correct a constant
  latency.
- Scoring rule per beat: compare the pitch classes held during that beat with the target chord
  (respecting Simplify). Root + quality correct → green; ≥2 chord tones → orange; else red.
  Voicing and inversion don't matter.
- *(Optional)* **MIDI out:** if your keyboard has its own sounds, "demo" sends the suggested
  voicing to the keyboard so you hear it through its speakers.
- **Bonus:** MIDI covers the old "live microphone" use case for piano, so the mic (and its
  HTTPS need) becomes optional.

### Why a web app on the tablet, not the Android app as a thin client

| | Web app (PWA), **recommended** | Kotlin Android thin client |
|---|---|---|
| Your stack | React/TS, which you already use | Kotlin/Compose, new to you |
| Updates | Refresh the page | Rebuild the APK, `adb install` |
| Video | Official YouTube IFrame player, synced with the grid (the Chordify experience) | Needs a WebView or ExoPlayer |
| Build tools | npm only | Gradle + Android SDK on Windows (outside WSL) |
| Catch | Installable PWA, Share target and microphone all **require HTTPS**, see section 6 | None |

### Pipeline on the PC

| Step | Tool | Notes |
|---|---|---|
| Download | **yt-dlp** (Python package) | Much more robust than NewPipe, and updated with `uv lock --upgrade-package yt-dlp`. Recent versions need an external JS runtime (**deno**) for YouTube: verify when building |
| Decode | ffmpeg (apt) | to mono 22.05 kHz for BTC, 44.1 kHz/22.05 kHz for beats |
| Chords | **BTC large vocabulary** (`jayg996/BTC-ISMIR19`, MIT, `btc_model_large_voca.pt`) | ~170 classes (12 roots × 14 qualities + N + X; verify in `idx2voca_chord`). Constant-Q input (22.05 kHz, hop 2048, 144 bins, 24 per octave), 108-frame windows (~10 s). **Fix:** the original runs windows without overlap, so use overlapping windows and keep each window's middle part |
| Beats + downbeats | **Beat This!** (CPJKU 2024, PyTorch) **or** madmom's RNN + DBN downbeat tracker (installs fine on Linux) | Real bar lines and time signature (3/4, 6/8), instead of v0.1's "chords change on beat 1" guess. Check the license and accuracy of both at build time |
| Grid + key | our code, ported from `engine/` (ChordGrid, KeyEstimator) | Same beat-synchronous majority vote |
| *(optional)* Stems | **Demucs** `htdemucs_6s` (MIT) | Separates piano, bass, vocals, drums, guitar, other. Practice feature: **mute the piano in the song and play along**; also lets chords be detected on the stems without vocals. About 10 s per song on the RTX 5080 |

On compute: BTC is small (8 layers, hidden size 128), so the CPU alone would take a few seconds
per song. The GPU matters for Demucs and for adding bigger models later. Loading checkpoints:
`torch.load(..., weights_only=True)` only, never full pickle loading (same caution as v0.1's
`safe_pickle.py`).

### API sketch

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/songs` `{url}` or multipart file | create an analysis job → `{job_id}` (returns the existing song if the video is already analyzed) |
| GET | `/api/jobs/{id}/events` | SSE progress: `downloading 35%`, `chords`, `beats`, `done` |
| GET | `/api/songs` | library |
| GET | `/api/songs/{id}` | analysis JSON: beats, downbeats, chord per beat (full and simplified), key, tempo, time signature |
| GET | `/api/songs/{id}/audio` | audio with HTTP Range support (seeking) |
| GET | `/api/songs/{id}/stems/{name}` | optional, Demucs stems |
| PATCH / DELETE | `/api/songs/{id}` | transpose/capo/title per song, delete |
| GET | `/api/health` | the tablet shows "PC offline" when this fails (and "keyboard not connected") |
| WS | `/ws/midi` | live MIDI note on/off + the server's current chord name for what you hold |
| POST | `/api/songs/{id}/sessions` | save a practice take: MIDI events + per-beat results, for review |

Storage: **SQLite** (single user, no server). This is a deliberate exception to dev-setup's
"Postgres in Docker" default, which would be overkill here. Audio and stems are kept as files.

### Web UI (port of the v0.1 screens)

- **Library** with thumbnails, key, BPM. Add by pasting a link or by sharing from the YouTube app
  (PWA `share_target`).
- **Song view:** YouTube player (or an audio-only player), NOW/NEXT chord, a strip of the song's
  chords, and a beat grid with real bar lines. The grid follows the player's current time; tap a
  beat to seek.
- **Controls:** transpose, capo, speed (`playbackRate`, pitch preserved), **Simplify** toggle
  (G7 → G, Am7 → Am), instrument: piano (default for you), guitar, ukulele.
- **Diagrams:** SVG. Piano voicings are generated from the chord's notes; guitar/ukulele shapes come
  from a table per chord quality, with a generated fallback.
- Stack, following dev-setup: Vite + React + TS, Tailwind 4, SWR, lucide-react.

## 4. Repo layout on this branch

```
music_helper/            (to be cloned into WSL: ~/code/music_helper)
├── app/ engine/ ytsource/ reference/    v0.1 Android app (unchanged)
├── server/              NEW  uv project: FastAPI + pipeline + tests
│   ├── pyproject.toml   torch from the CUDA 12.8 index ([tool.uv.index]), ruff/mypy/pytest from templates
│   ├── src/music_helper_server/{api,pipeline,models,store}/
│   ├── third_party/     BTC code + weights (gitignored, fetched by a script)
│   └── tests/           golden tests, see section 7
├── web/                 NEW  Vite + React + TS (+ .node-version 24)
├── scripts/             start-server.ps1 (Windows launcher), fetch-models.sh, make-cert.sh
└── docs/plan-pc-backend.md
```

The repo goes to a private GitHub repo `ericstz/music_helper`, then gets cloned into WSL
(decision 4).

## 5. Running it day to day

1. Switch the PC on, then double-click **"Music Helper server"** on the desktop. It runs
   `wsl -d Ubuntu-24.04 -- bash -lc "cd ~/code/music_helper/server && uv run music-helper-server"`.
   Optional: start it at login with a Task Scheduler entry.
2. On the tablet, open the installed **Music Helper** PWA. It shows "PC offline" until the server answers.
3. Find a song in the YouTube app → Share → Music Helper.

## 6. Networking and HTTPS (the fiddly part)

| Need | How | Who |
|---|---|---|
| WSL server reachable from the LAN | `.wslconfig`: `[wsl2] networkingMode=mirrored` (plus memory/processors per dev-setup). Then the server listens on `0.0.0.0:8443` inside WSL and is reachable at `192.168.50.44:8443` | You (dev-setup rule: you edit `.wslconfig`) |
| Firewall | Windows Defender inbound rule for TCP 8443, **Private** profile, remote address `192.168.50.0/24` only. With mirrored mode also the Hyper-V firewall rule (`New-NetFirewallHyperVRule`). Admin PowerShell; I'll print the exact commands | You |
| Stable address | DHCP reservation for this PC on your router (so the bookmark and certificate keep working) | You |
| HTTPS (needed for PWA install, Share target, microphone) | **Option A, recommended:** `mkcert` creates a local CA and a certificate for `192.168.50.44`. Install the CA on the tablet once (Settings → Security → Install certificate → CA certificate). Verify that Chrome on Android 14 trusts it. **Option B:** Tailscale on both devices (HTTPS `*.ts.net` names, works from anywhere), but adds a third-party service | Mostly me; the tablet step is yours |
| Auth | LAN only and firewall-restricted, so none at first. Optional shared token in a `.env` | — |

## 7. How we verify (same discipline as v0.1)

- **Chords:** run BTC's own `test.py` on the synthetic songs, the madmom test clip and one real
  song, save its `.lab` output as golden files, and check our pipeline produces identical labels
  (before the overlap fix), then measure the effect of the fix on the synthetic songs with known
  chords.
- **Beats:** synthetic songs with known beats and bars (extend `reference/synth.py` with 3/4 and
  7th chords) → beat error < 20 ms, correct downbeats, correct 7th-chord labels.
- **API:** pytest + httpx `TestClient`; SSE job run end to end on a short clip.
- **Web:** vitest for grid/transpose/simplify logic; screenshots at the tablet's sizes
  (1200×2000 portrait, 2000×1200 landscape) with headless Chrome, then on the real tablet over
  adb (Windows `adb.exe` from WSL).
- **Timing:** report seconds per stage for a 4-minute song (CPU vs GPU).

## 8. Phases

| # | Phase | Done when |
|---|---|---|
| 0 | Dev env (you) + project prerequisites below | `verify.sh` passes, `nvidia-smi` works in WSL, repo cloned in `~/code` |
| 1 | `server/` pipeline as a CLI: `uv run mh analyze <url\|file>` → JSON | golden tests pass; real song analyzed with 7ths |
| 2 | API + job worker + SQLite + audio Range serving | pytest green; curl session from the tablet over LAN (HTTP first) |
| 3 | `web/`: library, song view, grid, diagrams, controls | screenshots OK at both orientations |
| 4 | HTTPS + PWA + share target + desktop launcher | Share from the YouTube app on the tablet opens the song |
| 5 | **MIDI:** Windows bridge → `/ws/midi`, free-play chord naming, live "you're playing" | pressing keys on the keyboard shows the right chord name on the tablet in under 50 ms |
| 6 | **Practice:** play-along scoring, loop A–B + speed ramp, wait mode, session review | a recorded take scores correctly against a synthetic song |
| 7 | Extras, pick some: MIDI-out voicing demo, mic live mode, chord sheet PDF/print, offline fallback to v0.1 (Demucs / mute piano: deferred, decision 3) | per feature |

## 9. Additions dev-setup needs for this project

Suggestions for your dev-setup update (not applied):

- apt: `ffmpeg` (decoding; yt-dlp also uses it).
- **deno** (JS runtime yt-dlp uses for YouTube): `curl -fsSL https://deno.land/install.sh | sh`.
- **NVIDIA in WSL:** only the normal Windows NVIDIA driver is needed (no Linux driver inside WSL).
  Add `nvidia-smi` as an optional check to `verify.sh`.
- `.wslconfig` example: add `networkingMode=mirrored` (and optionally `[experimental] hostAddressLoopback=true`).
- `mkcert` (apt `libnss3-tools` + the mkcert binary) for LAN HTTPS.
- **Windows side, for the MIDI bridge:** `winget install astral-sh.uv` (uv on Windows runs the bridge
  script with its own dependencies; nothing else on Windows).
- Python version: the pin is 3.14. If PyTorch, librosa/numba or Demucs have no 3.14 wheels when
  we start, the project pins 3.13 in `server/.python-version` (your rule: I'll ask before
  changing it).

## 10. Decisions (2026-11-28)

| # | Question | Decision |
|---|---|---|
| 1 | Tablet client | **PWA** (Vite + React), installed from Chrome on the tablet |
| 2 | HTTPS on the LAN | **mkcert** local CA, installed once on the tablet |
| 3 | Demucs stems / "mute the piano" | **Not now.** Revisit after phase 6 if still wanted (so phase 7 no longer includes it by default) |
| 4 | Repo | **Private GitHub repo** `ericstz/music_helper`, cloned into WSL `~/code/music_helper`. The MIDI bridge still runs on Windows: uv for Windows runs the script straight from the WSL path (`\\wsl.localhost\Ubuntu-24.04\home\<user>\code\music_helper\scripts\midi_bridge.py`), so the repo doesn't need to live on Windows. Private because `chord_cnn.onnx` comes from CC BY-NC-SA weights |
| 5 | Beat tracker | Benchmark **Beat This!** vs **madmom DBN** on the test songs in phase 1, keep the better one |
| 6 | Keyboard | **Roland JUNO-DS88**, see below |
| 7 | MIDI bridge | **uv on Windows via winget** |

### Roland JUNO-DS88 notes (check on the instrument in phase 5)

- USB "computer" port, USB MIDI. Expect to use the **GENERIC** USB driver mode (class compliant,
  no Roland driver); the mode is in the synth's system menu. Check which mode it is in.
- It's a synth with its own sounds and **line/headphone outputs but no built-in speakers**: the
  "demo voicing" feature (MIDI out to the JUNO) plays through whatever you listen to it with.
  That stays an optional phase 7 feature.
- Sustain pedal: the scoring handles CC64 (sustain pedal), so held notes count while the pedal is down.
- **Gotcha:** classic Windows MIDI lets only one program open a port at a time. If a DAW or
  Roland editor has the JUNO open, the bridge can't, and the reverse. The bridge must report this
  clearly ("MIDI port busy") rather than fail silently. Newer Windows MIDI Services (multi-client)
  may remove this limit: check at build time.
- 88 keys: scoring treats the lowest held note as the bass, for inversions (`Am7/G`).
