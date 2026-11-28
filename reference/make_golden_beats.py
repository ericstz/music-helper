"""Write synthetic-song golden data for the Kotlin beat/grid tests.

For each synthetic song: raw mono PCM16 plus the Python reference results
(tempo, beat times, per-beat chord classes, downbeat phase) and ground truth.

Usage:  python -I reference/make_golden_beats.py
"""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import beats_ref as br  # noqa: E402
import chords_ref as cr  # noqa: E402
import synth  # noqa: E402

GOLDEN = Path(__file__).resolve().parents[1] / "engine" / "src" / "test" / "resources" / "golden"
SONGS = {"synth96": (96, "C G Am F"), "synth128": (128, "Dm A# F C")}


def main():
    GOLDEN.mkdir(parents=True, exist_ok=True)
    models = cr.load_models()
    for name, (bpm, prog) in SONGS.items():
        pcm, truth = synth.render(bpm, prog)
        onset = br.onset_envelope(pcm)
        tempo = br.estimate_tempo(onset)
        beats = br.track_beats(onset, tempo)
        _, path = cr.recognize(pcm, models)
        classes = br.beat_chords(beats, path, len(pcm) / 44100)
        phase = br.downbeat_phase(classes)
        (GOLDEN / f"{name}.pcm16").write_bytes(pcm.astype("<i2").tobytes())
        (GOLDEN / f"{name}.json").write_text(json.dumps({
            "truth": truth,
            "tempo": tempo,
            "beats": [float(b) for b in beats],
            "beat_classes": [int(c) for c in classes],
            "downbeat_phase": phase,
            "path": [int(c) for c in path],
        }))
        print(f"{name}: tempo {tempo:.2f}, {len(beats)} beats, phase {phase}")


if __name__ == "__main__":
    main()
