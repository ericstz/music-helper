"""The analysis document of a song, and the pipeline that produces it.

Analysis JSON, schema_version 1. All times in seconds from the start of the audio.

    schema_version  1
    duration        audio length
    tempo_bpm       mean tempo
    beats_per_bar   3 or 4 (one meter per song)
    key             {tonic: 0-11 (C = 0), mode: "major" | "minor", name: "Ab major",
                     spelling: "flat" | "sharp" (how to name roots in this key), confidence}
                    or null
    beats           beat times, ascending
    downbeats       indices into `beats` of the bar starts (beats before the first one form a pickup)
    chords          chord per beat, BTC / mir_eval labels: "C", "C:min", "G:7", "A:min7", "N", "X"
                    (N = no chord, X = unknown); see pipeline/vocab.py for the 14 qualities
    chords_simple   the same with every quality reduced to maj/min ("G:7" -> "G", "B:hdim7" ->
                    "B:min"), the v0.1 vocabulary (Simplify toggle)
    segments        chord changes at the model's frame rate (~93 ms), finer than beats:
                    [{start, end, chord, simple}], contiguous from 0 to duration
    models          names and versions of the models used
"""

import time
from collections.abc import Callable
from typing import Literal

import numpy as np
import numpy.typing as npt
from pydantic import BaseModel

from music_helper_server.config import Settings, get_settings
from music_helper_server.pipeline.beats import BeatTracker
from music_helper_server.pipeline.chords import SAMPLE_RATE, ChordRecognizer
from music_helper_server.pipeline.grid import beat_chords, estimate_key
from music_helper_server.pipeline.vocab import chord_from_class

SCHEMA_VERSION: Literal[1] = 1
MODELS = {
    "chords": "BTC large vocabulary (jayg996/BTC-ISMIR19 @ 2682317), -23 LUFS + tuning compensation",
    "beats": "Beat This! final0 (CPJKU/beat_this @ b95c8ab) + DP post-processing",
}


class KeyInfo(BaseModel):
    tonic: int
    mode: Literal["major", "minor"]
    name: str
    spelling: Literal["flat", "sharp"]
    confidence: float


class Segment(BaseModel):
    start: float
    end: float
    chord: str
    simple: str


class Analysis(BaseModel):
    schema_version: Literal[1] = SCHEMA_VERSION
    duration: float
    tempo_bpm: float
    beats_per_bar: int
    key: KeyInfo | None
    beats: list[float]
    downbeats: list[int]
    chords: list[str]
    chords_simple: list[str]
    segments: list[Segment]
    models: dict[str, str] = MODELS


def _label(cid: int) -> str:
    return chord_from_class(cid).label


def _simple(cid: int) -> str:
    return chord_from_class(cid).simplified().label


def _segments(
    times: npt.NDArray[np.float64], classes: npt.NDArray[np.int64], duration: float
) -> list[Segment]:
    if len(classes) == 0:
        return []
    bounds = np.concatenate([[0.0], (times[1:] + times[:-1]) / 2, [duration]])
    out: list[Segment] = []
    start = 0
    for i in range(1, len(classes) + 1):
        if i == len(classes) or classes[i] != classes[start]:
            c = int(classes[start])
            out.append(
                Segment(
                    start=float(bounds[start]),
                    end=float(bounds[i]),
                    chord=_label(c),
                    simple=_simple(c),
                )
            )
            start = i
    return out


class Analyzer:
    """Loads both models once; analyze() runs decode-free analysis of 22.05 kHz mono audio."""

    def __init__(self, settings: Settings | None = None, device: str | None = None) -> None:
        s = settings or get_settings()
        self.chords = ChordRecognizer(s.btc_weights, device)
        self.beats = BeatTracker(s.beat_this_checkpoint, device)

    def analyze(
        self,
        wav: npt.NDArray[np.float32],
        timings: dict[str, float] | None = None,
        progress: Callable[[str], None] | None = None,
    ) -> Analysis:
        def stage(name: str, t0: float) -> float:
            t1 = time.perf_counter()
            if timings is not None:
                timings[name] = t1 - t0
            return t1

        t = time.perf_counter()
        if progress:
            progress("chords")
        frames = self.chords.recognize(wav)
        t = stage("chords", t)
        if progress:
            progress("beats")
        b = self.beats.track(wav)
        t = stage("beats", t)
        per_beat = beat_chords(b.beats, frames.times, frames.classes, frames.confidence)
        key = estimate_key(per_beat)
        duration = len(wav) / SAMPLE_RATE
        downbeat_idx = [int(i) for i in np.searchsorted(b.beats, b.downbeats)]
        result = Analysis(
            duration=duration,
            tempo_bpm=round(b.bpm, 2),
            beats_per_bar=b.beats_per_bar,
            key=None
            if key is None
            else KeyInfo(
                tonic=key.tonic,
                mode="minor" if key.minor else "major",
                name=key.name,
                spelling="flat" if key.prefers_flats else "sharp",
                confidence=round(key.confidence, 3),
            ),
            beats=[round(float(x), 3) for x in b.beats],
            downbeats=downbeat_idx,
            chords=[_label(int(c)) for c in per_beat],
            chords_simple=[_simple(int(c)) for c in per_beat],
            segments=_segments(frames.times, frames.classes, duration),
        )
        stage("grid", t)
        return result
