"""Chord names for held notes (story E2), in BTC's vocabulary (pipeline/vocab.py), with inversions.

Exact, unlike audio: the pitch classes of the notes sounding (sustain included) are matched
against the 12 roots x 14 qualities. The lowest note is the bass: a bass that is not the root makes
a slash chord (Am7/G). Some sets have two readings (C6 = Am7, Cm6 = Am7b5, Csus2 = Gsus4, and the
symmetric dim7 / aug); the reading whose root is in the bass wins, then PREFERENCE. A 4-note chord
may leave out its fifth (C E Bb = C7). Anything else, or fewer than 3 pitch classes, has no name.
"""

from functools import lru_cache
from typing import Any

from music_helper_server.pipeline.vocab import INTERVALS, ROOTS

# most common reading first (ties between readings of the same notes)
PREFERENCE = ("maj", "min", "7", "min7", "maj7", "sus4", "sus2", "maj6", "min6", "hdim7",
              "dim", "aug", "dim7", "minmaj7")  # fmt: skip

Reading = tuple[int, str]  # (root pitch class, quality)


def _mask(pcs: frozenset[int] | set[int]) -> int:
    return sum(1 << pc for pc in pcs)


@lru_cache(maxsize=1)
def _tables() -> tuple[dict[int, list[Reading]], dict[int, list[Reading]]]:
    """pitch-class mask -> readings; exact, and 4-note chords without their fifth."""
    exact: dict[int, list[Reading]] = {}
    no_fifth: dict[int, list[Reading]] = {}
    for quality in PREFERENCE:
        intervals = INTERVALS[quality]
        for root in range(12):
            pcs = {(root + i) % 12 for i in intervals}
            exact.setdefault(_mask(pcs), []).append((root, quality))
            if len(intervals) == 4 and 7 in intervals:
                no_fifth.setdefault(_mask(pcs - {(root + 7) % 12}), []).append((root, quality))
    return exact, no_fifth


def label_of(root: int, quality: str) -> str:
    return ROOTS[root] if quality == "maj" else f"{ROOTS[root]}:{quality}"


def name_chord(notes: list[int]) -> dict[str, Any] | None:
    """MIDI notes sounding -> {label, root, quality, bass, slash}; None when no chord matches.

    label is BTC's ("A:min7"); bass the pitch class of the lowest note; slash is True when the
    bass is not the root (Am7/G). The tablet spells the names (key-aware, web/src/music/chords.ts).
    """
    if not notes:
        return None
    pcs = frozenset(n % 12 for n in notes)
    if len(pcs) < 3:
        return None
    bass = min(notes) % 12
    exact, no_fifth = _tables()
    readings = exact.get(_mask(pcs)) or no_fifth.get(_mask(pcs))
    if not readings:
        return None
    root, quality = min(readings, key=lambda r: (r[0] != bass, PREFERENCE.index(r[1])))
    return {
        "label": label_of(root, quality),
        "root": root,
        "quality": quality,
        "bass": bass,
        "slash": bass != root,
    }
