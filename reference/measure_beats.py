"""Benchmark beat/downbeat tracking on synthetic songs with known beats and bars, and check
regularity on a real song:
  BT+DP    Beat This! activations + dynamic-programming beats + meter/phase from downbeat probs
           (server default, pipeline/beats.py "regular")
  BT-min   Beat This! with its upstream "minimal" peak picking
  v0.1     the v0.1 tracker (reference/beats_ref.py: spectral flux + Ellis DP), beats only

Metrics (MIREX-style, 70 ms tolerance, one-to-one matching, no trimming):
  F beat F-measure, err median |error| (ms), dF downbeat F-measure, bpb beats per bar, bpm.
madmom's DBN is not measured: it cannot be installed here (no Windows wheel, needs a C compiler).

Usage:  uv run --directory server python -I ../reference/measure_beats.py [real-audio-file]
"""

import subprocess
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import beats_ref  # noqa: E402
import synth  # noqa: E402
from test_songs import REPEATS, SONGS, render  # noqa: E402

from music_helper_server.config import get_settings  # noqa: E402
from music_helper_server.pipeline.beats import BeatTracker  # noqa: E402
from music_helper_server.pipeline.chords import decode_audio  # noqa: E402

TOL = 0.07


def f_measure(est, ref, tol=TOL):
    est, ref = np.sort(np.asarray(est)), np.sort(np.asarray(ref))
    if len(est) == 0 or len(ref) == 0:
        return 0.0, float("nan")
    used = np.zeros(len(est), bool)
    errors = []
    for r in ref:
        d = np.abs(est - r)
        d[used] = np.inf
        j = int(np.argmin(d))
        if d[j] <= tol:
            used[j] = True
            errors.append(d[j])
    hits = len(errors)
    if hits == 0:
        return 0.0, float("nan")
    p, rc = hits / len(est), hits / len(ref)
    return 2 * p * rc / (p + rc), float(np.median(errors))


def v01(pcm16_44k):
    onset = beats_ref.onset_envelope(pcm16_44k)
    bpm = beats_ref.estimate_tempo(onset)
    return beats_ref.track_beats(onset, bpm), bpm


def local_tempi(b, span=30):
    out = []
    for a in range(0, int(b[-1]), span):
        sel = b[(b >= a) & (b < a + span)]
        if len(sel) > 2:
            out.append(60 * (len(sel) - 1) / (sel[-1] - sel[0]))
    return out


def main(real):
    bt = BeatTracker(get_settings().beat_this_checkpoint)
    print(f"Beat This! on {bt.device}\n")
    hdr = "F     err  dF    bpb bpm"
    print(f"{'song':8s} {'true':9s} | BT+DP  {hdr} | BT-min {hdr} | v0.1 F  err   bpm")
    agg = {k: [] for k in ("dp_f", "dp_df", "dp_bpb", "min_f", "min_df", "min_bpb", "v_f")}
    for name, params in SONGS.items():
        wav, truth = render(params)
        row = f"{name:8s} {params['bpm']:>3} {truth['beats_per_bar']}/4  "
        for key, post in (("dp", "regular"), ("min", "minimal")):
            r = bt.track(wav, post)
            f, err = f_measure(r.beats, truth["beats"])
            df, _ = f_measure(r.downbeats, truth["downbeats"])
            ok = r.beats_per_bar == truth["beats_per_bar"]
            agg[f"{key}_f"].append(f); agg[f"{key}_df"].append(df); agg[f"{key}_bpb"].append(ok)  # noqa: E702
            row += f"| {f:5.3f} {err * 1000:3.0f}ms {df:5.3f} {r.beats_per_bar}{'ok' if ok else '!!'} {r.bpm:5.1f} "
        pcm, _ = synth.render(params["bpm"], params["progression"], repeats=REPEATS,
                              beats_per_bar=params["beats_per_bar"], sr=44100)
        vb, vbpm = v01(pcm)
        vf, verr = f_measure(vb, truth["beats"])
        agg["v_f"].append(vf)
        print(row + f"| {vf:5.3f} {verr * 1000:3.0f}ms {vbpm:5.1f}")
    n = len(SONGS)
    print(f"\nmean beat F: BT+DP {np.mean(agg['dp_f']):.3f}, BT-min {np.mean(agg['min_f']):.3f}, "
          f"v0.1 {np.mean(agg['v_f']):.3f}")
    print(f"downbeat F: BT+DP {np.mean(agg['dp_df']):.3f}, BT-min {np.mean(agg['min_df']):.3f}; "
          f"time signature right: BT+DP {sum(agg['dp_bpb'])}/{n}, BT-min {sum(agg['min_bpb'])}/{n}")
    if real:
        wav = decode_audio(Path(real))
        print(f"\nreal song {Path(real).name} ({len(wav) / 22050:.0f} s), local tempo per 30 s:")
        for post in ("regular", "minimal"):
            bt.track(wav, post)
            t0 = time.perf_counter()
            r = bt.track(wav, post)
            dt = time.perf_counter() - t0
            lt = local_tempi(r.beats)
            print(f"  BT {post:8s}: {len(r.beats)} beats, {r.beats_per_bar}/4, {r.bpm:6.2f} BPM, {dt:.2f} s; "
                  f"local {min(lt):.1f}-{max(lt):.1f} BPM")
        pcm = np.frombuffer(subprocess.run(
            ["ffmpeg", "-nostdin", "-v", "error", "-i", real, "-ac", "1", "-ar", "44100", "-f", "s16le", "-"],
            capture_output=True, check=True).stdout, dtype=np.int16)
        vb, vbpm = v01(pcm)
        lt = local_tempi(vb)
        r = bt.track(wav, "regular")
        agree, _ = f_measure(vb, r.beats)
        print(f"  v0.1        : {len(vb)} beats, {vbpm:6.2f} BPM; local {min(lt):.1f}-{max(lt):.1f} BPM; "
              f"agreement with BT+DP F={agree:.3f}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
