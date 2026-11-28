"""Reference chord recognizer: a plain-numpy port of madmom's CNN+CRF chord model.

Reimplements madmom.features.chords.CNNChordFeatureProcessor and
CRFChordRecognitionProcessor (Korzeniowski & Widmer, MLSP 2016) without running
any madmom code. Weights come from madmom's model files, loaded with
`safe_pickle`. The Kotlin engine is tested against this file.

Usage:  python -I reference/chords_ref.py path/to/audio.wav
"""
import sys
from math import ceil
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import safe_pickle  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
MODEL_DIR = ROOT / "third_party" / "madmom-main" / "madmom" / "models" / "chords" / "2016"

SAMPLE_RATE = 44100
FRAME_SIZE = 8192
FPS = 10
HOP = SAMPLE_RATE / FPS  # 4410.0
NUM_FFT_BINS = FRAME_SIZE // 2
PITCH_NAMES = ["A", "A#", "B", "C", "C#", "D", "D#", "E", "F", "F#", "G", "G#"]


# ----------------------------------------------------------------- front-end
def to_mono_int16(samples):
    """madmom keeps the int16 dtype: mean over channels, truncated back to int."""
    samples = np.asarray(samples)
    if samples.ndim == 2:
        samples = np.mean(samples, axis=-1).astype(np.int16)
    return samples.astype(np.int16)


def frames(signal):
    """Centered frames: frame i covers [int(i*hop) - 4096, +8192), zero-padded."""
    n = int(ceil(len(signal) / HOP))
    out = np.zeros((n, FRAME_SIZE), dtype=signal.dtype)
    for i in range(n):
        start = int(i * HOP) - FRAME_SIZE // 2
        stop = start + FRAME_SIZE
        s0, s1 = max(start, 0), min(stop, len(signal))
        if s1 > s0:
            out[i, s0 - start:s1 - start] = signal[s0:s1]
    return out


def log_frequencies(bands_per_octave, fmin, fmax, fref=440.0):
    left = np.floor(np.log2(float(fmin) / fref) * bands_per_octave)
    right = np.ceil(np.log2(float(fmax) / fref) * bands_per_octave)
    f = fref * 2.0 ** (np.arange(left, right) / float(bands_per_octave))
    f = f[np.searchsorted(f, fmin):]
    return f[:np.searchsorted(f, fmax, "right")]


def frequencies2bins(freqs, bin_freqs):
    idx = bin_freqs.searchsorted(freqs)
    idx = np.clip(idx, 1, len(bin_freqs) - 1)
    left, right = bin_freqs[idx - 1], bin_freqs[idx]
    idx -= freqs - left < right - freqs
    return np.unique(idx)


def triangular_filter(start, center, stop):
    center, stop = center - start, stop - start
    data = np.zeros(stop)
    data[:center] = np.linspace(0, 1, center, endpoint=False)
    data[center:] = np.linspace(1, 0, stop - center, endpoint=False)
    data = data.astype(np.float32)
    data /= np.sum(data)  # norm_filters=True
    return data


def log_filterbank(num_bands=24, fmin=60.0, fmax=2600.0):
    """(4096, num_filters) matrix, identical to madmom.LogarithmicFilterbank."""
    bin_freqs = np.fft.fftfreq(NUM_FFT_BINS * 2, 1.0 / SAMPLE_RATE)[:NUM_FFT_BINS]
    bins = frequencies2bins(log_frequencies(num_bands, fmin, fmax), bin_freqs)
    filters = []
    for i in range(len(bins) - 2):
        start, center, stop = (int(b) for b in bins[i:i + 3])
        if stop - start < 2:
            center, stop = start, start + 1
        filters.append((start, triangular_filter(start, center, stop)))
    fb = np.zeros((NUM_FFT_BINS, len(filters)))
    for band, (start, filt) in enumerate(filters):
        stop = min(start + len(filt), NUM_FFT_BINS)
        fb[start:stop, band] = np.maximum(fb[start:stop, band], filt[:stop - start])
    return fb.astype(np.float32)


def log_filtered_spectrogram(signal_int16):
    fr = frames(signal_int16)
    window = np.hanning(FRAME_SIZE) / float(np.iinfo(np.int16).max)
    stft = np.fft.fft(fr * window, axis=1)[:, :NUM_FFT_BINS].astype(np.complex64)
    spec = np.abs(stft)
    filt = np.dot(spec, log_filterbank())
    return np.log10(filt + 1.0).astype(np.float32)


# --------------------------------------------------------------------- CNN
def conv2d_valid(x, w):
    """madmom ConvolutionalLayer (pad='valid'): a true convolution (kernel flipped).

    x: (T, F, Cin)   w: (Cin, Cout, kh, kw)   ->   (T-kh+1, F-kw+1, Cout)
    """
    cin, cout, kh, kw = w.shape
    wf = w[:, :, ::-1, ::-1]
    t_out = x.shape[0] - kh + 1
    out = np.empty((t_out, x.shape[1] - kw + 1, cout), dtype=np.float32)
    win = np.lib.stride_tricks.sliding_window_view(x, (kh, kw), axis=(0, 1))  # T',F',C,kh,kw
    for t0 in range(0, t_out, 256):  # chunk over time to bound memory
        out[t0:t0 + 256] = np.einsum("tfcab,coab->tfo", win[t0:t0 + 256], wf, optimize=True)
    return out


def maxpool_freq2(x):
    n = x.shape[1] // 2
    return np.maximum(x[:, 0:2 * n:2], x[:, 1:2 * n:2])


def run_cnn(layers, x):
    x = x[:, :, None]
    for layer in layers:
        kind = layer._cls.rsplit(".", 1)[-1]
        if kind == "ConvolutionalLayer":
            x = conv2d_valid(x, layer.weights.astype(np.float32)) + float(layer.bias[0])
        elif kind == "BatchNormLayer":
            x = (x - layer.mean) * (layer.gamma * layer.inv_std) + layer.beta
            x = np.maximum(x, 0)  # relu (all BN layers in this model)
        elif kind == "MaxPoolLayer":
            assert tuple(layer.size) == (1, 2) and tuple(layer.stride) == (1, 2)
            x = maxpool_freq2(x)
        else:
            raise ValueError(kind)
    return x


def chord_features(spec, nn):
    pad = np.zeros((11, spec.shape[1]), dtype=np.float32)
    x = np.vstack([pad, spec, pad])
    y = run_cnn(nn.layers, x)  # (N+2, 13, 128)
    win = np.lib.stride_tricks.sliding_window_view(y, 3, axis=0)  # (N, 13, 128, 3)
    return win.mean(axis=(1, 3)).astype(np.float32)  # (N, 128)


# --------------------------------------------------------------------- CRF
def crf_viterbi(crf, obs):
    bt = np.empty((len(obs), len(crf.pi)), dtype=np.int64)
    v = crf.pi.copy()
    for i in range(len(obs)):
        all_trans = crf.A + v[:, None]
        bt[i] = np.argmax(all_trans, axis=0)
        v = crf.c + obs[i] @ crf.W + np.max(all_trans, axis=0)
    v = v + crf.tau
    path = np.empty(len(obs), dtype=np.int64)
    path[-1] = np.argmax(v)
    for i in range(len(obs) - 2, -1, -1):
        path[i] = bt[i + 1, path[i + 1]]
    return path


def class_label(c):
    if c == 24:
        return "N"
    return f"{PITCH_NAMES[c % 12]}:{'maj' if c < 12 else 'min'}"


def segments(path, fps=FPS):
    out, start = [], 0
    for i in range(1, len(path) + 1):
        if i == len(path) or path[i] != path[start]:
            out.append((start / fps, i / fps, class_label(int(path[start]))))
            start = i
    return out


def load_models():
    return (safe_pickle.load(MODEL_DIR / "chords_cnnfeat.pkl"),
            safe_pickle.load(MODEL_DIR / "chords_cnncrf.pkl"))


def recognize(signal_int16, models=None):
    nn, crf = models or load_models()
    spec = log_filtered_spectrogram(signal_int16)
    feats = chord_features(spec, nn)
    return feats, crf_viterbi(crf, feats)


def load_audio_44k_int16(path):
    import soundfile as sf
    data, sr = sf.read(path, dtype="int16")
    if sr != SAMPLE_RATE:
        raise SystemExit(f"{path}: expected 44100 Hz, got {sr} (resample first)")
    return to_mono_int16(data)


if __name__ == "__main__":
    sig = load_audio_44k_int16(sys.argv[1])
    feats, path = recognize(sig)
    print("features", feats.shape)
    for s, e, lab in segments(path):
        print(f"{s:7.2f} {e:7.2f}  {lab}")
