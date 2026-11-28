"""Beat tracking: vendored Beat This! vs upstream goldens, and accuracy of the default pipeline.

Goldens: tests/golden/beats_*.npz, written by reference/beat_this_ref.py with upstream Beat This!
(torch 2.11 + torchaudio). Synthetic songs come from reference/test_songs.py.
"""

import json
import sys
from pathlib import Path

import numpy as np
import pytest
import torch

from music_helper_server.config import get_settings
from music_helper_server.pipeline.beats import BeatTracker, beats_per_bar, tempo
from music_helper_server.pipeline.chords import decode_audio
from music_helper_server.vendor.beat_this.inference import postprocess_minimal

REPO = Path(__file__).resolve().parents[2]
GOLDEN = Path(__file__).parent / "golden"
CKPT = get_settings().beat_this_checkpoint

sys.path.insert(0, str(REPO / "reference"))
from test_songs import SONGS, render  # noqa: E402

pytestmark = pytest.mark.skipif(not CKPT.exists(), reason="run scripts/fetch-models.ps1")


def f_measure(est: np.ndarray, ref: np.ndarray, tol: float = 0.07) -> tuple[float, float]:
    """MIREX-style F-measure with one-to-one matching; returns (F, median |error| in s)."""
    used = np.zeros(len(est), bool)
    errors = []
    for r in ref:
        d = np.abs(est - r)
        d[used] = np.inf
        j = int(np.argmin(d))
        if d[j] <= tol:
            used[j] = True
            errors.append(d[j])
    if not errors:
        return 0.0, float("nan")
    p, rc = len(errors) / len(est), len(errors) / len(ref)
    return 2 * p * rc / (p + rc), float(np.median(errors))


@pytest.fixture(scope="module")
def cpu() -> BeatTracker:
    return BeatTracker(CKPT, "cpu")


def _audio(meta: dict[str, object]) -> np.ndarray:
    if "file" in meta:
        path = REPO / "reference" / "audio" / str(meta["file"])
        if not path.exists():
            pytest.skip(f"{meta['file']} not present (audio is not in git)")
        return decode_audio(path)
    wav, _ = render(meta, repeats=int(str(meta["repeats"])), sr=int(str(meta["sr"])))
    return np.asarray(wav, dtype=np.float32)


@pytest.mark.parametrize("path", sorted(GOLDEN.glob("beats_*.npz")), ids=lambda p: p.stem)
def test_vendored_beat_this_matches_upstream(path: Path, cpu: BeatTracker) -> None:
    g = np.load(path)
    beat, down = cpu.tracker.frames(_audio(json.loads(str(g["meta"]))))
    assert np.abs(beat.numpy() - g["beat_logits"]).max() < 1e-3
    assert np.abs(down.numpy() - g["downbeat_logits"]).max() < 1e-3
    beats, downbeats = postprocess_minimal(beat, down)
    np.testing.assert_array_equal(beats, g["beats"])
    np.testing.assert_array_equal(downbeats, g["downbeats"])


@pytest.mark.parametrize("name", list(SONGS))
def test_synthetic_beats_bars_and_meter(name: str, cpu: BeatTracker) -> None:
    wav, truth = render(SONGS[name])
    r = cpu.track(wav)
    f, err = f_measure(r.beats, np.array(truth["beats"]))
    df, _ = f_measure(r.downbeats, np.array(truth["downbeats"]))
    assert f >= 0.94, f
    assert err < 0.02, err
    assert df >= 0.93, df
    assert r.beats_per_bar == truth["beats_per_bar"]
    assert r.bpm == pytest.approx(truth["bpm"], rel=0.01)


def test_real_song_pulse_is_steady(cpu: BeatTracker) -> None:
    path = REPO / "reference" / "audio" / "dQw4w9WgXcQ.m4a"
    if not path.exists():
        pytest.skip("real song not present (audio is not in git)")
    r = cpu.track(decode_audio(path))
    local = []
    for a in range(0, int(r.beats[-1]) - 30, 30):
        sel = r.beats[(r.beats >= a) & (r.beats < a + 30)]
        local.append(60 * (len(sel) - 1) / (sel[-1] - sel[0]))
    assert max(local) - min(local) < 2.0, local  # upstream "minimal" gives 113-154 BPM here
    assert r.beats_per_bar == 4
    assert r.bpm == pytest.approx(113.6, abs=0.5)


@pytest.mark.skipif(not torch.cuda.is_available(), reason="no CUDA device")
def test_gpu_agrees_with_cpu(cpu: BeatTracker) -> None:
    wav, _ = render(SONGS["pop7"])
    a, b = cpu.track(wav), BeatTracker(CKPT, "cuda").track(wav)
    assert f_measure(b.beats, a.beats)[0] >= 0.99
    assert a.beats_per_bar == b.beats_per_bar


def test_tempo_and_meter_helpers() -> None:
    beats = np.arange(0, 20, 0.53)
    assert tempo(beats) == pytest.approx(60 / 0.53)
    assert beats_per_bar(beats, beats[::3]) == 3
    assert beats_per_bar(beats, beats[:1]) == 4  # not enough bars: default
