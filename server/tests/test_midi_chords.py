"""Chord naming from held notes (story E2): every quality x root x inversion, voicings, sustain."""

import pytest

from music_helper_server.midi.chords import PREFERENCE, label_of, name_chord
from music_helper_server.midi.events import Held, NoteEvent, PedalEvent
from music_helper_server.midi.hub import MidiHub
from music_helper_server.pipeline.vocab import INTERVALS, QUALITIES


def voicing(root: int, quality: str, inversion: int, base: int = 48) -> list[int]:
    """Close voicing, chord tone `inversion` in the bass (e.g. Am7 / 3rd inversion = G A C E)."""
    tones = [base + root + i for i in INTERVALS[quality]]
    return sorted(tones[inversion:] + [t + 12 for t in tones[:inversion]])


def readings_of(pcs: frozenset[int]) -> set[tuple[int, str]]:
    return {(r, q) for q in QUALITIES for r in range(12)
            if frozenset((r + i) % 12 for i in INTERVALS[q]) == pcs}  # fmt: skip


CASES = [(r, q, k) for q in QUALITIES for r in range(12) for k in range(len(INTERVALS[q]))]


def test_every_case_is_covered() -> None:
    assert len(QUALITIES) == 14 and set(PREFERENCE) == set(QUALITIES)
    assert len(CASES) == 12 * sum(len(INTERVALS[q]) for q in QUALITIES) == 600


@pytest.mark.parametrize("root,quality,inversion", CASES)
def test_every_quality_root_and_inversion(root: int, quality: str, inversion: int) -> None:
    notes = voicing(root, quality, inversion)
    got = name_chord(notes)
    assert got is not None
    pcs = frozenset(n % 12 for n in notes)
    bass = notes[0] % 12
    assert got["bass"] == bass
    readings = readings_of(pcs)
    assert (got["root"], got["quality"]) in readings  # names exactly these notes
    rooted = {r for r in readings if r[0] == bass}
    if rooted:  # a reading with its root in the bass always wins
        assert got["root"] == bass and not got["slash"]
    if len(readings) == 1:
        assert (got["root"], got["quality"]) == (root, quality)
        assert got["label"] == label_of(root, quality) and got["slash"] == (inversion != 0)


@pytest.mark.parametrize("root,quality,inversion", CASES[::7])  # a spread of cases
def test_held_with_the_sustain_pedal(root: int, quality: str, inversion: int) -> None:
    """Keys released while the pedal is down still name the chord; pedal up clears it."""
    notes = voicing(root, quality, inversion)
    h = Held()
    for n in notes:
        h.apply(NoteEvent(n, 90, True))
    h.apply(PedalEvent(True))
    for n in notes:
        h.apply(NoteEvent(n, 0, False))
    assert name_chord(h.sounding) == name_chord(notes)
    h.apply(PedalEvent(False))
    assert name_chord(h.sounding) is None


def test_ambiguous_sets_follow_the_bass_then_the_preference() -> None:
    def name(notes: list[int]) -> str:
        got = name_chord(notes)
        assert got is not None
        return str(got["label"]) + (f" / {got['bass']}" if got["slash"] else "")

    # C6 = Am7
    assert name([48, 52, 55, 57]) == "C:maj6"  # C E G A
    assert name([45, 48, 52, 55]) == "A:min7"  # A C E G
    assert name([52, 55, 57, 60]) == "A:min7 / 4"  # E bass: Am7/E (min7 before maj6)
    # Cm6 = Am7b5
    assert name([48, 51, 55, 57]) == "C:min6"
    assert name([45, 48, 51, 55]) == "A:hdim7"
    assert name([55, 57, 60, 63]) == "C:min6 / 7"  # G bass
    # Csus2 = Gsus4
    assert name([48, 50, 55]) == "C:sus2"
    assert name([43, 48, 50]) == "G:sus4"
    assert name([50, 55, 60]) == "G:sus4 / 2"  # D bass: sus4 before sus2
    # symmetric chords: the bass is the root
    assert name([51, 54, 57, 60]) == "D#:dim7"
    assert name([52, 56, 60]) == "E:aug"


def test_real_voicings() -> None:
    assert name_chord([36, 48, 52, 55, 60, 64])["label"] == "C"  # type: ignore[index]  # doubled, spread
    got = name_chord([43, 57, 60, 64])  # G in the bass, A C E above: Am7/G
    assert got is not None and (got["label"], got["bass"], got["slash"]) == ("A:min7", 7, True)
    assert name_chord([48, 52, 58])["label"] == "C:7"  # type: ignore[index]  # no fifth
    assert name_chord([48, 52, 59])["label"] == "C:maj7"  # type: ignore[index]
    assert name_chord([48, 51, 58])["label"] == "C:min7"  # type: ignore[index]


def test_not_a_chord() -> None:
    assert name_chord([]) is None
    assert name_chord([60]) is None
    assert name_chord([60, 64]) is None  # two pitch classes
    assert name_chord([60, 72, 84]) is None  # one pitch class
    assert name_chord([60, 61, 62]) is None  # cluster
    assert name_chord([48, 52, 55, 61]) is None  # C + Db: not in the vocabulary
    assert name_chord([48, 55, 58]) is None  # C G Bb: no third, not a no-fifth chord


def test_the_hub_names_what_is_held() -> None:
    hub = MidiHub(None, chord_namer=name_chord)
    seen: list[dict[str, object]] = []
    hub.subscribe(seen.append)
    for n in (57, 60, 64):
        hub.feed(0x90, n, 90)
    assert [m["chord"] and m["chord"]["label"] for m in seen] == [None, None, "A:min"]  # type: ignore[index]
    assert hub.snapshot()["chord"]["label"] == "A:min"
