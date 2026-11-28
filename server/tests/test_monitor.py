"""PC monitor logic (story A2), without a display."""

import socket
import struct
import sys
import time
import zlib
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from music_helper_server.monitor.core import (
    NO_VALUE,
    MonitorSettings,
    ServerProcess,
    base_url,
    derive_state,
    duration,
    fetch_status,
    fresh_path,
    metrics_view,
    request_shutdown,
    stop_server,
    tablet_view,
    web_build_note,
)
from music_helper_server.monitor.icon import ico_bytes, png_bytes, render

STATUS: dict[str, Any] = {
    "version": "0.1.0", "pid": 4242, "uptime_s": 4000.0, "url": "https://gill:8443/",
    "gpu": "NVIDIA GeForce RTX 5080", "gpu_mem_used_mb": 3174, "gpu_mem_total_mb": 16303,
    "jobs": {"queued": 1, "running": 1, "done": 12, "failed": 1, "last_seconds": 12.06,
             "avg_seconds": 14.24},
    "songs": 11, "data_mb": 2150.0, "requests_per_minute": 18,
    "clients": [
        {"ip": "192.168.50.137", "agent": "Chrome · Android", "seen_s_ago": 3.0,
         "connected": True, "requests": 40},
        {"ip": "192.168.50.20", "agent": "Edge · Windows", "seen_s_ago": 500.0,
         "connected": False, "requests": 2},
    ],
}  # fmt: skip


def state(**kw: object) -> str:
    args: dict[str, object] = dict(
        answering=False, own_alive=False, own_exit=None, stopping=False, starting_since=None,
        now=1000.0,
    )  # fmt: skip
    args.update(kw)
    return derive_state(**args)  # type: ignore[arg-type]


def test_state_machine() -> None:
    assert state() == "stopped"
    assert state(own_alive=True, starting_since=990.0) == "starting"
    assert state(own_alive=True, starting_since=800.0) == "error"  # alive, silent for 200 s
    assert state(answering=True) == "running"  # also a server started elsewhere
    assert state(answering=True, own_alive=True) == "running"
    assert state(own_exit=1) == "error"  # crashed
    assert state(own_exit=0) == "stopped"
    assert state(stopping=True, answering=True) == "stopping"
    assert state(stopping=True, own_alive=True) == "stopping"
    assert state(stopping=True) == "stopped"


def test_tablet_line() -> None:
    t = tablet_view(STATUS)
    assert (t.connected, t.title, t.detail) == (
        True,
        "Tablet connected · Wi-Fi",
        "Chrome · Android · 192.168.50.137",
    )
    usb = {**STATUS, "clients": [{**STATUS["clients"][0], "ip": "127.0.0.1", "link": "usb"}]}
    assert tablet_view(usb).title == "Tablet connected · USB cable"
    idle = {
        **STATUS,
        "clients": [{**STATUS["clients"][0], "connected": False, "seen_s_ago": 185.0}],
    }
    t = tablet_view(idle)
    assert (t.connected, t.title, t.detail) == (
        False,
        "Tablet idle",
        "last seen 3 min ago · Wi-Fi",
    )
    assert tablet_view({**STATUS, "clients": []}).title == "No tablet yet"
    assert tablet_view(None).detail == "the server is not running"


def test_metrics() -> None:
    assert dict(metrics_view(STATUS)) == {
        "Uptime": "1 h 06 min",
        "GPU": "RTX 5080 · 3.1 / 15.9 GB",
        "Analyses": "12 done · 1 failed · 1 running · 1 queued",
        "Analysis time": "avg 14.2 s · last 12.1 s",
        "Library": "11 songs · 2.1 GB",
        "Requests": "18 / min",
        "Keyboard": "–",  # noqa: RUF001 (no keyboard field: older server)
    }
    kb = {"state": "connected", "port": "JUNO-DS", "error": None}
    assert dict(metrics_view({**STATUS, "keyboard": kb}))["Keyboard"] == "JUNO-DS · connected"
    busy = {"state": "busy", "port": "JUNO-DS", "error": "MIDI port busy"}
    assert (
        dict(metrics_view({**STATUS, "keyboard": busy}))["Keyboard"] == "JUNO-DS · MIDI port busy"
    )
    assert all(v == NO_VALUE for _, v in metrics_view(None))
    assert (duration(5), duration(125), duration(3600 * 2 + 60)) == ("5 s", "2 min", "2 h 01 min")


def test_settings_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "monitor.json"
    assert MonitorSettings.load(path).autostart is True  # default: start the server
    MonitorSettings(autostart=False).save(path)
    assert MonitorSettings.load(path).autostart is False
    path.write_text("not json", encoding="utf-8")
    assert MonitorSettings.load(path).autostart is True


def _png_size_and_pixels(png: bytes) -> tuple[int, int, bytes]:
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    w, h = struct.unpack(">II", png[16:24])
    idat_len = struct.unpack(">I", png[33:37])[0]
    raw = zlib.decompress(png[41 : 41 + idat_len])
    return w, h, raw


def test_icon_png_and_ico() -> None:
    img = render(64)
    assert img.shape == (64, 64, 4)
    assert tuple(img[32, 6, :3]) == (0x3F, 0xB6, 0xA8)  # accent background
    assert img[0, 0, 3] == 0  # rounded corner: transparent
    assert tuple(img[45, 21, :3]) == (0x0F, 0x12, 0x17)  # a note head
    w, h, raw = _png_size_and_pixels(png_bytes(img))
    assert (w, h) == (64, 64) and len(raw) == 64 * (1 + 64 * 4)
    assert raw[1 + 32 * 4 * 0 : 1 + 4] != b""  # decodes
    ico = ico_bytes((16, 32))
    assert struct.unpack("<HHH", ico[:6]) == (0, 1, 2)
    size, offset = struct.unpack("<II", ico[6 + 8 : 6 + 16])
    assert ico[offset : offset + 8] == b"\x89PNG\r\n\x1a\n" and size > 0


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def test_kill_stops_the_whole_tree(tmp_path: Path) -> None:
    """Through the venv launcher too: nothing keeps running after kill()."""
    marker = tmp_path / "alive.txt"
    code = (
        "import time, pathlib\n"
        "while True:\n"
        f"    pathlib.Path(r'{marker}').write_text(str(time.time()))\n"
        "    time.sleep(0.1)"
    )
    p = ServerProcess(command=[sys.executable, "-c", code])
    p.start()
    end = time.time() + 20
    while not marker.exists() and time.time() < end:
        time.sleep(0.1)
    p.kill()
    time.sleep(1.0)
    before = marker.read_text()
    time.sleep(0.6)
    assert marker.read_text() == before  # nobody writes any more
    assert not p.alive()


def test_start_status_and_clean_stop(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A real server through ServerProcess: answers /api/status, stops via /api/shutdown."""
    port = _free_port()
    monkeypatch.setenv("MH_DATA_DIR", str(tmp_path))  # no certificates there: plain HTTP
    monkeypatch.setenv("MH_PORT", str(port))
    monkeypatch.setenv("MH_HOST", "127.0.0.1")  # no firewall prompt for a test port
    base = base_url(port, https=False)
    server = ServerProcess(command=[sys.executable, "-m", "music_helper_server.main"])
    server.start()
    try:
        status = None
        end = time.time() + 90
        while status is None and time.time() < end and server.alive():
            time.sleep(0.5)
            status = fetch_status(base)
        assert status is not None, "\n".join(server.log)
        # the pid is the interpreter's: on Windows the venv python.exe launcher is its parent
        assert status["songs"] == 0 and status["pid"] > 0
        assert any("Music Helper: http://" in line for line in server.log)

        assert request_shutdown(base)
        end = time.time() + 15
        while server.alive() and time.time() < end:
            time.sleep(0.2)
        assert not server.alive(), "\n".join(server.log)
        assert server.exit_code() == 0  # clean exit, not killed
        assert fetch_status(base, timeout=0.5) is None
    finally:
        server.kill()


def test_polling_stays_out_of_the_access_log() -> None:
    import logging

    from music_helper_server.main import QuietPolling

    def record(msg: str) -> logging.LogRecord:
        return logging.LogRecord("uvicorn.access", logging.INFO, "", 0, msg, None, None)

    f = QuietPolling()
    assert not f.filter(record('127.0.0.1:5 - "GET /api/status HTTP/1.1" 200'))
    assert not f.filter(record('192.168.50.137:5 - "GET /api/health HTTP/1.1" 200'))
    assert f.filter(record('192.168.50.137:5 - "GET /api/songs HTTP/1.1" 200'))


@pytest.mark.skipif(sys.platform != "win32", reason="Windows registry")
def test_fresh_path_reads_the_registry() -> None:
    import shutil

    path = fresh_path(r"C:\inherited")
    assert path.endswith(r"C:\inherited")  # the inherited PATH is kept, last
    assert shutil.which("ffmpeg", path=path) is not None  # winget's ffmpeg, even from a stale PATH
    assert len(path.split(";")) == len({p.lower() for p in path.split(";")})  # no duplicates


def test_maskable_icon_fills_the_square_and_keeps_the_notes_in_the_safe_zone() -> None:
    img = render(128, maskable=True)
    assert img[0, 0, 3] == 255 and tuple(img[0, 0, :3]) == (0x3F, 0xB6, 0xA8)  # full bleed
    ink = np.argwhere(np.all(img[..., :3] == (0x0F, 0x12, 0x17), axis=-1))
    assert len(ink) > 100  # the notes are drawn
    radius = np.hypot(ink[:, 0] + 0.5 - 64, ink[:, 1] + 0.5 - 64).max() / 128
    assert radius < 0.4  # Android's safe zone for maskable icons


def test_web_icons_match_the_manifest(tmp_path: Path) -> None:
    import json

    from music_helper_server.monitor.icon import WEB_ICONS, write_web_icons

    written = write_web_icons(tmp_path)
    assert [p.name for p in written] == [Path(n).name for n in WEB_ICONS]
    manifest = Path(__file__).resolve().parents[2] / "web" / "public" / "manifest.webmanifest"
    icons = json.loads(manifest.read_text(encoding="utf-8"))["icons"]
    for icon in icons:
        size, maskable = WEB_ICONS[icon["src"].lstrip("/")]
        assert icon["sizes"] == f"{size}x{size}"
        assert ("maskable" in icon.get("purpose", "")) == maskable


def test_stop_only_kills_the_process_it_was_given(tmp_path: Path) -> None:
    """Restart race: the old server exits, a new one starts on the same ServerProcess; the stop
    of the old one must not touch the new one."""
    marker = tmp_path / "new-alive.txt"
    sp = ServerProcess(command=[sys.executable, "-c", "import time; time.sleep(0.5)"])
    sp.start()
    old = sp.proc
    new_server = (
        "import time, pathlib\n"
        f"p = pathlib.Path(r'{marker}')\n"
        "while True:\n"
        "    p.write_text(str(time.time()))\n"
        "    time.sleep(0.1)"
    )
    sp.command = [sys.executable, "-c", new_server]
    assert old is not None
    old.wait(10)  # the old server exits (clean shutdown)
    sp.start()  # restart
    try:
        result = stop_server("http://127.0.0.1:9", old, None, sp.log, timeout=1.0,
                             shutdown=lambda base: True)  # fmt: skip
        assert result == "clean"
        time.sleep(1.5)
        assert sp.alive(), "the new server was killed"
    finally:
        sp.kill()


def test_stop_kills_a_server_that_ignores_shutdown() -> None:
    sp = ServerProcess(command=[sys.executable, "-c", "import time; time.sleep(60)"])
    sp.start()
    result = stop_server("http://127.0.0.1:9", sp.proc, None, sp.log, timeout=1.0,
                         shutdown=lambda base: False)  # fmt: skip
    assert result == "killed" and not sp.alive()
    assert "(no clean stop: killing the server)" in sp.log


NL = chr(10)
# `adb devices` output: one authorized tablet, one device that has not allowed USB debugging
DEVICES_OUTPUT = NL.join(
    ["List of devices attached", "R52W70HLCCM\tdevice", "emulator-5554\tunauthorized", ""]
)


def test_usb_link_sets_up_adb_reverse_once() -> None:
    from music_helper_server.monitor.core import usb_text
    from music_helper_server.monitor.usb import ensure_reverse

    rules: dict[str, list[str]] = {"R52W70HLCCM": []}
    created: list[str] = []

    def adb(cmd: Sequence[str]) -> str:
        args = list(cmd[1:])
        if args == ["devices"]:
            return DEVICES_OUTPUT
        serial = args[1]
        if args[2:] == ["reverse", "--list"]:
            return "".join(f"UsbFfs {r} {r}{NL}" for r in rules[serial])
        if args[2:] == ["reverse", "tcp:8443", "tcp:8443"]:
            rules[serial].append("tcp:8443")
            created.append(serial)
            return "8443" + NL
        return ""

    first = ensure_reverse(8443, "adb", adb)
    assert (first.devices, first.linked, first.added) == (["R52W70HLCCM"],) * 3
    second = ensure_reverse(8443, "adb", adb)  # already there: nothing re-created
    assert (second.linked, second.added, created) == (["R52W70HLCCM"], [], ["R52W70HLCCM"])
    assert "linked" in usb_text(second)
    assert usb_text(ensure_reverse(8443, None, adb)).startswith("USB cable: adb not found")
    nothing = ensure_reverse(8443, "adb", lambda cmd: "List of devices attached" + NL)
    assert "not plugged in" in usb_text(nothing)


def test_web_build_note(tmp_path: Path) -> None:
    import os

    web = tmp_path / "web"
    assert web_build_note(web) is None  # no source checkout
    (web / "src").mkdir(parents=True)
    (web / "package.json").write_text("{}")
    (web / "src" / "main.tsx").write_text("x")
    assert "not built" in (web_build_note(web) or "")
    (web / "dist").mkdir()
    built = web / "dist" / "index.html"
    built.write_text("<html>")
    os.utime(built, (time.time() + 10, time.time() + 10))
    assert web_build_note(web) is None
    os.utime(web / "src" / "main.tsx", (time.time() + 20, time.time() + 20))
    assert "older than its source" in (web_build_note(web) or "")
