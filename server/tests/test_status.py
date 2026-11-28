"""/api/status (the PC monitor's data) and the activity tracker behind it."""

from pathlib import Path

from fastapi.testclient import TestClient

from music_helper_server.activity import Activity, short_agent
from music_helper_server.app import create_app
from music_helper_server.config import Settings
from test_api import FakeAnalyzer, FakeDownloader, wait_done, write_song

TABLET_UA = (
    "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko)"
    " Chrome/142.0.0.0 Safari/537.36"
)


def test_status_counts_jobs_library_and_lan_clients(tmp_path: Path) -> None:
    app = create_app(
        Settings(data_dir=tmp_path), analyzer_factory=FakeAnalyzer, downloader=FakeDownloader()
    )
    pc = TestClient(app, base_url="http://127.0.0.1")
    tablet = TestClient(app, base_url="http://127.0.0.1", client=("192.168.50.137", 50123))

    st = pc.get("/api/status").json()
    assert st["songs"] == 0 and st["clients"] == [] and st["requests_per_minute"] == 0
    assert st["jobs"] == {"queued": 0, "running": 0, "done": 0, "failed": 0,
                          "last_seconds": None, "avg_seconds": None}  # fmt: skip
    assert st["url"].startswith("http") and st["url"].endswith(":8443/") and st["pid"] > 0

    tablet.get("/api/health", headers={"user-agent": TABLET_UA})
    audio = write_song(tmp_path / "in.wav")
    with audio.open("rb") as f:
        job = pc.post("/api/songs/upload", files={"file": ("song.wav", f, "audio/wav")}).json()[
            "job"
        ]
    wait_done(pc, job["id"])

    st = pc.get("/api/status").json()
    assert st["songs"] == 1 and st["data_mb"] >= 0
    assert st["jobs"]["done"] == 1 and st["jobs"]["failed"] == 0
    assert st["jobs"]["last_seconds"] is not None and st["jobs"]["last_seconds"] >= 0
    [client] = st["clients"]  # this PC (127.0.0.1) is not a client
    assert (client["ip"], client["agent"], client["connected"]) == (
        "192.168.50.137", "Chrome · Android", True,
    )  # fmt: skip
    assert st["requests_per_minute"] >= 3  # health + upload + job polls; /api/status not counted


def test_connected_means_seen_in_the_last_30_s() -> None:
    a = Activity()
    a.record("192.168.50.137", TABLET_UA, now=1000.0)
    a.record("127.0.0.1", "curl/8.0", now=1000.0)
    assert [c.ip for c in a.clients(now=1010.0)] == ["192.168.50.137"]  # curl here is this PC
    assert a.requests_per_minute(now=1010.0) == 2
    assert a.requests_per_minute(now=1061.0) == 0
    assert a.clients(now=1029.0)[0].last_seen == 1000.0
    assert a.clients(now=5000.0) == []  # forgotten after an hour


def test_short_agent() -> None:
    assert short_agent(TABLET_UA) == "Chrome · Android"
    win_edge = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/142.0 Safari/537.36 Edg/142.0"
    assert short_agent(win_edge) == "Edge · Windows"
    assert short_agent("curl/8.9.1") == "curl"
    assert short_agent("") == "unknown"


def test_shutdown_only_from_this_pc(tmp_path: Path) -> None:
    import threading

    stopped = threading.Event()
    app = create_app(Settings(data_dir=tmp_path), analyzer_factory=FakeAnalyzer,
                     downloader=FakeDownloader(), shutdown=stopped.set)  # fmt: skip
    tablet = TestClient(app, base_url="http://127.0.0.1", client=("192.168.50.137", 50123))
    assert tablet.post("/api/shutdown").status_code == 403
    assert not stopped.wait(0.5)
    pc = TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50124))
    assert pc.post("/api/shutdown").status_code == 202
    assert stopped.wait(2)


def test_tablet_over_usb_is_a_client(tmp_path: Path) -> None:
    """adb reverse: the tablet arrives on 127.0.0.1; its Android browser tells it from this PC."""
    app = create_app(Settings(data_dir=tmp_path), analyzer_factory=FakeAnalyzer,
                     downloader=FakeDownloader())  # fmt: skip
    usb = TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50200))
    usb.get("/api/health", headers={"user-agent": TABLET_UA})
    pc = TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50201))
    pc.get("/api/health", headers={"user-agent": "Mozilla/5.0 (Windows NT 10.0) Chrome/142.0"})
    clients = pc.get("/api/status").json()["clients"]
    assert [(c["ip"], c["agent"], c["link"]) for c in clients] == [
        ("127.0.0.1", "Chrome · Android", "usb")
    ]
