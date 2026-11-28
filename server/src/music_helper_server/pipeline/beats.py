"""Beats, downbeats (bar lines), time signature and tempo (story B4).

Beat This! (vendor/beat_this) gives frame-wise beat and downbeat probabilities at 50 fps. Its
"minimal" peak picking does not enforce a regular pulse (on a real pop song it added ~20 beats in
two passages); upstream relies on madmom's DBN for that, which cannot be installed here. So the
default postprocessing is:

1. beats: tempo from the autocorrelation of the beat activation, then Ellis (2007) dynamic
   programming on that activation (the v0.1 tracker, fed with the network's output instead of a
   spectral flux),
2. bars: the meter (3 or 4 beats) and phase whose beats have the highest mean downbeat
   probability.

Assumes one meter per song and a smoothly varying tempo. Measurements: docs/results-b4-beats.md.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import numpy as np
import numpy.typing as npt
import torch

from music_helper_server.vendor.beat_this import BeatThisTracker
from music_helper_server.vendor.beat_this.inference import FPS, postprocess_minimal

FloatArray = npt.NDArray[np.float64]
Postprocess = Literal["regular", "minimal"]


@dataclass(frozen=True)
class Beats:
    """Times in seconds. Every downbeat is also a beat."""

    beats: FloatArray
    downbeats: FloatArray
    beats_per_bar: int
    bpm: float


def beats_per_bar(beats: FloatArray, downbeats: FloatArray, default: int = 4) -> int:
    """Most common number of beats between consecutive downbeats (2..7), else `default`."""
    if len(downbeats) < 2:
        return default
    counts = np.diff(np.searchsorted(beats, downbeats))
    counts = counts[(counts >= 2) & (counts <= 7)]
    if len(counts) == 0:
        return default
    values, freq = np.unique(counts, return_counts=True)
    return int(values[np.argmax(freq)])


def tempo(beats: FloatArray) -> float:
    """BPM from the mean inter-beat interval, ignoring gaps outside 0.5-1.5x the median.

    Beat times are quantized to 20 ms frames, so a single interval (or the median) is too coarse:
    at 113 BPM intervals alternate between 0.52 and 0.54 s.
    """
    if len(beats) < 2:
        return 0.0
    ibi = np.diff(beats)
    med = np.median(ibi)
    ibi = ibi[(ibi > 0.5 * med) & (ibi < 1.5 * med)]
    return float(60.0 / ibi.mean())


def estimate_period(
    activation: FloatArray, fps: int = FPS, min_bpm: float = 50, max_bpm: float = 220,
    prior_bpm: float = 120,
) -> float:  # fmt: skip
    """Beat period in frames: autocorrelation peak weighted by a log-normal prior (1 octave)."""
    x = activation - activation.mean()
    n = len(x)
    lo, hi = int(60 * fps / max_bpm), min(n - 1, int(60 * fps / min_bpm))
    if hi <= lo + 2:
        return 60 * fps / prior_bpm
    lags = np.arange(lo, hi + 1)
    ac = np.array([np.dot(x[: n - lag], x[lag:]) for lag in lags])
    prior = np.exp(-0.5 * (np.log2(60 * fps / lags) - np.log2(prior_bpm)) ** 2)
    score = ac * prior
    best = int(np.argmax(score))
    lag = float(lags[best])
    if 0 < best < len(score) - 1:  # parabolic refinement
        a, b, c = score[best - 1], score[best], score[best + 1]
        if (denom := a - 2 * b + c) != 0:
            lag += 0.5 * (a - c) / denom
    return lag


def dp_beats(
    activation: FloatArray, period: float, tightness: float = 100.0
) -> npt.NDArray[np.int64]:
    """Ellis (2007) dynamic programming: beat frames that follow the activation at ~period."""
    n = len(activation)
    if n == 0:
        return np.zeros(0, dtype=np.int64)
    window = np.arange(-round(2 * period), -round(period / 2) + 1)
    txwt = -tightness * np.log(-window / period) ** 2
    cum = np.zeros(n)
    back = np.full(n, -1, dtype=np.int64)
    for i in range(n):
        cand = i + window
        ok = cand >= 0
        if not ok.any():
            cum[i] = activation[i]
            continue
        scores = np.where(ok, cum[np.clip(cand, 0, None)] + txwt, -np.inf)
        j = int(np.argmax(scores))
        cum[i] = activation[i] + scores[j]
        back[i] = cand[j]
    # last beat: last local maximum of cum above half the median local-maximum score
    is_max = np.r_[False, (cum[1:-1] > cum[:-2]) & (cum[1:-1] >= cum[2:]), False]
    med = np.median(cum[is_max]) if is_max.any() else 0.0
    cands = np.nonzero(is_max & (cum > 0.5 * med))[0]
    i = int(cands[-1]) if len(cands) else int(np.argmax(cum))
    out = []
    while i >= 0:
        out.append(i)
        i = int(back[i])
    frames = np.array(out[::-1], dtype=np.int64)
    # trim weak beats at both ends (silence before/after the music)
    strength = activation[frames]
    if len(frames) == 0:
        return frames
    keep = np.nonzero(strength > 0.2 * strength.max())[0]
    return frames[keep[0] : keep[-1] + 1] if len(keep) else frames


def choose_bars(downbeat_act: FloatArray, beat_frames: npt.NDArray[np.int64]) -> tuple[int, int]:
    """(beats_per_bar, phase) in {3, 4} maximizing the mean downbeat probability on bar starts."""
    best = (4, 0)
    best_score = -1.0
    act = downbeat_act[beat_frames]
    for bpb in (4, 3):  # 4 first: on a tie, prefer 4/4
        for phase in range(bpb):
            sel = act[phase::bpb]
            if len(sel) == 0:
                continue
            # contrast: downbeats should stand out from the other beats of the bar
            others = np.delete(act, np.arange(phase, len(act), bpb))
            score = float(sel.mean() - (others.mean() if len(others) else 0.0))
            if score > best_score + 1e-9:
                best, best_score = (bpb, phase), score
    return best


def regular_postprocess(beat_logits: torch.Tensor, downbeat_logits: torch.Tensor) -> Beats:
    beat_act = torch.sigmoid(beat_logits).double().cpu().numpy()
    down_act = torch.sigmoid(downbeat_logits).double().cpu().numpy()
    frames = dp_beats(beat_act, estimate_period(beat_act))
    bpb, phase = choose_bars(down_act, frames)
    beats = frames / FPS
    downbeats = beats[phase::bpb]
    return Beats(beats=beats, downbeats=downbeats, beats_per_bar=bpb, bpm=tempo(beats))


class BeatTracker:
    def __init__(self, checkpoint: Path, device: str | None = None) -> None:
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.tracker = BeatThisTracker(checkpoint, self.device)

    def track(self, wav: npt.NDArray[np.floating], post: Postprocess = "regular") -> Beats:
        """wav: mono float samples at 22.05 kHz."""
        beat_logits, downbeat_logits = self.tracker.frames(wav)
        if post == "regular":
            return regular_postprocess(beat_logits, downbeat_logits)
        beats, downbeats = postprocess_minimal(beat_logits, downbeat_logits)
        return Beats(beats, downbeats, beats_per_bar(beats, downbeats), tempo(beats))
