# MIT License, Copyright (c) 2024 Institute of Computational Perception, JKU Linz.
# See LICENSE in this folder.
#
# Port of beat_this/preprocessing.py (LogMelSpect), beat_this/inference.py (split / predict /
# aggregate, checkpoint loading) and the "minimal" postprocessor of
# beat_this/model/postprocessor.py, from https://github.com/CPJKU/beat_this @ b95c8ab.
#
# Changed:
#   - torchaudio.transforms.MelSpectrogram is reimplemented with torch.stft and the same
#     filterbank formulas (torchaudio 2.x functional.spectrogram / melscale_fbanks, slaney scale,
#     no filter normalization, "frame_length" normalization, power 1), because torchaudio has no
#     build for the server's torch. Checked against upstream in tests/test_beats.py.
#   - all chunks of a piece are predicted as one batch (upstream: one call per chunk).
#   - the madmom DBN postprocessor is not ported (madmom is not installable here).
#   - checkpoints load with torch.load(weights_only=True) from a local path only.

import math
from pathlib import Path

import numpy as np
import numpy.typing as npt
import torch
import torch.nn.functional as F  # noqa: N812
from torch import Tensor, nn

from music_helper_server.vendor.beat_this.model import BeatThis

SAMPLE_RATE = 22050
FPS = 50  # hop 441 at 22.05 kHz


def _hz_to_mel_slaney(freq: float) -> float:
    f_sp = 200.0 / 3
    mels = freq / f_sp
    min_log_hz = 1000.0
    min_log_mel = min_log_hz / f_sp
    logstep = math.log(6.4) / 27.0
    if freq >= min_log_hz:
        mels = min_log_mel + math.log(freq / min_log_hz) / logstep
    return mels


def _mel_to_hz_slaney(mels: Tensor) -> Tensor:
    f_sp = 200.0 / 3
    freqs = f_sp * mels
    min_log_hz = 1000.0
    min_log_mel = min_log_hz / f_sp
    logstep = math.log(6.4) / 27.0
    log_t = mels >= min_log_mel
    freqs[log_t] = min_log_hz * torch.exp(logstep * (mels[log_t] - min_log_mel))
    return freqs


def melscale_fbanks(
    n_freqs: int, f_min: float, f_max: float, n_mels: int, sample_rate: int
) -> Tensor:
    """torchaudio.functional.melscale_fbanks(norm=None, mel_scale="slaney"): (n_freqs, n_mels)."""
    all_freqs = torch.linspace(0, sample_rate // 2, n_freqs)
    m_min = _hz_to_mel_slaney(f_min)
    m_max = _hz_to_mel_slaney(f_max)
    m_pts = torch.linspace(m_min, m_max, n_mels + 2)
    f_pts = _mel_to_hz_slaney(m_pts)
    f_diff = f_pts[1:] - f_pts[:-1]
    slopes = f_pts.unsqueeze(0) - all_freqs.unsqueeze(1)
    zero = torch.zeros(1)
    down_slopes = (-1.0 * slopes[:, :-2]) / f_diff[:-1]
    up_slopes = slopes[:, 2:] / f_diff[1:]
    return torch.max(zero, torch.min(down_slopes, up_slopes))


class LogMelSpect(nn.Module):
    """log1p(1000 * |STFT| mel), 128 bands 30 Hz-11 kHz, n_fft 1024, hop 441: (T,) -> (frames, 128)."""

    window: Tensor
    fb: Tensor

    def __init__(
        self,
        sample_rate: int = SAMPLE_RATE,
        n_fft: int = 1024,
        hop_length: int = 441,
        f_min: float = 30,
        f_max: float = 11000,
        n_mels: int = 128,
        log_multiplier: float = 1000,
    ) -> None:
        super().__init__()
        self.n_fft = n_fft
        self.hop_length = hop_length
        self.log_multiplier = log_multiplier
        self.register_buffer("window", torch.hann_window(n_fft), persistent=False)
        self.register_buffer(
            "fb",
            melscale_fbanks(n_fft // 2 + 1, f_min, f_max, n_mels, sample_rate),
            persistent=False,
        )

    def forward(self, x: Tensor) -> Tensor:
        spec = torch.stft(
            x, self.n_fft, self.hop_length, self.n_fft, self.window,
            center=True, pad_mode="reflect", normalized=True, onesided=True, return_complex=True,
        ).abs()  # fmt: skip  # normalized=True == torchaudio's normalized="frame_length"
        mel = torch.matmul(spec.transpose(-1, -2), self.fb)  # (frames, n_mels)
        return torch.log1p(self.log_multiplier * mel)


def _split_piece(
    spect: Tensor, chunk_size: int, border_size: int
) -> tuple[list[Tensor], list[int]]:
    """Upstream split_piece(avoid_short_end=True): chunks overlapping by border_size."""
    starts = np.arange(-border_size, len(spect) - border_size, chunk_size - 2 * border_size)
    if len(spect) > chunk_size - 2 * border_size:
        starts[-1] = len(spect) - (chunk_size - border_size)
    chunks = []
    for start in (int(s) for s in starts):
        piece = spect[max(start, 0) : min(start + chunk_size, len(spect))]
        left = max(0, -start)
        right = max(0, min(border_size, start + chunk_size - len(spect)))
        chunks.append(F.pad(piece, (0, 0, left, right), "constant", 0) if left or right else piece)
    return chunks, [int(s) for s in starts]


def _aggregate(
    preds: list[dict[str, Tensor]], starts: list[int], full_size: int, chunk_size: int, border: int
) -> tuple[Tensor, Tensor]:
    """Upstream aggregate_prediction(overlap_mode="keep_first")."""
    device = preds[0]["beat"].device
    beat = torch.full((full_size,), -1000.0, device=device)
    downbeat = torch.full((full_size,), -1000.0, device=device)
    for start, p in reversed(list(zip(starts, preds, strict=True))):
        beat[start + border : start + chunk_size - border] = p["beat"][border:-border]
        downbeat[start + border : start + chunk_size - border] = p["downbeat"][border:-border]
    return beat, downbeat


def _deduplicate_peaks(peaks: npt.NDArray[np.int64], width: int = 1) -> npt.NDArray[np.float64]:
    """Groups of adjacent peak frames (<= width apart) -> their mean frame."""
    result: list[float] = []
    it = iter(int(p) for p in peaks)
    try:
        p: float = next(it)
    except StopIteration:
        return np.array(result)
    c = 1
    for p2 in it:
        if p2 - p <= width:
            c += 1
            p += (p2 - p) / c
        else:
            result.append(p)
            p = p2
            c = 1
    result.append(p)
    return np.array(result)


def postprocess_minimal(
    beat_logits: Tensor, downbeat_logits: Tensor, fps: int = FPS
) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.float64]]:
    """Peaks over +/-70 ms with probability > 0.5; downbeats snapped to the nearest beat."""
    logits = torch.stack([beat_logits, downbeat_logits])  # (2, T)
    peaks = logits.masked_fill(logits != F.max_pool1d(logits, 7, 1, 3), -1000) > 0
    beat_frame = _deduplicate_peaks(torch.nonzero(peaks[0]).cpu().numpy()[:, 0])
    downbeat_frame = _deduplicate_peaks(torch.nonzero(peaks[1]).cpu().numpy()[:, 0])
    beat_time = beat_frame / fps
    downbeat_time = downbeat_frame / fps
    if len(beat_time) > 0:
        for i, d_time in enumerate(downbeat_time):
            downbeat_time[i] = beat_time[np.argmin(np.abs(beat_time - d_time))]
    return beat_time, np.unique(downbeat_time)


class BeatThisTracker:
    """Audio (22.05 kHz mono) -> frame logits -> beat and downbeat times."""

    def __init__(self, checkpoint: Path, device: str = "cpu") -> None:
        ckpt = torch.load(checkpoint, weights_only=True, map_location="cpu")
        hp = ckpt["hyper_parameters"]
        keep = ("spect_dim", "transformer_dim", "ff_mult", "n_layers", "head_dim", "stem_dim")
        self.model = BeatThis(**{k: hp[k] for k in keep if k in hp})
        state = {k.removeprefix("model."): v for k, v in ckpt["state_dict"].items()}
        self.model.load_state_dict(state, strict=True)
        self.device = device
        self.model.eval().to(device)
        self.spect = LogMelSpect().to(device)

    @torch.inference_mode()
    def frames(
        self, wav: npt.NDArray[np.floating], chunk_size: int = 1500, border: int = 6
    ) -> tuple[Tensor, Tensor]:
        """Frame-wise beat and downbeat logits at 50 fps (upstream Audio2Frames)."""
        x = torch.tensor(wav, dtype=torch.float32, device=self.device)
        spect = self.spect(x)
        chunks, starts = _split_piece(spect, chunk_size, border)
        if len({len(c) for c in chunks}) == 1:
            out = self.model(torch.stack(chunks))
            preds = [
                {"beat": out["beat"][i], "downbeat": out["downbeat"][i]} for i in range(len(chunks))
            ]
        else:  # piece shorter than one chunk, or uneven chunk lengths
            preds = []
            for c in chunks:
                o = self.model(c.unsqueeze(0))
                preds.append({"beat": o["beat"][0], "downbeat": o["downbeat"][0]})
        beat, downbeat = _aggregate(preds, starts, len(spect), chunk_size, border)
        return beat.float(), downbeat.float()

    def track(
        self, wav: npt.NDArray[np.floating]
    ) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.float64]]:
        return postprocess_minimal(*self.frames(wav))
