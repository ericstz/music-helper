"""Render a synthetic test song with known tempo, beats and chords.

Chords are rendered as detuned saw-wave triads over a bass note; drums are a
kick on beats 1 and 3, a snare on 2 and 4, and hi-hats on eighth notes.
Writes a 44.1 kHz int16 WAV plus a ground-truth JSON next to it.

Usage:  python -I reference/synth.py out.wav [bpm] [progression]
        e.g. python -I reference/synth.py reference/audio/test.wav 96 "C G Am F"
"""
import json
import sys

import numpy as np

SR = 44100
NOTE = {"C": 0, "C#": 1, "D": 2, "D#": 3, "E": 4, "F": 5, "F#": 6, "G": 7, "G#": 8, "A": 9, "A#": 10, "B": 11}


def parse(ch):
    minor = ch.endswith("m")
    return NOTE[ch[:-1] if minor else ch], minor


def saw(freq, n, rng):
    t = np.arange(n) / SR
    out = np.zeros(n)
    for detune in (-0.004, 0.0, 0.004):
        ph = rng.random()
        out += 2.0 * (((freq * (1 + detune)) * t + ph) % 1.0) - 1.0
    return out / 3


def env(n, attack=0.01, release=0.08):
    e = np.ones(n)
    a, r = int(attack * SR), int(release * SR)
    e[:a] = np.linspace(0, 1, a)
    e[-r:] = np.linspace(1, 0, r)
    return e


def render(bpm=96, progression="C G Am F", bars_per_chord=1, repeats=3, seed=0):
    rng = np.random.default_rng(seed)
    chords = progression.split() * repeats
    beat = 60.0 / bpm
    intro = 1.0  # seconds of drums-free silence-ish lead-in (no chord)
    n_beats = len(chords) * 4 * bars_per_chord
    total = intro + n_beats * beat + 1.0
    out = np.zeros(int(total * SR))
    truth_chords, beats = [], []
    for ci, ch in enumerate(chords):
        root, minor = parse(ch)
        t0 = intro + ci * 4 * bars_per_chord * beat
        dur = 4 * bars_per_chord * beat
        s0, n = int(t0 * SR), int(dur * SR)
        midi_root = 48 + root  # C3..B3
        notes = [midi_root, midi_root + (3 if minor else 4), midi_root + 7, midi_root + 12]
        pad = sum(saw(440 * 2 ** ((m - 69) / 12), n, rng) for m in notes) * 0.12
        bass = saw(440 * 2 ** ((midi_root - 12 - 69) / 12), n, rng) * 0.18
        out[s0:s0 + n] += (pad + bass) * env(n)
        name = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"][root]
        truth_chords.append([t0, t0 + dur, f"{name}:{'min' if minor else 'maj'}"])
    for b in range(n_beats):
        t = intro + b * beat
        beats.append(t)
        s = int(t * SR)
        if b % 2 == 0:  # kick
            n = int(0.25 * SR)
            tt = np.arange(n) / SR
            f = 50 + 100 * np.exp(-tt * 30)
            out[s:s + n] += 0.6 * np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-tt * 12)
        else:  # snare
            n = int(0.18 * SR)
            out[s:s + n] += 0.25 * rng.standard_normal(n) * np.exp(-np.arange(n) / SR * 25)
        for h in (0, 0.5):  # hats
            sh, n = int((t + h * beat) * SR), int(0.04 * SR)
            out[sh:sh + n] += 0.06 * rng.standard_normal(n) * np.exp(-np.arange(n) / SR * 90)
    out = out / max(1e-9, np.abs(out).max()) * 0.8
    return (out * 32767).astype(np.int16), {"bpm": bpm, "beats": beats, "chords": truth_chords}


if __name__ == "__main__":
    import soundfile as sf
    from pathlib import Path

    path = Path(sys.argv[1])
    bpm = float(sys.argv[2]) if len(sys.argv) > 2 else 96
    prog = sys.argv[3] if len(sys.argv) > 3 else "C G Am F"
    pcm, truth = render(bpm, prog)
    path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(path, pcm, SR, subtype="PCM_16")
    path.with_suffix(".json").write_text(json.dumps(truth, indent=1))
    print(f"wrote {path} ({len(pcm) / SR:.1f}s)")
