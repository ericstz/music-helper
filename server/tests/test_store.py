"""Store schema migration: a database from before D3 gains the new settings columns."""

import sqlite3
from pathlib import Path

from music_helper_server.store import Store

OLD_SCHEMA = """
CREATE TABLE songs (
    id TEXT PRIMARY KEY, source TEXT NOT NULL, source_ref TEXT NOT NULL, title TEXT NOT NULL,
    artist TEXT NOT NULL DEFAULT '', thumbnail TEXT, duration REAL NOT NULL,
    audio_path TEXT NOT NULL, analysis TEXT NOT NULL,
    transpose INTEGER NOT NULL DEFAULT 0, capo INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL, updated_at REAL NOT NULL
);
"""
ANALYSIS = (
    '{"schema_version": 1, "duration": 2.0, "tempo_bpm": 120.0, "beats_per_bar": 4, "key": null,'
    ' "beats": [0.0, 0.5], "downbeats": [0], "chords": ["C", "G:7"], "chords_simple": ["C", "G"],'
    ' "segments": [], "models": {}}'
)


def test_old_database_gains_speed_and_simplify(tmp_path: Path) -> None:
    db = sqlite3.connect(tmp_path / "music_helper.sqlite3")
    db.executescript(OLD_SCHEMA)
    db.execute(
        "INSERT INTO songs VALUES ('s1', 'file', 'a.wav', 'Old song', '', NULL, 2.0, 'a.wav', ?,"
        " 2, 1, 0, 0)",
        (ANALYSIS,),
    )
    db.commit()
    db.close()

    store = Store(tmp_path)
    song = store.get("s1")
    assert song is not None
    assert (song.title, song.transpose, song.capo, song.speed, song.simplify) == (
        "Old song", 2, 1, 1.0, False,
    )  # fmt: skip
    updated = store.update("s1", speed=0.8, simplify=True)
    assert updated is not None and (updated.speed, updated.simplify) == (0.8, True)
    Store(tmp_path)  # opening again does not try to add the columns twice
