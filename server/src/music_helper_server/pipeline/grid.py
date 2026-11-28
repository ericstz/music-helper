"""Beat-synchronous chord grid and key (port of v0.1 engine/ChordGrid.kt + KeyEstimator, extended
to BTC's large vocabulary).

- Chord per beat: majority vote of the chord frames whose centre falls in [beat_i, beat_i+1);
  the last beat lasts one median inter-beat interval (v0.1 rule; avoids a long silent tail).
  Ties go to the class with the highest summed confidence. No frame -> nearest frame.
- Key: Krumhansl-Kessler profiles correlated with a pitch-class histogram of the beat chords
  (every chord tone counts once, the root twice; X and N ignored).
"""

from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from music_helper_server.pipeline.vocab import FLAT_MAJOR_TONICS, N_CLASS, ROOTS, chord_from_class

FloatArray = npt.NDArray[np.float64]
IntArray = npt.NDArray[np.int64]

# Krumhansl-Kessler key profiles, index 0 = tonic
MAJOR_PROFILE = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
MINOR_PROFILE = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])
FLAT_NAMES = ("C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B")


def beat_chords(
    beats: FloatArray,
    frame_times: FloatArray,
    frame_classes: IntArray,
    frame_confidence: npt.NDArray[np.floating] | None = None,
) -> IntArray:
    """Chord class (vocab ids) for each beat interval."""
    if len(beats) == 0:
        return np.zeros(0, dtype=np.int64)
    if len(frame_classes) == 0:
        return np.full(len(beats), N_CLASS, dtype=np.int64)
    conf = np.ones(len(frame_classes)) if frame_confidence is None else frame_confidence
    ibi = float(np.median(np.diff(beats))) if len(beats) > 1 else 0.5
    ends = np.append(beats[1:], beats[-1] + ibi)
    out = np.empty(len(beats), dtype=np.int64)
    lo = np.searchsorted(frame_times, beats, side="left")
    hi = np.searchsorted(frame_times, ends, side="left")
    for i in range(len(beats)):
        sel = frame_classes[lo[i] : hi[i]]
        if len(sel) == 0:
            nearest = int(np.argmin(np.abs(frame_times - beats[i])))
            out[i] = frame_classes[nearest]
            continue
        values, counts = np.unique(sel, return_counts=True)
        best = values[counts == counts.max()]
        if len(best) > 1:  # tie: highest summed confidence
            w = [float(conf[lo[i] : hi[i]][sel == v].sum()) for v in best]
            out[i] = best[int(np.argmax(w))]
        else:
            out[i] = best[0]
    return out


@dataclass(frozen=True)
class Key:
    tonic: int  # pitch class, C = 0
    minor: bool
    confidence: float  # Pearson correlation with the winning profile

    @property
    def prefers_flats(self) -> bool:
        """Flat keys: F Bb Eb Ab Db Gb major and their relative minors."""
        major_tonic = (self.tonic + 3) % 12 if self.minor else self.tonic
        return major_tonic in FLAT_MAJOR_TONICS

    @property
    def name(self) -> str:
        names = FLAT_NAMES if self.prefers_flats else ROOTS
        return f"{names[self.tonic]} {'minor' if self.minor else 'major'}"


def chord_histogram(classes: IntArray) -> FloatArray:
    hist = np.zeros(12)
    for c in classes:
        chord = chord_from_class(int(c))
        if chord.root is None:
            continue
        hist[chord.root] += 1.0  # the root counts twice
        for pc in chord.pitch_classes:
            hist[pc] += 1.0
    return hist


def estimate_key(classes: IntArray) -> Key | None:
    hist = chord_histogram(classes)
    if hist.sum() == 0 or np.all(hist == hist[0]):
        return None
    best: Key | None = None
    for tonic in range(12):
        for minor, profile in ((False, MAJOR_PROFILE), (True, MINOR_PROFILE)):
            r = float(np.corrcoef(hist, np.roll(profile, tonic))[0, 1])
            if best is None or r > best.confidence:
                best = Key(tonic, minor, r)
    return best
