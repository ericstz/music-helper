"""Beat This! (Foscarin, Schlüter, Widmer, ISMIR 2024): beat and downbeat tracking.

Vendored from https://github.com/CPJKU/beat_this at commit
b95c8ab0c58c2d9fcfd40508ae8dffbc05ac4f5c (MIT License, see LICENSE in this folder).
Inference path only; torchaudio's MelSpectrogram is replaced by an equivalent in plain torch
(torchaudio has no build for the server's torch). See model.py and inference.py.
"""

from music_helper_server.vendor.beat_this.inference import BeatThisTracker, LogMelSpect
from music_helper_server.vendor.beat_this.model import BeatThis

__all__ = ["BeatThis", "BeatThisTracker", "LogMelSpect"]
