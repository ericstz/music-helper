# B2 results: BTC large-vocabulary chords (2026-11-28)

Model: BTC (Park et al., ISMIR 2019), large vocabulary (170 classes = 12 roots × 14 qualities + X +
N), commit `2682317`, weights sha256 `1673d23f…ab51`. Machine: i7-14700KF, RTX 5080, torch
2.14.1+cu130, librosa 1.0.1, Python 3.14.

## Fidelity chain (all exact)

| Check | Result |
|---|---|
| Vendored model (`vendor/btc/model.py`) vs upstream classes, same weights | max logit difference **0.0** (random input and 21 windows of a real song) |
| Production pipeline (`pipeline/chords.py`, batched) vs published inference (`reference/btc_ref.py`, test.py loop) | **identical labels** on 4 synthetic songs and 1 real song (`tests/test_chords.py`) |
| GPU vs CPU | **100 %** identical labels |
| Checkpoint loading | `torch.load(weights_only=True)`; only the numpy float scalar and float dtypes are allow-listed (for `mean`/`std`) |

Not reproducible exactly: BTC was trained with librosa 0.6.3. Two `cqt` defaults changed since
(pad_mode, resampler of the multi-rate CQT). Setting them back to 0.6.3 behaviour changed **no
label** on the synthetic songs and the feature mean by < 0.002, so the published call is kept.

## Accuracy on synthetic songs (`reference/measure_btc.py`)

4 songs, 922 frames, every quality of the vocabulary (saw-wave pads + bass + drums, rendered by
`reference/synth.py`). Frames within 0.25 s of a chord change ignored.

| Metric | |
|---|---|
| Exact label | 59.5 % |
| Same notes (pitch-class set; Bdim7 = Ddim7, Bm7b5 = Dm6) | 67.9 % |
| Root + maj/min (the v0.1 vocabulary) | 91.6 % |

| Quality | exact | same notes | mostly predicted as |
|---|---|---|---|
| maj, min, dim | 100 % | 100 % | itself |
| 7 | 97 % | 97 % | itself |
| min7 | 98 % | 98 % | itself |
| dim7 | 0 % | 100 % | dim7 on another root (same 4 notes: symmetric chord) |
| hdim7 | 0 % | 100 % | min6 on another root (same notes: Bm7b5 = Dm6) |
| min6 | 52 % | 52 % | min6 / min |
| aug | 46 % | 46 % | maj |
| sus4 | 22 % | 22 % | maj |
| maj7, maj6, sus2, minmaj7 | 0 % | 0 % | the plain triad |

Caveat: the synthetic timbre is far from BTC's training data (real recordings), so this is a
lower bound for the rare qualities, not a real-music accuracy. Real-music evaluation: story B7.

## Loudness sensitivity (real song, 213 s)

BTC has no level normalization: the same song played quieter gets different labels.

| Gain | Labels equal to 0 dB |
|---|---|
| −12 dB | 74.8 % |
| −6 dB | 83.8 % |
| −3 dB | 92.1 % |
| +3 dB | 92.3 % |

The real song's feature mean is −1.64 vs −2.23 in BTC's training statistics (a loud modern
master). Shifting the features to the training mean changes 13.4 % of the labels. Which level
gives the *right* chords can only be decided on real songs with reference chords: story B7.

## Timing (213 s song)

decode (ffmpeg) 0.15 s · features (CQT) 0.29 s · model 0.022 s on GPU (0.066 s on CPU).
