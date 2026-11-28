"""`mh analyze`, the YouTube source and the chord sheet (story B6)."""

import json
import os
import sys
from pathlib import Path

import pytest
import soundfile as sf
from yt_dlp.utils import DownloadError

from music_helper_server.cli import main
from music_helper_server.config import get_settings
from music_helper_server.pipeline.analysis import Analysis, KeyInfo
from music_helper_server.pipeline.vocab import display_name
from music_helper_server.sheet import bars, chord_sheet
from music_helper_server.sources.youtube import _friendly, download_audio, search, video_id

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "reference"))
from test_songs import SONGS, render  # noqa: E402

S = get_settings()
needs_models = pytest.mark.skipif(
    not (S.btc_weights.exists() and S.beat_this_checkpoint.exists()),
    reason="run scripts/fetch-models.ps1",
)


@pytest.mark.parametrize(
    ("text", "vid"),
    [
        ("https://www.youtube.com/watch?v=dQw4w9WgXcQ", "dQw4w9WgXcQ"),
        ("https://www.youtube.com/watch?feature=share&v=dQw4w9WgXcQ&t=42", "dQw4w9WgXcQ"),
        ("Check this out https://youtu.be/dQw4w9WgXcQ?si=abc", "dQw4w9WgXcQ"),
        ("https://music.youtube.com/watch?v=dQw4w9WgXcQ&list=x", "dQw4w9WgXcQ"),
        ("https://www.youtube.com/shorts/dQw4w9WgXcQ", "dQw4w9WgXcQ"),
        ("https://example.com/watch?v=dQw4w9WgXcQ", None),
        ("C:/music/song.mp3", None),
    ],
)
def test_video_id(text: str, vid: str | None) -> None:
    assert video_id(text) == vid


def test_friendly_errors() -> None:
    e = DownloadError("ERROR: [youtube] xxxxxxxxxxx: This video is unavailable")
    assert _friendly(e).startswith("This video is unavailable")
    e = DownloadError("ERROR: [youtube] x: Sign in to confirm your age")
    assert "age-restricted" in _friendly(e)
    assert _friendly(DownloadError("ERROR: something new")).endswith("something new")


def test_display_names() -> None:
    assert display_name("A#:min7") == "Bbm7"  # C major when the key is unknown
    assert display_name("A#:min7", (11, False)) == "A#m7"  # B major: A# is in the scale
    assert display_name("A#:min7", (10, False)) == "Bbm7"
    assert display_name("G") == "G"
    assert display_name("B:hdim7") == "Bm7b5"
    assert display_name("N") == "N.C."


def test_chord_sheet_bars_and_pickup() -> None:
    a = Analysis(
        duration=5, tempo_bpm=120, beats_per_bar=4, beats=[0.0, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0],
        downbeats=[1, 5], chords=["N", "A#", "A#", "A#", "D#:7", "D#:7", "D#:7"],
        chords_simple=["N", "A#", "A#", "A#", "D#", "D#", "D#"], segments=[],
        key=KeyInfo(tonic=10, mode="major", name="Bb major", spelling="flat", confidence=0.9),
    )  # fmt: skip
    assert [list(b) for b in bars(a)] == [[0], [1, 2, 3, 4], [5, 6]]
    lines = chord_sheet(a).splitlines()
    assert lines[1].split("|")[1].split() == ["Bb", ".", ".", "Eb7"]
    assert lines[2].split("|")[1].split() == ["Eb7", "."]  # chord repeated at the bar start
    assert chord_sheet(a, simple=True).splitlines()[1].split("|")[1].split()[-1] == "Eb"


@needs_models
def test_analyze_local_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    wav, _ = render(SONGS["v01_96"])
    audio = tmp_path / "song.wav"
    sf.write(audio, wav, 22050)
    out = tmp_path / "song.json"
    assert main(["analyze", str(audio), "--out", str(out), "--bars", "4", "--device", "cpu"]) == 0
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert doc["schema_version"] == 1 and doc["key"]["name"] == "C major"
    printed = capsys.readouterr().out
    assert "C major, 96" in printed and "timing: decode" in printed
    assert " C " in printed or "| C" in printed


def test_analyze_rejects_unknown_source(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["analyze", "definitely-not-a-file.mp3"]) == 2
    assert "not a YouTube link or an existing file" in capsys.readouterr().err


@pytest.mark.network
@pytest.mark.skipif(os.environ.get("MH_NETWORK_TESTS") != "1", reason="set MH_NETWORK_TESTS=1")
def test_youtube_download_and_cache(tmp_path: Path) -> None:
    first = download_audio("https://youtu.be/dQw4w9WgXcQ", tmp_path)
    assert first.audio.exists() and not first.cached and first.duration > 200
    second = download_audio("https://www.youtube.com/watch?v=dQw4w9WgXcQ", tmp_path)
    assert second.cached and second.audio == first.audio and second.title == first.title


@pytest.mark.network
@pytest.mark.skipif(os.environ.get("MH_NETWORK_TESTS") != "1", reason="set MH_NETWORK_TESTS=1")
def test_youtube_search() -> None:
    hits = search("leonard cohen hallelujah", 5)
    assert 1 <= len(hits) <= 5
    assert any("hallelujah" in h.title.lower() for h in hits)
    assert all(len(h.id) == 11 and h.duration > 0 for h in hits)
