"""Beat grid, key, Simplify and the Analysis document (story B5)."""

import sys
from pathlib import Path

import numpy as np
import pytest

from music_helper_server.config import get_settings
from music_helper_server.pipeline.analysis import Analysis, Analyzer
from music_helper_server.pipeline.chords import decode_audio, frame_times
from music_helper_server.pipeline.grid import beat_chords, estimate_key
from music_helper_server.pipeline.vocab import (
    N_CLASS,
    QUALITIES,
    X_CLASS,
    Chord,
    chord_from_class,
    class_from_chord,
)

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "reference"))
from test_songs import SONGS, render  # noqa: E402

S = get_settings()
needs_models = pytest.mark.skipif(
    not (S.btc_weights.exists() and S.beat_this_checkpoint.exists()),
    reason="run scripts/fetch-models.ps1",
)


def cls(label: str) -> int:
    root, _, q = label.partition(":")
    from music_helper_server.pipeline.vocab import ROOTS

    return class_from_chord(Chord(ROOTS.index(root), q or "maj"))


# ------------------------------------------------------------------ grid rules


def test_majority_vote_per_beat_interval() -> None:
    times = np.arange(0, 4, 0.1)  # frames every 100 ms
    classes = np.array([cls("C")] * 10 + [cls("G:7")] * 10 + [cls("A:min")] * 20)
    beats = np.array([0.0, 1.0, 2.0, 3.0])
    got = beat_chords(beats, times, classes)
    assert [chord_from_class(int(c)).label for c in got] == ["C", "G:7", "A:min", "A:min"]


def test_last_beat_lasts_one_interval_and_ties_use_confidence() -> None:
    times = np.arange(0, 10, 0.1)
    classes = np.array([cls("C")] * 20 + [cls("F")] * 5 + [cls("G")] * 5 + [N_CLASS] * 70)
    conf = np.ones(len(classes))
    conf[25:30] = 2.0  # G more confident than F in beat 2
    beats = np.array([0.0, 1.0, 2.0])
    got = beat_chords(beats, times, classes, conf)
    # beat 2 covers [2.0, 3.0): F x5, G x5 -> tie -> G (more confident); the silent tail after
    # 3.0 s is not counted (last beat = one median interval)
    assert [chord_from_class(int(c)).label for c in got] == ["C", "C", "G"]


def test_empty_interval_takes_nearest_frame() -> None:
    times = np.array([0.0, 1.0])
    classes = np.array([cls("D"), cls("E:min")])
    got = beat_chords(np.array([0.95, 0.96]), times, classes)
    assert [chord_from_class(int(c)).label for c in got] == ["E:min", "E:min"]


def test_exact_btc_frame_times() -> None:
    t = frame_times(220)
    assert t[0] == 0.0
    assert t[107] == pytest.approx(107 * 2048 / 22050)  # 9.94 s, not 107 * 10/108 = 9.91 s
    assert t[108] == 10.0  # each 10 s chunk restarts the frames


def test_key_estimation() -> None:
    c_major = np.array([cls(x) for x in ["C", "G", "A:min", "F"] * 4])
    k = estimate_key(c_major)
    assert k is not None and (k.name, k.prefers_flats) == ("C major", False)
    a_minor = np.array([cls(x) for x in ["A:min", "D:min", "E:7", "A:min"] * 4])
    k = estimate_key(a_minor)
    assert k is not None and k.name == "A minor"
    ab_major = np.array([cls(x) for x in ["G#", "C#", "D#", "F:min"] * 4])
    k = estimate_key(ab_major)
    assert k is not None and (k.name, k.prefers_flats) == ("Ab major", True)
    assert estimate_key(np.array([N_CLASS, X_CLASS])) is None


def test_simplify_reduces_every_quality_to_maj_or_min() -> None:
    for cid in range(X_CLASS):
        s = chord_from_class(cid).simplified()
        assert s.quality in ("maj", "min"), (QUALITIES[cid % 14], s)
        assert s.root == cid // 14
    assert chord_from_class(N_CLASS).simplified().label == "N"


# ------------------------------------------------------------------ end to end


@pytest.fixture(scope="module")
def analyzer() -> Analyzer:
    return Analyzer(device="cpu")


def _truth_at(truth: dict[str, list[list[object]]], t: float) -> Chord | None:
    from music_helper_server.pipeline.vocab import ROOTS

    for a, b, lab in truth["btc_chords"]:
        if float(str(a)) <= t < float(str(b)):
            root, _, q = str(lab).partition(":")
            return Chord(ROOTS.index(root), q or "maj")
    return None


def _right(label: str, simple: str, want: Chord) -> bool:
    """Simplified chord right, or same notes (BTC names symmetric chords like Bdim7 on another
    root: Ddim7 has the same 4 notes; see docs/results-b2-btc.md)."""
    if simple == want.simplified().label:
        return True
    root, _, q = label.partition(":")
    from music_helper_server.pipeline.vocab import ROOTS

    if root in ("N", "X"):
        return False
    got = Chord(ROOTS.index(root), q or "maj")
    return set(got.pitch_classes) == set(want.pitch_classes)


# keys only where the written chords and BTC's output agree; the waltz (F Dm Gsus4 C7) is heard
# as F Dm G C7 by BTC (sus4 -> maj, docs/results-b2-btc.md), which honestly points to C major
EXPECTED_KEYS = {"pop7": "C major", "v01_96": "C major", "v01_128": "F major"}


@needs_models
@pytest.mark.parametrize("name", list(SONGS))
def test_synthetic_song_analysis(name: str, analyzer: Analyzer) -> None:
    wav, truth = render(SONGS[name])
    a = analyzer.analyze(wav)
    assert a.beats_per_bar == truth["beats_per_bar"]
    # simplified chord per beat vs the truth at the middle of the beat (beats inside the music)
    checked = right = 0
    for i, beat in enumerate(a.beats):
        nxt = a.beats[i + 1] if i + 1 < len(a.beats) else beat + 0.5
        want = _truth_at(truth, (beat + nxt) / 2)
        if want is None:
            continue
        checked += 1
        right += _right(a.chords[i], a.chords_simple[i], want)
    print(f"{name}: {right}/{checked} beats right")
    assert checked > 20
    assert right / checked >= 0.95, f"{right}/{checked}"
    # bar lines on the true downbeats
    bar_times = np.array([a.beats[i] for i in a.downbeats])
    true_db = np.array(truth["downbeats"])
    hits = sum(np.min(np.abs(bar_times - t)) < 0.07 for t in true_db)
    assert hits / len(true_db) >= 0.9
    if name in EXPECTED_KEYS:
        assert a.key is not None and a.key.name == EXPECTED_KEYS[name]


@needs_models
def test_real_song_analysis(analyzer: Analyzer) -> None:
    path = REPO / "reference" / "audio" / "dQw4w9WgXcQ.m4a"
    if not path.exists():
        pytest.skip("real song not present (audio is not in git)")
    timings: dict[str, float] = {}
    a = analyzer.analyze(decode_audio(path), timings)
    assert a.key is not None and a.key.name == "Ab major" and a.key.spelling == "flat"
    assert a.beats_per_bar == 4
    assert a.tempo_bpm == pytest.approx(113.6, abs=0.5)
    assert len(a.chords) == len(a.beats) == len(a.chords_simple)
    assert a.segments[0].start == 0 and a.segments[-1].end == pytest.approx(a.duration)
    assert set(timings) == {"chords", "beats", "grid"}


def test_analysis_json_round_trip() -> None:
    a = Analysis(
        duration=10.0, tempo_bpm=120.0, beats_per_bar=4, key=None, beats=[0.5, 1.0],
        downbeats=[0], chords=["G:7", "C"], chords_simple=["G", "C"], segments=[],
    )  # fmt: skip
    doc = a.model_dump_json()
    assert '"schema_version":1' in doc
    assert Analysis.model_validate_json(doc) == a
