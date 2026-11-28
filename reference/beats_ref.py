"""Reference beat tracker + beat-synchronous chord grid (numpy).

Onset strength: log-filtered spectral flux at 100 fps.
Tempo: autocorrelation of the onset envelope with a log-normal prior at 120 BPM.
Beats: Ellis (2007) dynamic programming, as in librosa.beat.beat_track.
Downbeats: 4/4 phase where most chord changes land on bar starts.

The Kotlin engine (BeatTracker.kt / ChordGrid.kt) mirrors this file.
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import chords_ref as cr  # noqa: E402

FPS = 100
FRAME = 2048
HOP = 441  # 44100 / 100


def onset_envelope(signal_int16):
    sig = signal_int16.astype(np.float64) / 32767.0
    n = int(np.ceil(len(sig) / HOP))
    padded = np.concatenate([np.zeros(FRAME // 2), sig, np.zeros(FRAME)])
    idx = np.arange(n)[:, None] * HOP + np.arange(FRAME)[None, :]
    win = np.hanning(FRAME)
    spec = np.abs(np.fft.rfft(padded[idx] * win, axis=1))[:, :FRAME // 2]
    fb = onset_filterbank()
    logspec = np.log10(1.0 + 100.0 * spec @ fb)
    flux = np.maximum(0.0, np.diff(logspec, axis=0, prepend=logspec[:1])).sum(axis=1)
    # remove slow trend (local mean over ~1 s; odd length so it is centered)
    k = np.ones(FPS + 1) / (FPS + 1)
    flux = np.maximum(0.0, flux - np.convolve(flux, k, mode="same"))
    return flux / (flux.std() + 1e-9)


def onset_filterbank(bands_per_octave=12, fmin=30.0, fmax=16000.0):
    bin_freqs = np.arange(FRAME // 2) * 44100.0 / FRAME
    bins = cr.frequencies2bins(cr.log_frequencies(bands_per_octave, fmin, fmax), bin_freqs)
    fb = np.zeros((FRAME // 2, len(bins) - 2))
    for i in range(len(bins) - 2):
        start, center, stop = (int(b) for b in bins[i:i + 3])
        if stop - start < 2:
            center, stop = start, start + 1
        filt = cr.triangular_filter(start, center, stop)
        fb[start:start + len(filt), i] = np.maximum(fb[start:start + len(filt), i], filt)
    return fb


def estimate_tempo(onset, min_bpm=50.0, max_bpm=220.0, prior_bpm=120.0):
    x = onset - onset.mean()
    n = len(x)
    size = 1 << int(np.ceil(np.log2(2 * n)))
    f = np.fft.rfft(x, size)
    ac = np.fft.irfft(f * np.conj(f))[:n]
    lags = np.arange(int(60 * FPS / max_bpm), int(60 * FPS / min_bpm) + 1)
    bpms = 60.0 * FPS / lags
    prior = np.exp(-0.5 * ((np.log2(bpms) - np.log2(prior_bpm)) / 1.0) ** 2)
    score = ac[lags] / ac[0] * prior
    best = int(np.argmax(score))
    # parabolic refinement of the lag
    lag = float(lags[best])
    if 0 < best < len(score) - 1:
        a, b, c = score[best - 1], score[best], score[best + 1]
        denom = a - 2 * b + c
        if denom != 0:
            lag += 0.5 * (a - c) / denom
    return 60.0 * FPS / lag


def track_beats(onset, bpm, tightness=100.0):
    period = 60.0 * FPS / bpm
    w = np.arange(-int(period), int(period) + 1)
    gauss = np.exp(-0.5 * (w * 32.0 / period) ** 2)
    local = np.convolve(onset, gauss, mode="same")
    n = len(local)
    window = np.arange(-int(round(2 * period)), -int(round(period / 2)) + 1)
    txwt = -tightness * np.log(-window / period) ** 2
    cum = np.zeros(n)
    back = np.full(n, -1, dtype=np.int64)
    first = True
    for i in range(n):
        cand = i + window
        ok = cand >= 0
        if not ok.any():
            cum[i] = local[i]
            continue
        scores = np.where(ok, cum[np.clip(cand, 0, None)] + txwt, -np.inf)
        j = int(np.argmax(scores))
        if first and local[i] < 0.01 * local.max():
            cum[i] = local[i]
        else:
            first = False
            cum[i] = local[i] + scores[j]
            back[i] = cand[j]
    # last beat: last local max of cum above half the median local-max score
    is_max = np.r_[False, (cum[1:-1] > cum[:-2]) & (cum[1:-1] >= cum[2:]), False]
    med = np.median(cum[is_max]) if is_max.any() else 0.0
    cands = np.nonzero(is_max & (cum > 0.5 * med))[0]
    i = int(cands[-1]) if len(cands) else int(np.argmax(cum))
    beats = []
    while i >= 0:
        beats.append(i)
        i = int(back[i])
    beats = np.array(beats[::-1])
    # trim weak beats at the edges
    if len(beats):
        strength = local[beats]
        thr = 0.5 * np.sqrt(np.mean(strength ** 2))
        keep = np.nonzero(strength > thr)[0]
        if len(keep):
            beats = beats[keep[0]:keep[-1] + 1]
    return beats / FPS


def beat_chords(beat_times, chord_path, duration, chord_fps=10):
    """Chord class per beat interval (majority vote of 10 fps frames)."""
    ibi = float(np.median(np.diff(beat_times))) if len(beat_times) > 1 else 0.5
    edges = list(beat_times) + [min(duration, beat_times[-1] + ibi)]
    out = []
    for a, b in zip(edges[:-1], edges[1:]):
        lo, hi = int(np.floor(a * chord_fps)), max(int(np.floor(a * chord_fps)) + 1, int(np.ceil(b * chord_fps)))
        seg = chord_path[lo:hi]
        out.append(int(np.bincount(seg, minlength=25).argmax()) if len(seg) else 24)
    return out


def downbeat_phase(beat_classes, beats_per_bar=4):
    changes = [0] + [int(beat_classes[i] != beat_classes[i - 1]) for i in range(1, len(beat_classes))]
    scores = [sum(changes[i] for i in range(ph, len(changes), beats_per_bar)) for ph in range(beats_per_bar)]
    return int(np.argmax(scores))


if __name__ == "__main__":
    import json
    import sys
    from pathlib import Path

    wav = Path(sys.argv[1])
    sig = cr.load_audio_44k_int16(wav)
    onset = onset_envelope(sig)
    bpm = estimate_tempo(onset)
    beats = track_beats(onset, bpm)
    _, path = cr.recognize(sig)
    classes = beat_chords(beats, path, len(sig) / 44100)
    phase = downbeat_phase(classes)
    print(f"tempo {bpm:.1f} BPM, {len(beats)} beats, downbeat phase {phase}")
    truth = wav.with_suffix(".json")
    if truth.exists():
        t = json.loads(truth.read_text())
        tb = np.array(t["beats"])
        err = [np.min(np.abs(tb - b)) for b in beats]
        print(f"truth {t['bpm']} BPM; beat error median {np.median(err) * 1000:.0f} ms, "
              f"within 70ms: {np.mean(np.array(err) < 0.07):.0%}")
    bar = []
    for i, c in enumerate(classes):
        if (i - phase) % 4 == 0 and bar:
            print(" | ".join(bar))
            bar = []
        bar.append(f"{cr.class_label(c):6s}")
    print(" | ".join(bar))
    print("segments:", cr.segments(path))
