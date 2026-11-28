"""Reference: upstream Beat This! (CPJKU/beat_this @ b95c8ab, MIT) on the test songs -> goldens.

Runs in an isolated environment with the published stack (torch 2.11 + torchaudio 2.11, which
has no build for the server's torch 2.14), e.g.:

    uv venv <env> --python 3.14
    uv pip install --python <env> "torch==2.11.*" "torchaudio==2.11.*" --index-url https://download.pytorch.org/whl/cpu
    uv pip install --python <env> "beat-this @ git+https://github.com/CPJKU/beat_this@b95c8ab0c58c2d9fcfd40508ae8dffbc05ac4f5c" soundfile
    <env>/Scripts/python -I reference/beat_this_ref.py server/models/beat_this/final0.ckpt [real-audio...]

Writes server/tests/golden/beats_<song>.npz: frame logits (50 fps), beats and downbeats (s) from
the "minimal" postprocessor, and the sha256 of the input audio. The server's vendored version
(pipeline/beats.py) must reproduce them (tests/test_beats.py).
"""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from test_songs import REPEATS, SONGS, SR, render  # noqa: E402

from beat_this.inference import Audio2Frames  # noqa: E402
from beat_this.model.postprocessor import Postprocessor  # noqa: E402

GOLDEN = HERE.parent / "server" / "tests" / "golden"


def decode(path):
    """Same ffmpeg call as the server's pipeline.chords.decode_audio (mono, 22.05 kHz, float32)."""
    out = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-ac", "1",
                          "-ar", str(SR), "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(out, dtype=np.float32).copy()


def sha(wav):
    return hashlib.sha256(np.ascontiguousarray(wav, dtype=np.float32).tobytes()).hexdigest()


def main(ckpt, real_files):
    a2f = Audio2Frames(checkpoint_path=ckpt, device="cpu")
    post = Postprocessor(type="minimal")
    inputs = [(f"synth_{k}", *render(v), json.dumps({**v, "repeats": REPEATS, "sr": SR}))
              for k, v in SONGS.items()]
    inputs += [(f"file_{Path(f).stem}", decode(f), None, json.dumps({"file": Path(f).name}))
               for f in real_files]
    for name, wav, _truth, meta in inputs:
        beat_logits, downbeat_logits = a2f(wav, SR)
        beats, downbeats = post(beat_logits, downbeat_logits)
        np.savez_compressed(GOLDEN / f"beats_{name}.npz",
                            beat_logits=beat_logits.numpy().astype(np.float32),
                            downbeat_logits=downbeat_logits.numpy().astype(np.float32),
                            beats=np.asarray(beats, dtype=np.float64),
                            downbeats=np.asarray(downbeats, dtype=np.float64),
                            audio_sha256=np.str_(sha(wav)), meta=np.str_(meta))
        print(f"{name}: {len(beats)} beats, {len(downbeats)} downbeats")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
