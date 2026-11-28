"""Real-music evaluation of the chord pipeline (story B7) on reference/eval/billboard.json.

    uv run --directory server python -I ../reference/eval_btc.py fetch [--spares]   # find + download
    uv run --directory server python -I ../reference/eval_btc.py align              # offsets, checks
    uv run --directory server python -I ../reference/eval_btc.py eval               # metrics table

fetch: searches YouTube (yt-dlp, 8 results) for each song and keeps the result closest in duration
       to the annotation, preferring official "- Topic" uploads and skipping live/cover/remix/
       karaoke versions; downloads into the server's cache; writes the choice to the manifest.
align: finds the offset (-15..+15 s) between the YouTube audio and the annotation that maximizes
       maj/min agreement, and flags mismatches (different edit: duration differs > 8 s, or best
       agreement < 50 %).
eval:  mir_eval chord metrics (duration-weighted: root, majmin, sevenths, tetrads, mirex) plus
       "notes" (same pitch-class set), per song and overall, for each loudness normalization:
         none            published behaviour
         feature_mean    log-CQT features shifted to the checkpoint's training mean
         lufs<T>         audio gain set to T LUFS (ITU-R BS.1770, pyloudnorm) before features
       and the same at -6 dB input gain (robustness).
"""

import argparse
import json
import re
import sys
from pathlib import Path

import mir_eval
import numpy as np
import pyloudnorm
import yt_dlp

HERE = Path(__file__).resolve().parent
MANIFEST = HERE / "eval" / "billboard.json"
LABS = HERE / "eval" / "billboard"

from music_helper_server.config import get_settings  # noqa: E402
from music_helper_server.pipeline.chords import (  # noqa: E402
    SAMPLE_RATE, ChordRecognizer, decode_audio, estimate_tuning, frame_times, log_cqt, normalize_loudness,
)
from music_helper_server.pipeline.vocab import label_of_class  # noqa: E402
from music_helper_server.sources.youtube import download_audio  # noqa: E402

BAD_WORDS = re.compile(r"\b(live|cover|remix|karaoke|instrumental|lyrics?|8d|slowed|sped|reverb|extended)\b", re.I)
METRICS = ("root", "majmin", "sevenths", "tetrads", "mirex")


def load_manifest():
    return json.loads(MANIFEST.read_text(encoding="utf-8"))


def save_manifest(m):
    MANIFEST.write_text(json.dumps(m, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def reference(song):
    """(intervals [n, 2], labels) of a Billboard full.lab (blank lines skipped)."""
    rows = [ln.split() for ln in (LABS / f"{song['billboard_id']:04d}.lab").read_text().splitlines() if ln.strip()]
    ints = np.array([[float(a), float(b)] for a, b, *_ in rows])
    ints[:-1, 1] = ints[1:, 0]  # the files have ~1e-14 s overlaps (float noise): make contiguous
    return ints, [r[2] for r in rows]


# ------------------------------------------------------------------------------ fetch


def fetch(spares):
    m = load_manifest()
    cache = get_settings().data_dir / "youtube"
    for song in m["songs"] + (m["spares"] if spares else []):
        intervals, _ = reference(song)
        ann_dur = float(intervals[-1, 1])
        if "youtube_id" not in song:
            q = f"ytsearch8:{song['artist']} {song['title']}"
            with yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True, "extract_flat": True}) as ydl:
                res = ydl.extract_info(q, download=False)
            best, best_score = None, None
            for e in res.get("entries", []):
                title, chan, dur = e.get("title") or "", e.get("channel") or e.get("uploader") or "", e.get("duration")
                if not dur or BAD_WORDS.search(title) and not BAD_WORDS.search(song["title"]):
                    continue
                score = abs(dur - ann_dur) - (10 if chan.endswith("- Topic") else 0)
                if best_score is None or score < best_score:
                    best, best_score = e, score
            if best is None:
                print(f"!! {song['title']}: no usable search result")
                continue
            song.update(youtube_id=best["id"], youtube_title=best.get("title"),
                        youtube_channel=best.get("channel") or best.get("uploader"))
            save_manifest(m)
        dl = download_audio(f"https://www.youtube.com/watch?v={song['youtube_id']}", cache)
        song["youtube_duration"] = dl.duration
        save_manifest(m)
        print(f"{song['billboard_id']:>5} {song['title'][:34]:34s} -> {song['youtube_id']} "
              f"[{song['youtube_channel']}] {dl.duration:.0f}s vs annotation {ann_dur:.0f}s"
              f"{' (cached)' if dl.cached else ''}")


# ------------------------------------------------------------------------------ helpers


def audio_of(song):
    return get_settings().data_dir / "youtube" / f"{song['youtube_id']}.m4a"


def est_intervals(classes, duration):
    """Frame classes -> contiguous (intervals, labels) from 0 to duration."""
    t = frame_times(len(classes))
    bounds = np.concatenate([[0.0], (t[1:] + t[:-1]) / 2, [duration]])
    ints, labs = [], []
    start = 0
    for i in range(1, len(classes) + 1):
        if i == len(classes) or classes[i] != classes[start]:
            ints.append([bounds[start], bounds[i]])
            labs.append(label_of_class(int(classes[start])))
            start = i
    return np.array(ints), labs


def sample(intervals, labels, times):
    idx = np.searchsorted(intervals[:, 0], times, side="right") - 1
    out = []
    for i, t in zip(idx, times, strict=True):
        out.append(labels[i] if 0 <= i < len(labels) and t < intervals[i, 1] else "N")
    return out


# ------------------------------------------------------------------------------ align


NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")


def transpose(label, k):
    """Harte label shifted by k semitones (bass inversions dropped)."""
    if label in ("N", "X") or k == 0:
        return label
    root, _, rest = label.partition(":")
    pc = mir_eval.chord.pitch_class_to_semitone(root)
    return NAMES[(pc + k) % 12] + (":" + rest.split("/")[0] if rest else "")


def template(label):
    """Unit pitch-class vector of a Harte label (absolute pitch classes); None for N/X."""
    if label in ("N", "X"):
        return None
    root, bitmap, _ = mir_eval.chord.encode(label)
    v = np.roll(np.asarray(bitmap, dtype=float), root)
    return v / np.linalg.norm(v) if v.any() else None


def align():
    """Offset between YouTube audio and annotation, found WITHOUT the system under test:
    maximize the match between the annotation's chord tones and the audio's chroma (tuning
    compensated). A song is usable when durations agree within 8 s and the chroma match at the
    best offset is >= 0.5 (matching recordings score 0.58-0.68 here; a wrong recording 0.39).
    The peak contrast is reported but not used: one-chord vamps (Chain Of Fools) have a flat
    curve whatever the offset, which is harmless since the chord barely changes."""
    import librosa

    m = load_manifest()
    rec = ChordRecognizer(get_settings().btc_weights)
    hop = 2048
    for song in m["songs"] + m["spares"]:
        if "youtube_id" not in song or not audio_of(song).exists():
            continue
        wav = decode_audio(audio_of(song))
        dur = len(wav) / SAMPLE_RATE
        tuning = float(librosa.estimate_tuning(y=wav, sr=SAMPLE_RATE, bins_per_octave=12))
        chroma = librosa.feature.chroma_cqt(y=wav, sr=SAMPLE_RATE, hop_length=hop, tuning=tuning)
        chroma = chroma / (np.linalg.norm(chroma, axis=0, keepdims=True) + 1e-9)
        times = librosa.frames_to_time(np.arange(chroma.shape[1]), sr=SAMPLE_RATE, hop_length=hop)
        ri, rl = reference(song)
        scores = []
        for off in np.arange(-15, 15.001, 0.1):
            labs = sample(ri + off, rl, times)
            vals = [chroma[:, i] @ t for i, lab in enumerate(labs) if (t := template(lab)) is not None]
            scores.append((float(np.mean(vals)) if vals else 0.0, round(float(off), 2)))
        best, offset = max(scores)
        contrast = best - float(np.median([s for s, _ in scores]))
        ann_dur = float(ri[-1, 1])
        ok = best >= 0.5 and abs(dur - ann_dur) <= 8
        # for information: BTC's maj/min agreement at that offset
        ei, el = est_intervals(rec.predict(log_cqt(wav)).classes, dur)
        grid = np.arange(0, dur, 0.1)
        comp = mir_eval.chord.majmin(sample(ri + offset, rl, grid), sample(ei, el, grid))
        btc = float(comp[comp >= 0].mean())
        song.update(offset=offset, tuning=round(tuning, 3), align_chroma=round(best, 3),
                    align_contrast=round(contrast, 3), usable=ok)
        song.pop("transpose", None)
        song.pop("align_majmin", None)
        print(f"{song['billboard_id']:>5} {song['title'][:34]:34s} offset {offset:+6.2f}s  tuning {tuning * 100:+4.0f}c  "
              f"chroma match {best:.2f} (peak +{contrast:.2f})  dur {dur:.0f}s vs {ann_dur:.0f}s  "
              f"{'OK      ' if ok else 'MISMATCH'}  [BTC majmin {btc:.0%}]")
    save_manifest(m)


# ------------------------------------------------------------------------------ eval


def methods(rec):
    import librosa

    meter = pyloudnorm.Meter(SAMPLE_RATE)

    def tuning_of(wav):  # in fractions of a 24-per-octave CQT bin
        return float(librosa.estimate_tuning(y=wav, sr=SAMPLE_RATE, bins_per_octave=24))

    def lufs(target, tuned=False):
        def f(wav):
            loud = meter.integrated_loudness(wav.astype(np.float64))
            w = (wav * 10 ** ((target - loud) / 20)).astype(np.float32)
            return log_cqt(w, tuning_of(wav) if tuned else 0.0)
        return f

    def fmean(tuned=False):
        def f(wav):
            feats = log_cqt(wav, tuning_of(wav) if tuned else 0.0)
            return feats - feats.mean() + rec.mean
        return f

    return {
        "DEFAULT": lambda wav: log_cqt(normalize_loudness(wav), estimate_tuning(wav)),  # the pipeline
        "none": log_cqt,
        "feature_mean": fmean(),
        "lufs-10": lufs(-10), "lufs-14": lufs(-14), "lufs-18": lufs(-18), "lufs-20": lufs(-20),
        "lufs-23": lufs(-23), "lufs-26": lufs(-26), "lufs-30": lufs(-30),
        "tuned+lufs-23": lufs(-23, tuned=True), "tuned+lufs-26": lufs(-26, tuned=True),
        "tuned": lambda wav: log_cqt(wav, tuning_of(wav)),
        "tuned+feature_mean": fmean(tuned=True),
        "tuned+lufs-14": lufs(-14, tuned=True),
        "tuned+lufs-18": lufs(-18, tuned=True),
    }


def notes_score(ri, rl, ei, el, dur):
    """Duration-weighted share of time where reference and estimate have the same pitch classes."""
    grid = np.arange(0, dur, 0.05)
    ref, est = sample(ri, rl, grid), sample(ei, el, grid)
    keep = right = 0
    for r, e in zip(ref, est, strict=True):
        if r in ("N", "X"):
            continue
        rr, rb, _ = mir_eval.chord.encode(r)
        keep += 1
        if e in ("N", "X"):
            continue
        er, eb, _ = mir_eval.chord.encode(e)
        right += set(np.nonzero(np.roll(rb, rr))[0]) == set(np.nonzero(np.roll(eb, er))[0])
    return right / keep if keep else 0.0


def evaluate():
    m = load_manifest()
    rec = ChordRecognizer(get_settings().btc_weights)
    songs = [s for s in m["songs"] + m["spares"] if s.get("usable")][:10]
    meths = methods(rec)
    results = {}  # (method, gain) -> list of (weight, scores)
    per_song = {}
    for song in songs:
        wav = decode_audio(audio_of(song))
        dur = len(wav) / SAMPLE_RATE
        ri, rl = reference(song)
        ri = ri + song["offset"]
        for gain_db in (0, -6):
            g = np.float32(10 ** (gain_db / 20))
            for name, feat in meths.items():
                if gain_db and name not in ("DEFAULT", "none", "feature_mean", "lufs-14", "lufs-18", "tuned+feature_mean", "tuned+lufs-14"):
                    continue
                ei, el = est_intervals(rec.predict(feat(wav * g)).classes, dur)
                ri_c, rl_c = mir_eval.util.adjust_intervals(ri, rl, 0.0, dur, "N", "N")
                ei_c, el_c = mir_eval.util.adjust_intervals(ei, el, 0.0, dur, "N", "N")
                sc = mir_eval.chord.evaluate(ri_c, rl_c, ei_c, el_c)
                scores = {k: sc[k] for k in METRICS}
                scores["notes"] = notes_score(ri, rl, ei, el, dur)
                results.setdefault((name, gain_db), []).append((dur, scores))
                if gain_db == 0:
                    per_song.setdefault(song["title"], {})[name] = scores
        print(f"  done: {song['title']}", file=sys.stderr)
    cols = (*METRICS, "notes")
    print(f"\n{len(songs)} songs, {sum(w for w, _ in results[('none', 0)]) / 60:.1f} min of music\n")
    print(f"{'method':14s} {'gain':>5s} " + " ".join(f"{c:>8s}" for c in cols))
    for (name, gain_db), rows in results.items():
        tot = sum(w for w, _ in rows)
        avg = {c: sum(w * s[c] for w, s in rows) / tot for c in cols}
        print(f"{name:14s} {gain_db:>4d}dB " + " ".join(f"{avg[c]:8.1%}" for c in cols))
    print("\nper song (gain 0 dB): majmin / sevenths, none vs DEFAULT (the pipeline)")
    for title, d in per_song.items():
        print(f"  {title[:36]:36s} " + "  ".join(
            f"{k}: {d[k]['majmin']:.0%}/{d[k]['sevenths']:.0%}" for k in ("none", "DEFAULT")))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("command", choices=["fetch", "align", "eval"])
    p.add_argument("--spares", action="store_true")
    a = p.parse_args()
    {"fetch": lambda: fetch(a.spares), "align": align, "eval": evaluate}[a.command]()
