"""Measure the BTC chord step: accuracy on synthetic songs with known chords (overall and per
quality, with a confusion summary), feature statistics vs the checkpoint's training mean/std,
CPU/GPU agreement and timing on a real song.

Metrics per frame (0.25 s around chord changes ignored):
  exact     label identical (root and quality)
  notes     same pitch-class set (Bdim7 = Ddim7, Bm7b5 = Dm6 count as right)
  maj/min   root right and quality simplified to maj/min right (the v0.1 vocabulary)

Usage:  uv run --directory server python -I ../reference/measure_btc.py [real-audio-file]
"""

import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
import torch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import btc_ref  # noqa: E402
from make_golden_btc import SYNTH_SONGS, render_synth  # noqa: E402

from music_helper_server.pipeline.chords import (  # noqa: E402
    FRAME_SECONDS, ChordRecognizer, decode_audio, log_cqt,
)  # fmt: skip
from music_helper_server.pipeline.vocab import ROOTS, Chord, chord_from_class  # noqa: E402

BOUNDARY = 0.25


def parse_label(lab):
    root, _, q = lab.partition(":")
    return Chord(ROOTS.index(root), q or "maj")


def truth_at(truth, t):
    for a, b, lab in truth:
        if a + BOUNDARY <= t < b - BOUNDARY:
            return parse_label(lab)
    return None


def main(real):
    cpu = ChordRecognizer(btc_ref.WEIGHTS, "cpu")
    print(f"checkpoint feature mean {cpu.mean:.3f} std {cpu.std:.3f}\n")
    tot = exact = notes = majmin = 0
    per_q = defaultdict(lambda: [0, 0, 0])  # exact, notes, total
    confusion = defaultdict(lambda: defaultdict(int))
    feats_all = []
    for _name, params in SYNTH_SONGS.items():
        wav, truth = render_synth(params)
        feats = log_cqt(wav)
        feats_all.append(feats)
        for i, c in enumerate(cpu.predict(feats).classes):
            t = truth_at(truth["btc_chords"], i * FRAME_SECONDS)
            if t is None:
                continue
            p = chord_from_class(int(c))
            ok_exact = p == t
            ok_notes = set(p.pitch_classes) == set(t.pitch_classes)
            ok_mm = p.root == t.root and p.simplified() == t.simplified()
            tot, exact, notes, majmin = tot + 1, exact + ok_exact, notes + ok_notes, majmin + ok_mm
            q = per_q[t.quality]
            q[0], q[1], q[2] = q[0] + ok_exact, q[1] + ok_notes, q[2] + 1
            pred = p.quality if p.root == t.root else ("same notes, other root " if ok_notes else "other root ") + p.quality
            confusion[t.quality][pred] += 1
    f = np.concatenate(feats_all)
    print(f"synthetic songs ({tot} frames): exact {exact / tot:.1%}, same notes {notes / tot:.1%}, "
          f"maj/min {majmin / tot:.1%}   (features mean {f.mean():.3f} std {f.std():.3f})")
    print(f"{'quality':8s} {'exact':>6s} {'notes':>6s}  predicted as")
    for qual, (e, n, t) in sorted(per_q.items()):
        top = sorted(confusion[qual].items(), key=lambda kv: -kv[1])[:2]
        print(f"{qual:8s} {e / t:6.0%} {n / t:6.0%}  " + ", ".join(f"{p} {k / t:.0%}" for p, k in top))
    if real:
        wav = decode_audio(Path(real))
        print(f"\nreal song: {Path(real).name}, {len(wav) / 22050:.1f} s")
        t0 = time.perf_counter()
        decode_audio(Path(real))
        t_dec = time.perf_counter() - t0
        t0 = time.perf_counter()
        feats = log_cqt(wav)
        t_feat = time.perf_counter() - t0
        print(f"  features mean {feats.mean():.3f} std {feats.std():.3f}")
        t0 = time.perf_counter()
        c_cpu = cpu.predict(feats).classes
        t_cpu = time.perf_counter() - t0
        line = f"  timing: decode {t_dec:.2f} s, features {t_feat:.2f} s, model CPU {t_cpu:.3f} s"
        if torch.cuda.is_available():
            gpu = ChordRecognizer(btc_ref.WEIGHTS, "cuda")
            gpu.predict(feats)
            torch.cuda.synchronize()
            t0 = time.perf_counter()
            c_gpu = gpu.predict(feats).classes
            torch.cuda.synchronize()
            line += f", model GPU {time.perf_counter() - t0:.3f} s; GPU/CPU agreement {(c_cpu == c_gpu).mean():.2%}"
        print(line)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
