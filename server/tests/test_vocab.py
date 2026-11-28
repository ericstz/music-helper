"""The web app's copy of the chord vocabulary (web/src/music/vocab.json) matches the server's."""

import json
from pathlib import Path

from music_helper_server.pipeline.vocab import root_name, web_tables, web_tables_json

WEB_VOCAB = Path(__file__).resolve().parents[2] / "web" / "src" / "music" / "vocab.json"


def test_web_vocab_matches_the_server() -> None:
    regen = "uv run --directory server python -m music_helper_server.pipeline.vocab"
    assert WEB_VOCAB.exists(), f"missing {WEB_VOCAB}: {regen} > web/src/music/vocab.json"
    assert json.loads(WEB_VOCAB.read_text(encoding="utf-8")) == json.loads(
        json.dumps(web_tables())
    ), f"stale {WEB_VOCAB}: {regen} > web/src/music/vocab.json"
    assert WEB_VOCAB.read_text(encoding="utf-8") == web_tables_json()


def test_root_names_follow_the_key() -> None:
    def names(tonic: int, minor: bool, pcs: list[int]) -> list[str]:
        return [root_name(pc, tonic, minor) for pc in pcs]

    # C major: borrowed chords are flat (Db Eb Ab Bb), the raised 4th is sharp
    assert names(0, False, [1, 3, 6, 8, 10]) == ["Db", "Eb", "F#", "Ab", "Bb"]
    # G and D major: scale sharps, borrowed bVII / bVI flat
    assert names(7, False, [6, 5, 3]) == ["F#", "F", "Eb"]
    assert names(2, False, [1, 6, 0, 10, 8]) == ["C#", "F#", "C", "Bb", "G#"]
    # E and B major keep their sharps
    assert names(4, False, [8, 1, 3, 6]) == ["G#", "C#", "D#", "F#"]
    assert names(11, False, [10, 3, 8, 1, 6]) == ["A#", "D#", "G#", "C#", "F#"]
    # flat keys
    assert names(5, False, [10, 1, 3, 11]) == ["Bb", "Db", "Eb", "B"]
    assert names(8, False, [1, 3, 10, 6]) == ["Db", "Eb", "Bb", "Gb"]
    # A minor: leading tone G#, picardy C#, dorian F#, Neapolitan Bb
    assert names(9, True, [8, 1, 6, 10, 0]) == ["G#", "C#", "F#", "Bb", "C"]
    # D minor (flat key) and E minor (sharp key)
    assert names(2, True, [10, 1, 3, 6]) == ["Bb", "C#", "Eb", "F#"]
    assert names(4, True, [6, 3, 1, 0]) == ["F#", "D#", "C#", "C"]
    # C minor
    assert names(0, True, [3, 8, 10, 11, 1]) == ["Eb", "Ab", "Bb", "B", "Db"]


def test_root_names_are_naturals_when_possible() -> None:
    naturals = {0: "C", 2: "D", 4: "E", 5: "F", 7: "G", 9: "A", 11: "B"}
    for tonic in range(12):
        for minor in (False, True):
            for pc, name in naturals.items():
                assert root_name(pc, tonic, minor) == name
