"""BTC chord step vs the golden labels of BTC's published inference (reference/btc_ref.py).

Golden files: tests/golden/btc_*.json, written by reference/make_golden_btc.py.
Synthetic songs are re-rendered from their stored parameters (reference/synth.py) and must hash
to the same audio; real songs are skipped when their audio (not in git) is absent.
"""

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pytest
import torch

from music_helper_server.config import get_settings
from music_helper_server.pipeline.chords import ChordRecognizer, decode_audio
from music_helper_server.pipeline.vocab import (
    N_CLASS,
    NUM_CLASSES,
    X_CLASS,
    Chord,
    chord_from_class,
    class_from_chord,
)

REPO = Path(__file__).resolve().parents[2]
GOLDEN = Path(__file__).parent / "golden"
WEIGHTS = get_settings().btc_weights

sys.path.insert(0, str(REPO / "reference"))
import synth  # noqa: E402

needs_weights = pytest.mark.skipif(
    not WEIGHTS.exists(), reason="BTC weights missing: run scripts/fetch-models.ps1"
)


def _sha(wav: np.ndarray) -> str:
    return hashlib.sha256(np.ascontiguousarray(wav, dtype=np.float32).tobytes()).hexdigest()


def _goldens(kind: str) -> list[Path]:
    return sorted(GOLDEN.glob(f"btc_{kind}_*.json"))


@pytest.fixture(scope="module")
def cpu() -> ChordRecognizer:
    return ChordRecognizer(WEIGHTS, "cpu")


@needs_weights
@pytest.mark.parametrize("path", _goldens("synth"), ids=lambda p: p.stem)
def test_synthetic_songs_match_published_inference(path: Path, cpu: ChordRecognizer) -> None:
    doc = json.loads(path.read_text())
    p = doc["synth"]
    pcm, _ = synth.render(p["bpm"], p["progression"], repeats=p["repeats"],
                          beats_per_bar=p["beats_per_bar"], sr=p["sr"])  # fmt: skip
    wav = pcm.astype(np.float32) / 32768.0
    assert _sha(wav) == doc["audio_sha256"], "synthetic audio changed: regenerate the goldens"
    got = cpu.recognize(wav, normalize=False).classes
    np.testing.assert_array_equal(got, np.array(doc["labels"]))


@needs_weights
@pytest.mark.parametrize("path", _goldens("file"), ids=lambda p: p.stem)
def test_real_songs_match_published_inference(path: Path, cpu: ChordRecognizer) -> None:
    doc = json.loads(path.read_text())
    audio = REPO / "reference" / "audio" / doc["file"]
    if not audio.exists():
        pytest.skip(f"{doc['file']} not present (audio is not in git)")
    wav = decode_audio(audio)
    if _sha(wav) != doc["audio_sha256"]:
        pytest.skip("audio decodes differently here (other ffmpeg build or file)")
    np.testing.assert_array_equal(
        cpu.recognize(wav, normalize=False).classes, np.array(doc["labels"])
    )


@needs_weights
@pytest.mark.skipif(not torch.cuda.is_available(), reason="no CUDA device")
def test_gpu_agrees_with_cpu(cpu: ChordRecognizer) -> None:
    doc = json.loads(_goldens("synth")[0].read_text())
    p = doc["synth"]
    pcm, _ = synth.render(p["bpm"], p["progression"], repeats=p["repeats"],
                          beats_per_bar=p["beats_per_bar"], sr=p["sr"])  # fmt: skip
    wav = pcm.astype(np.float32) / 32768.0
    gpu = ChordRecognizer(WEIGHTS, "cuda")
    np.testing.assert_array_equal(gpu.recognize(wav).classes, cpu.recognize(wav).classes)


@needs_weights
def test_checkpoint_loads_weights_only(cpu: ChordRecognizer) -> None:
    assert cpu.model.cfg.num_chords == NUM_CLASSES
    assert cpu.mean == pytest.approx(-2.2279878897355596)
    assert cpu.std == pytest.approx(1.7191329394436938)


def test_vocabulary_round_trip_and_labels() -> None:
    for cid in range(NUM_CLASSES):
        assert class_from_chord(chord_from_class(cid)) == cid
    assert chord_from_class(0).label == "C:min"
    assert chord_from_class(1).label == "C"
    assert chord_from_class(7 * 14 + 9).label == "G:7"
    assert chord_from_class(N_CLASS).label == "N"
    assert chord_from_class(X_CLASS).label == "X"
    assert Chord(11, "dim7").pitch_classes == (11, 2, 5, 8)
    assert Chord(9, "min7").simplified() == Chord(9, "min")
    assert Chord(2, "sus4").simplified() == Chord(2, "maj")


# ---------------------------------------------------- normalization (story B7)


def _synth_wav(name: str = "pop7") -> np.ndarray:
    from test_songs import SONGS, render

    wav, _ = render(SONGS[name])
    return np.asarray(wav, dtype=np.float32)


def test_loudness_normalization_hits_target_and_leaves_silence() -> None:
    import pyloudnorm

    from music_helper_server.pipeline.chords import SAMPLE_RATE, TARGET_LUFS, normalize_loudness

    wav = _synth_wav()
    out = normalize_loudness(wav * np.float32(0.1))
    loud = pyloudnorm.Meter(SAMPLE_RATE).integrated_loudness(out.astype(np.float64))
    assert loud == pytest.approx(TARGET_LUFS, abs=0.05)
    silence = np.zeros(SAMPLE_RATE * 2, dtype=np.float32)
    assert np.array_equal(normalize_loudness(silence), silence)


def test_tuning_estimate_of_a440_song_is_near_zero() -> None:
    from music_helper_server.pipeline.chords import estimate_tuning

    assert abs(estimate_tuning(_synth_wav())) < 0.1  # in 1/24-octave bins (< 5 cents)


@needs_weights
def test_normalized_recognition_does_not_depend_on_volume(cpu: ChordRecognizer) -> None:
    wav = _synth_wav("jazz")
    loud = cpu.recognize(wav).classes
    quiet = cpu.recognize(wav * np.float32(10 ** (-12 / 20))).classes
    assert (loud == quiet).mean() >= 0.99
