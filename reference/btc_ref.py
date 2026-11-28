"""Reference: BTC's published inference, step by step (BTC-ISMIR19 @ 2682317).

Reproduces utils/mir_eval_modules.audio_file_to_features + the prediction loop of test.py,
one window at a time on the CPU, with the vendored model and checkpoint. The only changes are
the ones Python 3.14 / librosa 1.x force:
  - librosa.load(sr=22050) is replaced by passing 22.05 kHz mono float32 samples directly
    (synthetic songs are rendered at 22.05 kHz; files are decoded by ffmpeg);
  - songs shorter than 10 s no longer crash (upstream leaves `feature` undefined);
  - `librosa.cqt` gets the same arguments as upstream, so today's librosa defaults apply.
The server's pipeline/chords.py must reproduce these labels exactly (tests/test_chords.py).

Run with the server environment:  uv run --directory server python -I ../reference/btc_ref.py <audio>
"""

import sys
from pathlib import Path

import librosa
import numpy as np
import torch

from music_helper_server.vendor.btc import load_btc

SONG_HZ = 22050
INST_LEN = 10.0
N_BINS, BINS_PER_OCTAVE, HOP = 144, 24, 2048
TIMESTEP = 108
WEIGHTS = Path(__file__).resolve().parents[1] / "server" / "models" / "btc" / "btc_model_large_voca.pt"


def published_features(original_wav):
    """audio_file_to_features, after librosa.load. Returns (feature [144, T], feature_per_second)."""
    sr = SONG_HZ
    currunt_sec_hz = 0
    feature = None
    while len(original_wav) > currunt_sec_hz + SONG_HZ * INST_LEN:
        start_idx = int(currunt_sec_hz)
        end_idx = int(currunt_sec_hz + SONG_HZ * INST_LEN)
        tmp = librosa.cqt(original_wav[start_idx:end_idx], sr=sr, n_bins=N_BINS,
                          bins_per_octave=BINS_PER_OCTAVE, hop_length=HOP)
        feature = tmp if start_idx == 0 else np.concatenate((feature, tmp), axis=1)
        currunt_sec_hz = end_idx
    tmp = librosa.cqt(original_wav[currunt_sec_hz:], sr=sr, n_bins=N_BINS,
                      bins_per_octave=BINS_PER_OCTAVE, hop_length=HOP)
    feature = tmp if feature is None else np.concatenate((feature, tmp), axis=1)
    feature = np.log(np.abs(feature) + 1e-6)
    feature_per_second = INST_LEN / TIMESTEP
    return feature, feature_per_second


def published_predict(feature, model, mean, std):
    """test.py's loop: returns the predicted class of every real (unpadded) frame."""
    feature = feature.T
    feature = (feature - mean) / std
    n_timestep = TIMESTEP
    num_pad = n_timestep - (feature.shape[0] % n_timestep)
    n_real = feature.shape[0]
    feature = np.pad(feature, ((0, num_pad), (0, 0)), mode="constant", constant_values=0)
    num_instance = feature.shape[0] // n_timestep
    preds = []
    with torch.no_grad():
        model.eval()
        feature = torch.tensor(feature, dtype=torch.float32).unsqueeze(0)
        for t in range(num_instance):
            logits = model(feature[:, n_timestep * t:n_timestep * (t + 1), :])
            probs = torch.softmax(logits, -1)
            _, indices = torch.topk(probs, 2)  # upstream: predictions = indices[:, :, 0]
            preds.extend(indices[0, :, 0].tolist())
    return np.array(preds[:n_real], dtype=np.int64)


def reference_labels(wav, model=None, mean=None, std=None):
    if model is None:
        model, mean, std = load_btc(WEIGHTS, "cpu")
    feature, _ = published_features(np.asarray(wav, dtype=np.float32))
    return published_predict(feature, model, mean, std)


if __name__ == "__main__":
    from music_helper_server.pipeline.chords import decode_audio
    from music_helper_server.pipeline.vocab import label_of_class

    labels = reference_labels(decode_audio(Path(sys.argv[1])))
    prev, start = None, 0
    for i, c in enumerate(list(labels) + [-1]):
        if c != prev:
            if prev is not None:
                print(f"{start * INST_LEN / TIMESTEP:8.3f} {i * INST_LEN / TIMESTEP:8.3f} {label_of_class(prev)}")
            prev, start = c, i
