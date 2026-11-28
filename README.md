# Music Helper

A personal Chordify-style Android app. You give it a YouTube link, an audio file or the
microphone, and it shows the song's chords on a beat grid that follows playback. All
analysis runs on the tablet.

## How it works

```
audio ─► mono 44.1 kHz ─┬─► log-filtered spectrogram (10 fps) ─► CNN (ONNX) ─► CRF ─► chord per 100 ms
                        └─► spectral-flux onsets (100 fps) ─► tempo ─► DP beat tracker ─► beats
                                                                    │
                    chord per beat (majority vote) ◄────────────────┘ ─► bars (downbeat = where chords change) ─► key
```

* **Chord model**: a port of [madmom](https://github.com/CPJKU/madmom)'s CNN + CRF chord recognizer
  (Korzeniowski & Widmer 2016). It recognizes 24 major/minor chords plus "no chord".
  The weights come from `madmom_models` and are licensed **CC BY-NC-SA 4.0**, so this app is
  for non-commercial use only.
* **Beat tracking**: Ellis (2007) dynamic programming, the same method as `librosa.beat.beat_track`.
* **YouTube**: [NewPipeExtractor](https://github.com/TeamNewPipe/NewPipeExtractor). Downloading from
  YouTube is against YouTube's Terms of Service; this is for personal use. When YouTube changes
  something and links stop working, bump the version in `ytsource/build.gradle.kts`.

## Layout

| Path | What | Python/Node analogy |
|---|---|---|
| `reference/` | Python reference implementation; writes the model files and golden test data | the spec |
| `engine/` | Pure Kotlin analysis engine, unit-tested on the PC against `reference/` | a plain npm package |
| `ytsource/` | YouTube link → audio download (pure Kotlin, has a CLI) | a plain npm package |
| `app/` | Android UI (Jetpack Compose), decoding, microphone, player | the frontend |

## Common commands

Run these from this folder in PowerShell. `JAVA_HOME` and `ANDROID_HOME` are set in your user
environment; open a new terminal if a command can't find them.

```powershell
.\gradlew.bat :engine:test                      # engine tests (compare with Python golden data)
.\gradlew.bat :app:assembleRelease              # build app\build\outputs\apk\release\app-release.apk
adb install -r app\build\outputs\apk\release\app-release.apk   # install / update on the tablet (keeps songs)
.\gradlew.bat :ytsource:run --args="<youtube url> reference/audio"   # test a YouTube download on the PC
```

`adb` is in `%LOCALAPPDATA%\Android\Sdk\platform-tools`. The tablet needs USB debugging enabled.

### Regenerating the model and golden data (Python)

```powershell
python -m venv .venv; .venv\Scripts\pip install numpy scipy soundfile onnx onnxruntime
# third_party/ holds madmom's source + models (not in git): see reference/chords_ref.py for paths
.venv\Scripts\python -I reference\export_model.py       # -> app/src/main/assets + engine golden files
.venv\Scripts\python -I reference\make_golden_beats.py  # synthetic test songs
```

madmom's `.pkl` model files are loaded with `reference/safe_pickle.py`, which rebuilds numpy
arrays only and never runs madmom code.

## Known limits / ideas

* Only major/minor triads (no 7ths, sus, inversions), like madmom's model. Fast passing chords get smoothed out.
* Bars assume 4/4.
* Possible next steps: show the YouTube video, loop a section, live chord mode with a running grid,
  a 7th-chord model.
