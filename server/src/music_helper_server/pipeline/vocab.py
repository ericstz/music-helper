"""BTC's large chord vocabulary as data: 12 roots x 14 qualities + X (unknown) + N (no chord).

Class id layout (BTC utils/mir_eval_modules.idx2voca_chord): id = root * 14 + quality_index for
id < 168, 168 = X, 169 = N. Roots use sharps with C = 0. Labels follow BTC / mir_eval
("C", "C:min", "G:7", "N"), the major chord being written as the bare root.
"""

import json
from dataclasses import dataclass
from typing import Any

ROOTS = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
QUALITIES = (
    "min", "maj", "dim", "aug", "min6", "maj6", "min7",
    "minmaj7", "maj7", "7", "dim7", "hdim7", "sus2", "sus4",
)  # fmt: skip
INTERVALS: dict[str, tuple[int, ...]] = {
    "min": (0, 3, 7),
    "maj": (0, 4, 7),
    "dim": (0, 3, 6),
    "aug": (0, 4, 8),
    "min6": (0, 3, 7, 9),
    "maj6": (0, 4, 7, 9),
    "min7": (0, 3, 7, 10),
    "minmaj7": (0, 3, 7, 11),
    "maj7": (0, 4, 7, 11),
    "7": (0, 4, 7, 10),
    "dim7": (0, 3, 6, 9),
    "hdim7": (0, 3, 6, 10),
    "sus2": (0, 2, 7),
    "sus4": (0, 5, 7),
}
# Simplify: every quality to its triad family (the v0.1 vocabulary). sus/aug have no third:
# sus -> maj, aug -> maj, dim/hdim7/dim7 -> min (minor third).
SIMPLE: dict[str, str] = {
    "min": "min", "maj": "maj", "dim": "min", "aug": "maj", "min6": "min", "maj6": "maj",
    "min7": "min", "minmaj7": "min", "maj7": "maj", "7": "maj", "dim7": "min", "hdim7": "min",
    "sus2": "maj", "sus4": "maj",
}  # fmt: skip

NUM_CLASSES = 170
X_CLASS = 168
N_CLASS = 169


@dataclass(frozen=True)
class Chord:
    """root: pitch class (C = 0) or None for N/X; quality: one of QUALITIES, "N" or "X"."""

    root: int | None
    quality: str

    @property
    def label(self) -> str:
        if self.root is None:
            return self.quality
        name = ROOTS[self.root]
        return name if self.quality == "maj" else f"{name}:{self.quality}"

    @property
    def pitch_classes(self) -> tuple[int, ...]:
        if self.root is None:
            return ()
        return tuple((self.root + i) % 12 for i in INTERVALS[self.quality])

    def simplified(self) -> Chord:
        if self.root is None:
            return self
        return Chord(self.root, SIMPLE[self.quality])


def chord_from_class(class_id: int) -> Chord:
    if class_id == N_CLASS:
        return Chord(None, "N")
    if class_id == X_CLASS:
        return Chord(None, "X")
    if not 0 <= class_id < X_CLASS:
        raise ValueError(f"class id out of range: {class_id}")
    return Chord(class_id // 14, QUALITIES[class_id % 14])


def class_from_chord(chord: Chord) -> int:
    if chord.root is None:
        return N_CLASS if chord.quality == "N" else X_CLASS
    return chord.root * 14 + QUALITIES.index(chord.quality)


def label_of_class(class_id: int) -> str:
    return chord_from_class(class_id).label


FLAT_ROOTS = ("C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B")
# keys spelled with flats: F Bb Eb Ab Db Gb major (minor keys use their relative major)
FLAT_MAJOR_TONICS = (5, 10, 3, 8, 1, 6)
# how musicians write each quality after the root
SUFFIX = {
    "maj": "", "min": "m", "dim": "dim", "aug": "aug", "min6": "m6", "maj6": "6", "min7": "m7",
    "minmaj7": "m(maj7)", "maj7": "maj7", "7": "7", "dim7": "dim7", "hdim7": "m7b5",
    "sus2": "sus2", "sus4": "sus4",
}  # fmt: skip


MAJOR_SCALE = (0, 2, 4, 5, 7, 9, 11)
MINOR_SCALE = (0, 2, 3, 5, 7, 8, 10)  # natural minor


def root_name(pc: int, tonic: int = 0, minor: bool = False) -> str:
    """How a lead sheet writes a chord root in a key (default C major).

    Scale notes follow the key (flats in F Bb Eb Ab Db Gb major and their relative minors).
    Outside the scale, major keys borrow from the parallel minor (b2 b3 b6 b7: Bb in C) except the
    raised 4th (F# in C); minor keys raise (3, #4, 6, 7: G# in A minor) except the b2 (Bb in A
    minor). Only the 12 names of ROOTS / FLAT_ROOTS are used (no E#, Cb, double accidentals).
    """
    offset = (pc - tonic) % 12
    if offset in (MINOR_SCALE if minor else MAJOR_SCALE):
        major_tonic = (tonic + 3) % 12 if minor else tonic
        flats = major_tonic in FLAT_MAJOR_TONICS
    else:
        flats = offset == 1 if minor else offset != 6
    return (FLAT_ROOTS if flats else ROOTS)[pc]


def display_name(label: str, key: tuple[int, bool] | None = None) -> str:
    """BTC label -> chord symbol in a key (tonic, minor), C major when unknown:
    "A#:min7" -> "Bbm7" (in C), "A#m7" (in B major); N -> "N.C."; X -> "?"."""
    if label == "N":
        return "N.C."
    if label == "X":
        return "?"
    root, _, quality = label.partition(":")
    tonic, minor = key or (0, False)
    return root_name(ROOTS.index(root), tonic, minor) + SUFFIX[quality or "maj"]


def web_tables() -> dict[str, Any]:
    """The tables the web app needs, as web/src/music/vocab.json (checked by tests/test_vocab.py)."""
    return {
        "roots": ROOTS,
        "flat_roots": FLAT_ROOTS,
        "qualities": QUALITIES,
        "intervals": INTERVALS,
        "simple": SIMPLE,
        "suffix": SUFFIX,
        "flat_major_tonics": FLAT_MAJOR_TONICS,
        # root_names[mode][tonic][pc]: how to write a chord root in that key
        "root_names": {
            mode: [[root_name(pc, t, mode == "minor") for pc in range(12)] for t in range(12)]
            for mode in ("major", "minor")
        },
    }


def web_tables_json() -> str:
    return json.dumps(web_tables(), indent=2) + "\n"


if __name__ == "__main__":  # regenerate: python -m music_helper_server.pipeline.vocab > ...
    print(web_tables_json(), end="")
