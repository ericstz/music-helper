"""Synthetic test songs shared by the reference scripts and the server tests (numpy only).

Every quality of BTC's vocabulary appears at least once, plus a 3/4 song; v0.1's two songs are
kept for continuity. All rendered at 22.05 kHz (BTC's and Beat This!'s rate).
"""

import numpy as np

import synth

SR = 22050
REPEATS = 2

SONGS = {
    "pop7": {"bpm": 96, "progression": "C G7 Am7 Fmaj7", "beats_per_bar": 4},
    "jazz": {"bpm": 110, "progression": "Dm7 G7 Cmaj7 A7 Bm7b5 E7 Am6 Am", "beats_per_bar": 4},
    "waltz": {"bpm": 90, "progression": "F Dm Gsus4 C7", "beats_per_bar": 3},
    "color": {"bpm": 100, "progression": "Esus2 Caug Bdim7 Ammaj7 D6 Gm6 F#dim Bb", "beats_per_bar": 4},
    "v01_96": {"bpm": 96, "progression": "C G Am F", "beats_per_bar": 4},
    "v01_128": {"bpm": 128, "progression": "Dm A# F C", "beats_per_bar": 4},
}


def render(params, repeats=REPEATS, sr=SR):
    """-> (float32 mono samples in [-1, 1), truth dict). Scaling as librosa.load of int16."""
    pcm, truth = synth.render(params["bpm"], params["progression"], repeats=repeats,
                              beats_per_bar=params["beats_per_bar"], sr=sr)
    return pcm.astype(np.float32) / 32768.0, truth
