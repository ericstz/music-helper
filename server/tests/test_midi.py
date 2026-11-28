"""MIDI input (story E1): events, sustain, port choice, reconnects, busy port, /ws/midi."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from music_helper_server.app import create_app
from music_helper_server.config import Settings
from music_helper_server.midi.events import Event, Held, NoteEvent, PedalEvent, parse
from music_helper_server.midi.hub import Message, MidiHub, pick_port
from music_helper_server.midi.winmm import PortBusyError, ShortMessage
from test_api import FakeAnalyzer, FakeDownloader

NOTE_ON, NOTE_OFF, CC = 0x90, 0x80, 0xB0


def test_parse() -> None:
    assert parse(NOTE_ON, 60, 100) == NoteEvent(60, 100, on=True)
    assert parse(NOTE_ON | 3, 60, 0) == NoteEvent(60, 0, on=False)  # velocity 0 = off, any channel
    assert parse(NOTE_OFF, 60, 64) == NoteEvent(60, 64, on=False)
    assert parse(CC, 64, 127) == PedalEvent(on=True)
    assert parse(CC, 64, 0) == PedalEvent(on=False)
    assert parse(CC, 7, 100) is None  # volume
    assert parse(0xF8, 0, 0) is None  # clock


def test_sustain_keeps_released_notes_sounding() -> None:
    h = Held()
    events: list[Event] = [NoteEvent(60, 90, True), NoteEvent(64, 90, True), PedalEvent(True),
                           NoteEvent(60, 0, False), NoteEvent(67, 90, True)]  # fmt: skip
    for e in events:
        h.apply(e)
    assert h.sounding == [60, 64, 67]  # 60 released but sustained
    h.apply(NoteEvent(60, 80, True))  # struck again while sustained
    h.apply(NoteEvent(60, 0, False))
    assert h.sounding == [60, 64, 67]
    h.apply(PedalEvent(False))
    assert h.sounding == [64, 67]  # pedal up: only the keys still down
    h.apply(NoteEvent(64, 0, False))
    assert h.sounding == [67]


def test_pick_port_prefers_the_playing_port() -> None:
    names = ["Microsoft GS", "JUNO-DS DAW CTRL", "JUNO-DS"]
    assert pick_port(names, "JUNO") == 2
    assert pick_port(names, "juno-ds daw") == 1
    assert pick_port(["Other"], "JUNO") is None


class FakePort:
    def __init__(self, backend: FakeBackend) -> None:
        self.backend = backend
        self.closed = False

    def close(self) -> None:
        self.closed = True


class FakeBackend:
    def __init__(self, names: list[str]) -> None:
        self.names = names
        self.busy: set[str] = set()
        self.ports: list[FakePort] = []
        self.callback: ShortMessage | None = None

    def input_names(self) -> list[str]:
        return list(self.names)

    def open(self, index: int, on_message: ShortMessage) -> FakePort:
        if self.names[index] in self.busy:
            raise PortBusyError("MIDI port busy: another program has it open")
        self.callback = on_message
        port = FakePort(self)
        self.ports.append(port)
        return port


def test_connect_unplug_replug_and_busy() -> None:
    backend = FakeBackend(["JUNO-DS"])
    hub = MidiHub(backend)
    seen: list[Message] = []
    hub.subscribe(seen.append)

    hub.check()
    assert hub.keyboard() == {
        "type": "keyboard",
        "state": "connected",
        "port": "JUNO-DS",
        "error": None,
    }
    hub.feed(NOTE_ON, 60, 100)
    assert hub.snapshot()["held"] == [60]

    backend.names = []  # unplugged
    hub.check()
    assert hub.keyboard()["state"] == "disconnected" and backend.ports[0].closed
    assert hub.snapshot()["held"] == []  # nothing stays stuck

    backend.names = ["JUNO-DS"]  # plugged back
    hub.check()
    assert hub.keyboard()["state"] == "connected" and len(backend.ports) == 2

    hub.stop()
    backend.busy = {"JUNO-DS"}
    hub.check()
    kb = hub.keyboard()
    assert (kb["state"], kb["port"]) == ("busy", "JUNO-DS") and "busy" in kb["error"]
    states = [m["state"] for m in seen if m["type"] == "keyboard"]
    assert states == ["connected", "disconnected", "connected", "busy"]


def test_events_carry_the_held_notes_and_timestamps() -> None:
    hub = MidiHub(FakeBackend(["JUNO-DS"]))
    seen: list[Message] = []
    hub.subscribe(seen.append)
    hub.check()
    hub.feed(NOTE_ON, 57, 80, device_ms=1000)
    hub.feed(CC, 64, 127, device_ms=1010)
    hub.feed(NOTE_OFF, 57, 0, device_ms=1200)
    notes = [m for m in seen if m["type"] in ("note", "pedal")]
    assert [(m["type"], m.get("note"), m["on"], m["held"]) for m in notes] == [
        ("note", 57, True, [57]),
        ("pedal", None, True, [57]),
        ("note", 57, False, [57]),  # sustained
    ]
    assert notes[0]["device_ms"] == 1000 and notes[0]["t"] > 0


def test_no_backend_means_disabled() -> None:
    hub = MidiHub(None)
    hub.start()  # nothing to watch
    assert hub.keyboard()["state"] == "disabled"


@pytest.fixture
def app_with_keyboard(tmp_path: Path) -> tuple[TestClient, MidiHub]:
    hub = MidiHub(FakeBackend(["JUNO-DS"]), poll_s=0.05)
    app = create_app(Settings(data_dir=tmp_path), analyzer_factory=FakeAnalyzer,
                     downloader=FakeDownloader(), midi=hub)  # fmt: skip
    return TestClient(app, base_url="http://127.0.0.1"), hub


def test_ws_midi_streams_events(app_with_keyboard: tuple[TestClient, MidiHub]) -> None:
    client, hub = app_with_keyboard
    with client:  # runs the lifespan: the hub starts watching
        for _ in range(100):
            if hub.keyboard()["state"] == "connected":
                break
            import time

            time.sleep(0.02)
        assert client.get("/api/health").json()["keyboard"]["state"] == "connected"
        with client.websocket_connect("/ws/midi") as ws:
            first = ws.receive_json()
            assert (first["type"], first["state"], first["held"]) == ("keyboard", "connected", [])
            hub.feed(NOTE_ON, 64, 90)
            msg = ws.receive_json()
            assert (msg["type"], msg["note"], msg["on"], msg["held"]) == ("note", 64, True, [64])
            ws.send_json({"type": "ping", "t0": 1234.5})
            pong = ws.receive_json()
            assert pong["type"] == "pong" and pong["t0"] == 1234.5 and pong["t"] >= msg["t"]
        assert client.get("/api/status").json()["keyboard"]["port"] == "JUNO-DS"
    assert hub.keyboard()["state"] == "connected"  # stop() keeps the last state; the port is closed
