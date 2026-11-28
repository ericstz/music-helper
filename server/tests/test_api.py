"""The tablet's API (stories C1 and C2). Fakes keep most tests offline and fast; one end-to-end
test runs the real models on an uploaded synthetic song."""

import json
import sys
import time
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf
from fastapi.testclient import TestClient

from music_helper_server.app import create_app
from music_helper_server.config import Settings, get_settings
from music_helper_server.pipeline.analysis import Analysis, KeyInfo
from music_helper_server.sources.youtube import (
    Download,
    Searcher,
    SearchHit,
    YouTubeError,
    hits_from,
)

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "reference"))
from test_songs import SONGS, render  # noqa: E402

LINK = "Listen to this https://youtu.be/dQw4w9WgXcQ?si=x"


def fake_analysis(duration: float) -> Analysis:
    return Analysis(
        duration=duration, tempo_bpm=96.0, beats_per_bar=4, beats=[1.0, 1.625, 2.25, 2.875],
        downbeats=[0], chords=["C", "C", "G:7", "G:7"], chords_simple=["C", "C", "G", "G"],
        segments=[], key=KeyInfo(tonic=0, mode="major", name="C major", spelling="sharp", confidence=0.9),
    )  # fmt: skip


class FakeAnalyzer:
    def analyze(
        self, wav: np.ndarray, timings: object = None, progress: Callable[[str], None] | None = None
    ) -> Analysis:
        if progress:
            progress("chords")
            progress("beats")
        return fake_analysis(len(wav) / 22050)


def write_song(path: Path, name: str = "v01_96") -> Path:
    wav, _ = render(SONGS[name])
    path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(path, wav, 22050)
    return path


class FakeDownloader:
    def __init__(self, delay: float = 0.0, error: str | None = None) -> None:
        self.calls = 0
        self.delay = delay
        self.error = error

    def __call__(
        self, url: str, cache: Path, progress: Callable[[float], None] | None = None
    ) -> Download:
        self.calls += 1
        if self.error:
            raise YouTubeError(self.error)
        for f in (0.5, 1.0):
            time.sleep(self.delay / 2)
            if progress:
                progress(f)
        audio = write_song(cache / "dQw4w9WgXcQ.wav")
        return Download(id="dQw4w9WgXcQ", title="Test Song", uploader="Tester", duration=18.0,
                        thumbnail="https://i.ytimg.com/x.jpg", url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
                        audio=audio, cached=False)  # fmt: skip


def make_client(
    tmp_path: Path, downloader: FakeDownloader | None = None, searcher: Searcher | None = None
) -> TestClient:
    app = create_app(
        Settings(data_dir=tmp_path),
        analyzer_factory=FakeAnalyzer,
        downloader=downloader or FakeDownloader(),
        searcher=searcher,
    )
    return TestClient(app, base_url="http://127.0.0.1")


def wait_done(client: TestClient, job_id: str, timeout: float = 60) -> dict[str, object]:
    end = time.time() + timeout
    while time.time() < end:
        job: dict[str, object] = client.get(f"/api/jobs/{job_id}").json()
        if job["state"] in ("done", "error"):
            return job
        time.sleep(0.05)
    raise AssertionError(f"job {job_id} not finished")


# ----------------------------------------------------------------------------- C1


def test_health(tmp_path: Path) -> None:
    body = make_client(tmp_path).get("/api/health").json()
    assert body["status"] == "ok" and body["pending_jobs"] == 0


def test_youtube_link_job_then_library_then_existing_song(tmp_path: Path) -> None:
    dl = FakeDownloader()
    c = make_client(tmp_path, dl)
    r = c.post("/api/songs", json={"url": LINK})
    assert r.status_code == 202
    job = wait_done(c, r.json()["job"]["id"])
    assert (
        job["state"] == "done"
        and job["song_id"] == "yt-dQw4w9WgXcQ"
        and job["title"] == "Test Song"
    )

    songs = c.get("/api/songs").json()
    assert [s["id"] for s in songs] == ["yt-dQw4w9WgXcQ"]
    assert songs[0]["key"] == "C major" and songs[0]["artist"] == "Tester"
    detail = c.get("/api/songs/yt-dQw4w9WgXcQ").json()
    assert detail["analysis"]["schema_version"] == 1 and detail["analysis"]["chords"][2] == "G:7"
    assert detail["audio_url"] == "/api/songs/yt-dQw4w9WgXcQ/audio" and detail["transpose"] == 0

    again = c.post("/api/songs", json={"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"})
    assert again.status_code == 200 and again.json()["song"]["id"] == "yt-dQw4w9WgXcQ"
    assert again.json()["job"] is None and dl.calls == 1


def test_same_link_in_flight_shares_one_job(tmp_path: Path) -> None:
    dl = FakeDownloader(delay=0.6)
    c = make_client(tmp_path, dl)
    a = c.post("/api/songs", json={"url": LINK}).json()["job"]["id"]
    b = c.post("/api/songs", json={"url": "https://youtu.be/dQw4w9WgXcQ"}).json()["job"]["id"]
    assert a == b
    wait_done(c, a)
    assert dl.calls == 1


def test_text_without_link_is_rejected(tmp_path: Path) -> None:
    r = make_client(tmp_path).post("/api/songs", json={"url": "no link here"})
    assert r.status_code == 422


def test_download_error_reaches_the_job(tmp_path: Path) -> None:
    c = make_client(tmp_path, FakeDownloader(error="This video is private."))
    job = wait_done(c, c.post("/api/songs", json={"url": LINK}).json()["job"]["id"])
    assert job["state"] == "error" and job["error"] == "This video is private."
    assert c.get("/api/songs").json() == []


def test_upload_file(tmp_path: Path) -> None:
    c = make_client(tmp_path)
    src = write_song(tmp_path / "in" / "My Song.wav")
    with src.open("rb") as f:
        r = c.post("/api/songs/upload", files={"file": ("My Song.wav", f, "audio/wav")})
    assert r.status_code == 202
    job = wait_done(c, r.json()["job"]["id"])
    song = c.get(f"/api/songs/{job['song_id']}").json()
    assert (
        song["source"] == "file"
        and song["title"] == "My Song"
        and song["source_ref"] == "My Song.wav"
    )


def test_progress_events_stream(tmp_path: Path) -> None:
    c = make_client(tmp_path, FakeDownloader(delay=0.4))
    job_id = c.post("/api/songs", json={"url": LINK}).json()["job"]["id"]
    states = []
    with c.stream("GET", f"/api/jobs/{job_id}/events") as r:
        assert r.headers["content-type"].startswith("text/event-stream")
        for line in r.iter_lines():
            if line.startswith("data: "):
                states.append(json.loads(line[6:])["state"])
    # the stream sends the latest state every 0.2 s at most, so instant stages (the fake
    # analyzer) may be merged; the end-to-end test sees the real stages
    assert states[-1] == "done"
    assert states.count("downloading") >= 2  # progress updates while downloading
    assert c.get("/api/jobs/nope/events").status_code == 404


# ----------------------------------------------------------------------------- C2


@pytest.fixture
def client_with_song(tmp_path: Path) -> tuple[TestClient, str]:
    c = make_client(tmp_path)
    job = wait_done(c, c.post("/api/songs", json={"url": LINK}).json()["job"]["id"])
    return c, str(job["song_id"])


def test_audio_supports_range_requests(client_with_song: tuple[TestClient, str]) -> None:
    c, sid = client_with_song
    full = c.get(f"/api/songs/{sid}/audio")
    assert full.status_code == 200 and full.headers["content-type"] == "audio/wav"
    part = c.get(f"/api/songs/{sid}/audio", headers={"Range": "bytes=100-199"})
    assert part.status_code == 206
    assert part.headers["content-range"] == f"bytes 100-199/{len(full.content)}"
    assert part.content == full.content[100:200]


def test_patch_settings(client_with_song: tuple[TestClient, str]) -> None:
    c, sid = client_with_song
    r = c.patch(f"/api/songs/{sid}", json={"transpose": -2, "capo": 3, "title": "Renamed"})
    assert r.status_code == 200
    d = c.get(f"/api/songs/{sid}").json()
    assert (d["transpose"], d["capo"], d["title"]) == (-2, 3, "Renamed")
    assert (d["speed"], d["simplify"]) == (1.0, False)  # defaults
    r = c.patch(f"/api/songs/{sid}", json={"speed": 0.75, "simplify": True})
    assert (r.json()["speed"], r.json()["simplify"], r.json()["capo"]) == (0.75, True, 3)
    r = c.patch(f"/api/songs/{sid}", json={"simplify": False})  # False is a value, not "unset"
    assert r.json()["simplify"] is False
    assert c.patch(f"/api/songs/{sid}", json={"transpose": 20}).status_code == 422
    assert c.patch(f"/api/songs/{sid}", json={"speed": 3}).status_code == 422
    assert c.patch("/api/songs/nope", json={"capo": 1}).status_code == 404


def test_delete_song_and_audio(client_with_song: tuple[TestClient, str], tmp_path: Path) -> None:
    c, sid = client_with_song
    audio = tmp_path / "youtube" / "dQw4w9WgXcQ.wav"
    assert audio.exists()
    assert c.delete(f"/api/songs/{sid}").status_code == 204
    assert c.get(f"/api/songs/{sid}").status_code == 404
    assert not audio.exists()
    assert c.delete(f"/api/songs/{sid}").status_code == 404


# ------------------------------------------------------------------ end to end

S = get_settings()


@pytest.mark.skipif(
    not (S.btc_weights.exists() and S.beat_this_checkpoint.exists()),
    reason="run scripts/fetch-models.ps1",
)
def test_end_to_end_upload_with_real_models(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path, models_dir=S.models_dir)
    c = TestClient(create_app(settings), base_url="http://127.0.0.1")
    src = write_song(tmp_path / "in" / "c-g-am-f.wav", "v01_96")
    with src.open("rb") as f:
        job_id = c.post(
            "/api/songs/upload", files={"file": ("c-g-am-f.wav", f, "audio/wav")}
        ).json()["job"]["id"]
    seen: list[str] = []
    with c.stream("GET", f"/api/jobs/{job_id}/events") as r:
        for line in r.iter_lines():
            if line.startswith("data: "):
                seen.append(json.loads(line[6:])["state"])
    assert seen[-1] == "done", seen
    assert "chords" in seen or "beats" in seen, seen  # real stages last long enough to be seen
    song = c.get(f"/api/songs/f-{job_id}").json()
    a = song["analysis"]
    assert song["key"] == "C major" and a["beats_per_bar"] == 4
    assert a["tempo_bpm"] == pytest.approx(96, abs=1)
    assert {"C", "G", "A:min", "F"} <= set(a["chords_simple"])


def test_serves_the_web_app_when_built(tmp_path: Path) -> None:
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<!doctype html><title>Music Helper</title>", encoding="utf-8")
    app = create_app(
        Settings(data_dir=tmp_path / "data", web_dist=dist), analyzer_factory=FakeAnalyzer
    )
    c = TestClient(app, base_url="http://127.0.0.1")
    assert "Music Helper" in c.get("/").text
    assert c.get("/api/health").json()["status"] == "ok"  # the API still wins over the mount
    # PWA files get the types browsers require
    (dist / "sw.js").write_text("self.addEventListener('fetch', () => {})", encoding="utf-8")
    (dist / "manifest.webmanifest").write_text(
        '{"name": "Music Helper", "short_name": "Music Helper"}', encoding="utf-8"
    )
    assert c.get("/sw.js").headers["content-type"].startswith("text/javascript")
    r = c.get("/manifest.webmanifest")  # through the USB cable (localhost / 127.0.0.1)
    assert r.headers["content-type"].startswith("application/manifest+json")
    assert r.json()["name"] == "Music Helper (USB)"
    assert r.headers["cache-control"] == "no-cache"
    assert c.get("/").headers["cache-control"] == "no-cache"
    (dist / "assets").mkdir()
    (dist / "assets" / "index-abc123.js").write_text("", encoding="utf-8")
    assert "immutable" in c.get("/assets/index-abc123.js").headers["cache-control"]
    lan = TestClient(app, base_url="https://gill:8443")
    assert lan.get("/manifest.webmanifest").json()["short_name"] == "Music Helper"


def test_share_target_redirects_to_the_web_app(tmp_path: Path) -> None:
    c = make_client(tmp_path)
    r = c.get(
        "/share",
        params={"title": "Song", "text": "Watch this https://youtu.be/dQw4w9WgXcQ"},
        follow_redirects=False,
    )
    assert r.status_code == 303
    assert r.headers["location"] == (
        "/#/share?title=Song&text=Watch+this+https%3A%2F%2Fyoutu.be%2FdQw4w9WgXcQ"
    )
    assert c.get("/share", follow_redirects=False).headers["location"] == "/#/share"


def hit(vid: str, title: str = "A song") -> SearchHit:
    return SearchHit(id=vid, title=title, channel="Someone", duration=200.0,
                     thumbnail=f"https://i.ytimg.com/vi/{vid}/mqdefault.jpg",
                     url=f"https://www.youtube.com/watch?v={vid}")  # fmt: skip


def test_search_marks_songs_already_in_the_library(tmp_path: Path) -> None:
    asked: list[tuple[str, int]] = []

    def searcher(q: str, limit: int) -> list[SearchHit]:
        asked.append((q, limit))
        return [hit("dQw4w9WgXcQ", "Test Song"), hit("YrLk4vdY28Q")]

    c = make_client(tmp_path, searcher=searcher)
    wait_done(c, c.post("/api/songs", json={"url": LINK}).json()["job"]["id"])
    r = c.get("/api/search", params={"q": "test song", "limit": 5})
    assert r.status_code == 200 and asked == [("test song", 5)]
    body = r.json()
    assert [(x["id"], x["in_library"]) for x in body] == [
        ("dQw4w9WgXcQ", True),
        ("YrLk4vdY28Q", False),
    ]
    assert body[1]["url"] == "https://www.youtube.com/watch?v=YrLk4vdY28Q"
    # the result's url goes straight to POST /api/songs: the known song opens
    again = c.post("/api/songs", json={"url": body[0]["url"]})
    assert again.status_code == 200 and again.json()["song"]["id"] == "yt-dQw4w9WgXcQ"


def test_search_errors(tmp_path: Path) -> None:
    def failing(q: str, limit: int) -> list[SearchHit]:
        raise YouTubeError("YouTube is rate-limiting downloads (HTTP 429). Try again later.")

    c = make_client(tmp_path, searcher=failing)
    r = c.get("/api/search", params={"q": "x"})
    assert r.status_code == 502 and "429" in r.json()["detail"]
    assert c.get("/api/search", params={"q": ""}).status_code == 422
    assert c.get("/api/search", params={"q": "x", "limit": 99}).status_code == 422


def test_hits_keep_videos_only() -> None:
    info = {
        "entries": [
            {"id": "YrLk4vdY28Q", "title": "Hallelujah", "channel": "Leonard Cohen",
             "duration": 440, "live_status": None},
            {"id": "UCabcdefghijklmnopqrstuv", "title": "A channel"},  # not a video id
            {"id": "aaaaaaaaaaa", "title": "Live now", "duration": None, "live_status": "is_live"},
            {"id": "bbbbbbbbbbb", "uploader": "Uploader only", "duration": 61.5},
        ]
    }  # fmt: skip
    hits = hits_from(info)
    assert [h.id for h in hits] == ["YrLk4vdY28Q", "bbbbbbbbbbb"]
    assert hits[0].channel == "Leonard Cohen" and hits[0].duration == 440.0
    assert hits[1].title == "bbbbbbbbbbb" and hits[1].channel == "Uploader only"
    assert hits[0].thumbnail == "https://i.ytimg.com/vi/YrLk4vdY28Q/mqdefault.jpg"
    assert hits_from(None) == [] and hits_from({"entries": None}) == []
