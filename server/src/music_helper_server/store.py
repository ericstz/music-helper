"""Song library in SQLite (stdlib sqlite3), plus the audio files under the data dir.

One connection per call (FastAPI runs sync endpoints in a thread pool; sqlite3 connections are not
shared across threads). Audio paths are stored relative to the data dir.
"""

import sqlite3
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from music_helper_server.pipeline.analysis import Analysis

SCHEMA = """
CREATE TABLE IF NOT EXISTS songs (
    id          TEXT PRIMARY KEY,           -- "yt-<videoId>" or a random id for uploads
    source      TEXT NOT NULL,              -- "youtube" | "file"
    source_ref  TEXT NOT NULL,              -- video URL or original file name
    title       TEXT NOT NULL,
    artist      TEXT NOT NULL DEFAULT '',
    thumbnail   TEXT,
    duration    REAL NOT NULL,
    audio_path  TEXT NOT NULL,              -- relative to the data dir
    analysis    TEXT NOT NULL,              -- Analysis JSON (pipeline/analysis.py)
    transpose   INTEGER NOT NULL DEFAULT 0, -- semitones, -11..11
    capo        INTEGER NOT NULL DEFAULT 0, -- fret, 0..11
    speed       REAL NOT NULL DEFAULT 1.0,  -- playback rate, 0.25..2
    simplify    INTEGER NOT NULL DEFAULT 0, -- 1: show the triad family (Analysis.chords_simple)
    created_at  REAL NOT NULL,
    updated_at  REAL NOT NULL
);
"""
# columns added after the first release: (name, definition) for ALTER TABLE on older databases
ADDED_COLUMNS = (
    ("speed", "REAL NOT NULL DEFAULT 1.0"),
    ("simplify", "INTEGER NOT NULL DEFAULT 0"),
)


@dataclass(frozen=True)
class Song:
    id: str
    source: str
    source_ref: str
    title: str
    artist: str
    thumbnail: str | None
    duration: float
    audio_path: str
    analysis: Analysis
    transpose: int
    capo: int
    speed: float
    simplify: bool
    created_at: float
    updated_at: float


class Store:
    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir
        data_dir.mkdir(parents=True, exist_ok=True)
        self.path = data_dir / "music_helper.sqlite3"
        with self._conn() as c:
            c.executescript(SCHEMA)
            have = {r["name"] for r in c.execute("PRAGMA table_info(songs)")}
            for name, definition in ADDED_COLUMNS:
                if name not in have:
                    c.execute(f"ALTER TABLE songs ADD COLUMN {name} {definition}")

    @contextmanager
    def _conn(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    @staticmethod
    def _song(row: sqlite3.Row) -> Song:
        d = dict(row)
        d["analysis"] = Analysis.model_validate_json(d["analysis"])
        d["simplify"] = bool(d["simplify"])
        return Song(**d)

    def add(
        self, *, id: str, source: str, source_ref: str, title: str, artist: str,
        thumbnail: str | None, audio_path: Path, analysis: Analysis,
    ) -> Song:  # fmt: skip
        now = time.time()
        rel = audio_path.resolve().relative_to(self.data_dir.resolve()).as_posix()
        with self._conn() as c:
            c.execute(
                "INSERT OR REPLACE INTO songs (id, source, source_ref, title, artist, thumbnail,"
                " duration, audio_path, analysis, created_at, updated_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (id, source, source_ref, title, artist, thumbnail, analysis.duration, rel,
                 analysis.model_dump_json(), now, now),
            )  # fmt: skip
        song = self.get(id)
        assert song is not None
        return song

    def get(self, song_id: str) -> Song | None:
        with self._conn() as c:
            row = c.execute("SELECT * FROM songs WHERE id = ?", (song_id,)).fetchone()
        return self._song(row) if row else None

    def count(self) -> int:
        with self._conn() as c:
            return int(c.execute("SELECT COUNT(*) FROM songs").fetchone()[0])

    def list(self) -> list[Song]:
        with self._conn() as c:
            rows = c.execute("SELECT * FROM songs ORDER BY created_at DESC").fetchall()
        return [self._song(r) for r in rows]

    def update(self, song_id: str, **fields: object) -> Song | None:
        allowed = {"title", "transpose", "capo", "speed", "simplify"}
        sets = {k: v for k, v in fields.items() if k in allowed and v is not None}
        if sets:
            cols = ", ".join(f"{k} = ?" for k in sets)
            with self._conn() as c:
                c.execute(
                    f"UPDATE songs SET {cols}, updated_at = ? WHERE id = ?",
                    (*sets.values(), time.time(), song_id),
                )
        return self.get(song_id)

    def delete(self, song_id: str) -> bool:
        song = self.get(song_id)
        if song is None:
            return False
        with self._conn() as c:
            c.execute("DELETE FROM songs WHERE id = ?", (song_id,))
        audio = self.audio_file(song)
        audio.unlink(missing_ok=True)
        if song.source == "youtube":  # the download cache keeps a metadata file next to the audio
            audio.with_suffix(".json").unlink(missing_ok=True)
        return True

    def audio_file(self, song: Song) -> Path:
        return self.data_dir / song.audio_path
