"""Render a synthetic test song with known tempo, beats, bars and chords.

Chords are rendered as detuned saw-wave voicings over a bass note; drums are a kick on the
downbeat (and beat 3 in 4/4), a snare on the other beats, and hi-hats on eighth notes.
Writes an int16 WAV plus a ground-truth JSON next to it.

Chord symbols: root (C, C#, Db, ...) + suffix: "" m 7 maj7 m7 mmaj7 6 m6 dim dim7 m7b5 aug sus2 sus4.
The truth JSON has v0.1 labels ("C:maj", "A:min") in `chords` and BTC / mir_eval labels
("C", "G:7", "A:min7") in `btc_chords`.

Usage:  python -I reference/synth.py out.wav [bpm] [progression] [beats_per_bar] [sample_rate]
        e.g. python -I reference/synth.py reference/audio/test.wav 96 "C G7 Am7 Fmaj7" 4 22050
"""

import json
import re
import sys

import numpy as np

SR = 44100
NOTE = {"C": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3, "E": 4, "F": 5, "F#": 6, "Gb": 6,
        "G": 7, "G#": 8, "Ab": 8, "A": 9, "A#": 10, "Bb": 10, "B": 11}  # fmt: skip
SHARP_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
# suffix -> (BTC quality, intervals)
SUFFIX = {
    "": ("maj", (0, 4, 7)), "m": ("min", (0, 3, 7)), "7": ("7", (0, 4, 7, 10)),
    "maj7": ("maj7", (0, 4, 7, 11)), "m7": ("min7", (0, 3, 7, 10)),
    "mmaj7": ("minmaj7", (0, 3, 7, 11)), "6": ("maj6", (0, 4, 7, 9)), "m6": ("min6", (0, 3, 7, 9)),
    "dim": ("dim", (0, 3, 6)), "dim7": ("dim7", (0, 3, 6, 9)), "m7b5": ("hdim7", (0, 3, 6, 10)),
    "aug": ("aug", (0, 4, 8)), "sus2": ("sus2", (0, 2, 7)), "sus4": ("sus4", (0, 5, 7)),
}  # fmt: skip


def parse(ch):
    """'F#m7' -> (6, 'min7', (0, 3, 7, 10))."""
    m = re.fullmatch(r"([A-G][#b]?)(.*)", ch)
    if not m or m.group(2) not in SUFFIX:
        raise ValueError(f"unknown chord symbol {ch!r}")
    quality, intervals = SUFFIX[m.group(2)]
    return NOTE[m.group(1)], quality, intervals


def btc_label(root, quality):
    name = SHARP_NAMES[root]
    return name if quality == "maj" else f"{name}:{quality}"


def v01_label(root, quality):
    q = {"maj": "maj", "min": "min"}.get(quality, quality)
    return f"{SHARP_NAMES[root]}:{q}"


def saw(freq, n, rng, sr):
    t = np.arange(n) / sr
    out = np.zeros(n)
    for detune in (-0.004, 0.0, 0.004):
        ph = rng.random()
        out += 2.0 * (((freq * (1 + detune)) * t + ph) % 1.0) - 1.0
    return out / 3


def env(n, sr, attack=0.01, release=0.08):
    e = np.ones(n)
    a, r = int(attack * sr), int(release * sr)
    e[:a] = np.linspace(0, 1, a)
    e[-r:] = np.linspace(1, 0, r)
    return e


def render(bpm=96, progression="C G Am F", bars_per_chord=1, repeats=3, seed=0,
           beats_per_bar=4, sr=SR):  # fmt: skip
    """Returns (int16 samples at `sr`, truth dict). Defaults reproduce the v0.1 test songs."""
    rng = np.random.default_rng(seed)
    chords = progression.split() * repeats
    beat = 60.0 / bpm
    intro = 1.0  # seconds before the first chord
    beats_per_chord = beats_per_bar * bars_per_chord
    n_beats = len(chords) * beats_per_chord
    total = intro + n_beats * beat + 1.0
    out = np.zeros(int(total * sr))
    truth_chords, btc_chords, beats, downbeats = [], [], [], []
    for ci, ch in enumerate(chords):
        root, quality, intervals = parse(ch)
        t0 = intro + ci * beats_per_chord * beat
        dur = beats_per_chord * beat
        s0, n = int(t0 * sr), int(dur * sr)
        midi_root = 48 + root  # C3..B3
        notes = [midi_root + i for i in intervals] + [midi_root + 12]
        pad = sum(saw(440 * 2 ** ((m - 69) / 12), n, rng, sr) for m in notes) * (0.12 * 4 / len(notes))
        bass = saw(440 * 2 ** ((midi_root - 12 - 69) / 12), n, rng, sr) * 0.18
        out[s0:s0 + n] += (pad + bass) * env(n, sr)
        truth_chords.append([t0, t0 + dur, v01_label(root, quality)])
        btc_chords.append([t0, t0 + dur, btc_label(root, quality)])
    for b in range(n_beats):
        t = intro + b * beat
        beats.append(t)
        pos = b % beats_per_bar
        if pos == 0:
            downbeats.append(t)
        s = int(t * sr)
        if pos == 0 or (beats_per_bar == 4 and pos == 2):  # kick
            n = int(0.25 * sr)
            tt = np.arange(n) / sr
            f = 50 + 100 * np.exp(-tt * 30)
            out[s:s + n] += 0.6 * np.sin(2 * np.pi * np.cumsum(f) / sr) * np.exp(-tt * 12)
        else:  # snare
            n = int(0.18 * sr)
            out[s:s + n] += 0.25 * rng.standard_normal(n) * np.exp(-np.arange(n) / sr * 25)
        for h in (0, 0.5):  # hats
            sh, n = int((t + h * beat) * sr), int(0.04 * sr)
            out[sh:sh + n] += 0.06 * rng.standard_normal(n) * np.exp(-np.arange(n) / sr * 90)
    out = out / max(1e-9, np.abs(out).max()) * 0.8
    truth = {"bpm": bpm, "beats_per_bar": beats_per_bar, "sample_rate": sr, "beats": beats,
             "downbeats": downbeats, "chords": truth_chords, "btc_chords": btc_chords}  # fmt: skip
    return (out * 32767).astype(np.int16), truth


if __name__ == "__main__":
    import soundfile as sf
    from pathlib import Path

    path = Path(sys.argv[1])
    bpm = float(sys.argv[2]) if len(sys.argv) > 2 else 96
    prog = sys.argv[3] if len(sys.argv) > 3 else "C G Am F"
    bpb = int(sys.argv[4]) if len(sys.argv) > 4 else 4
    rate = int(sys.argv[5]) if len(sys.argv) > 5 else SR
    pcm, truth = render(bpm, prog, beats_per_bar=bpb, sr=rate)
    path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(path, pcm, rate, subtype="PCM_16")
    path.with_suffix(".json").write_text(json.dumps(truth, indent=1))
    print(f"wrote {path} ({len(pcm) / rate:.1f}s)")
