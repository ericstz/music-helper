"""Chord recognition with BTC (large vocabulary).

Features follow BTC's published `audio_file_to_features`: constant-Q transform on 22.05 kHz mono
audio, 144 bins (24 per octave from C1), hop 2048, computed in 10 s chunks (108 frames each) and
concatenated, then log(|CQT| + 1e-6) and global mean/std normalization from the checkpoint.

`mode="published"` reproduces BTC's test.py windowing exactly (non-overlapping 108-frame windows,
zero padding after the last frame) and is the mode checked against the golden files.
All windows are run as one batch, on the GPU when available.

librosa note: BTC was trained with librosa 0.6.3; we run librosa 1.x with BTC's exact `cqt`
arguments. Two defaults changed since (pad_mode, the resampler inside the multi-rate CQT);
setting them back to the 0.6.3 behaviour changed no label on our test songs (story B2,
docs/results-b2-btc.md), so the published call is kept.

Loudness: BTC has no level normalization; -6 dB changes ~16% of the labels of a real song.
Not corrected yet (see docs/results-b2-btc.md).
"""

import subprocess
from dataclasses import dataclass
from pathlib import Path

import librosa
import numpy as np
import numpy.typing as npt
import torch

from music_helper_server.vendor.btc import BTCModel, load_btc

SAMPLE_RATE = 22050
HOP = 2048
N_BINS = 144
BINS_PER_OCTAVE = 24
CHUNK_SECONDS = 10.0
TIMESTEP = 108
FRAME_SECONDS = CHUNK_SECONDS / TIMESTEP  # BTC's time unit: 10 s / 108 frames

FloatArray = npt.NDArray[np.float32]
IntArray = npt.NDArray[np.int64]


def decode_audio(path: Path) -> FloatArray:
    """Any audio/video file -> mono float32 at 22.05 kHz, via ffmpeg."""
    proc = subprocess.run(
        ["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-ac", "1",
         "-ar", str(SAMPLE_RATE), "-f", "f32le", "-"],
        capture_output=True,
        check=False,
    )  # fmt: skip
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed on {path.name}: {proc.stderr.decode(errors='replace')}")
    return np.frombuffer(proc.stdout, dtype=np.float32).copy()


def _cqt(y: FloatArray) -> npt.NDArray[np.complex64]:
    cqt: npt.NDArray[np.complex64] = librosa.cqt(
        y, sr=SAMPLE_RATE, hop_length=HOP, n_bins=N_BINS, bins_per_octave=BINS_PER_OCTAVE
    )
    return cqt


def log_cqt(wav: FloatArray) -> FloatArray:
    """[n_frames, 144] log-magnitude CQT, computed per 10 s chunk like BTC."""
    chunk = int(SAMPLE_RATE * CHUNK_SECONDS)
    parts = []
    start = 0
    while len(wav) > start + chunk:
        parts.append(_cqt(wav[start : start + chunk]))
        start += chunk
    parts.append(_cqt(wav[start:]))
    feature = np.concatenate(parts, axis=1)
    return np.log(np.abs(feature) + 1e-6).T.astype(np.float32)


def frame_times(n: int) -> npt.NDArray[np.float64]:
    """Centre time (s) of each BTC frame.

    Features come from 10 s chunks of 108 frames with a 2048-sample hop (92.9 ms), so frame j of
    chunk c is at c * 10 + j * 2048 / 22050. BTC's own time unit (10 s / 108 = 92.6 ms) drifts up
    to 31 ms per chunk; the grid uses these exact times.
    """
    idx = np.arange(n)
    return (idx // TIMESTEP) * CHUNK_SECONDS + (idx % TIMESTEP) * (HOP / SAMPLE_RATE)


@dataclass(frozen=True)
class FrameChords:
    """Chord class per BTC frame (times: frame_times) and the winning probability."""

    classes: IntArray
    confidence: FloatArray
    frame_seconds: float = FRAME_SECONDS

    @property
    def times(self) -> npt.NDArray[np.float64]:
        return frame_times(len(self.classes))


class ChordRecognizer:
    def __init__(self, weights: Path, device: str | None = None) -> None:
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        model, mean, std = load_btc(weights, self.device)
        self.model: BTCModel = model
        self.mean = mean
        self.std = std

    @torch.inference_mode()
    def predict(self, features: FloatArray) -> FrameChords:
        n = len(features)
        x = (features.astype(np.float64) - self.mean) / self.std
        # published windowing: pad to the next multiple of 108 (a whole extra window when n is
        # already a multiple, as test.py does; harmless, the padding is cut off below)
        num_pad = TIMESTEP - (n % TIMESTEP)
        x = np.pad(x, ((0, num_pad), (0, 0)), mode="constant", constant_values=0)
        windows = torch.tensor(x, dtype=torch.float32, device=self.device).view(
            -1, TIMESTEP, N_BINS
        )
        probs = torch.softmax(self.model(windows), dim=-1).reshape(-1, self.model.cfg.num_chords)
        conf, cls = probs.max(dim=-1)
        return FrameChords(
            classes=cls[:n].cpu().numpy().astype(np.int64),
            confidence=conf[:n].cpu().numpy().astype(np.float32),
        )

    def recognize(self, wav: FloatArray) -> FrameChords:
        return self.predict(log_cqt(wav))
