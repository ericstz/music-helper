"""The keyboard connection: finds the JUNO's port, reconnects after an unplug, reports a busy port,
and fans note / pedal events out to listeners (the /ws/midi WebSocket).

A watcher thread checks the device list every `poll_s`; MIDI messages arrive on the backend's own
thread and are handled under a lock (the held-notes state is shared).
"""

import contextlib
import threading
import time
from collections.abc import Callable
from typing import Any, Protocol

from music_helper_server.midi.events import Held, KeyboardState, NoteEvent, parse
from music_helper_server.midi.winmm import MidiError, PortBusyError, ShortMessage

Message = dict[str, Any]
Listener = Callable[[Message], None]


class Port(Protocol):
    def close(self) -> None: ...


class Backend(Protocol):
    def input_names(self) -> list[str]: ...
    def open(self, index: int, on_message: ShortMessage) -> Port: ...


def pick_port(names: list[str], want: str) -> int | None:
    """The input whose name contains `want` (case-insensitive), preferring the playing port over
    control ports ("JUNO-DS" over "JUNO-DS DAW CTRL")."""
    matches = [i for i, n in enumerate(names) if want.lower() in n.lower()]
    plain = [i for i in matches if "ctrl" not in names[i].lower()]
    if plain:
        return plain[0]
    return matches[0] if matches else None


class MidiHub:
    def __init__(
        self,
        backend: Backend | None,
        want: str = "JUNO",
        poll_s: float = 2.0,
        chord_namer: Callable[[list[int]], Message | None] | None = None,
    ) -> None:
        self.backend = backend
        self.want = want
        self.poll_s = poll_s
        self.chord_namer = chord_namer
        self._lock = threading.Lock()
        self._listeners: list[Listener] = []
        self._held = Held()
        self._port: Port | None = None
        self._port_name: str | None = None
        self._state: KeyboardState = "disconnected" if backend else "disabled"
        self._error: str | None = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    # ------------------------------------------------------------- lifecycle

    def start(self) -> None:
        if self.backend is None or self._thread is not None:
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._watch, name="midi-watch", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
            self._thread = None
        self._close()

    def _watch(self) -> None:
        while not self._stop.is_set():
            self.check()
            self._stop.wait(self.poll_s)

    def check(self) -> None:
        """One look at the device list: open the port, or notice it is gone."""
        assert self.backend is not None
        try:
            names = self.backend.input_names()
        except MidiError as e:
            self._set_state("error", str(e))
            return
        if self._port is not None:
            if self._port_name in names:
                return
            self._close()  # unplugged
            self._set_state("disconnected")
        index = pick_port(names, self.want)
        if index is None:
            self._set_state("disconnected")
            return
        try:
            port = self.backend.open(index, self._on_message)
        except PortBusyError as e:
            self._set_state("busy", str(e), names[index])
            return
        except MidiError as e:
            self._set_state("error", str(e), names[index])
            return
        with self._lock:
            self._port, self._port_name = port, names[index]
            self._held.clear()
        self._set_state("connected", None, names[index])

    def _close(self) -> None:
        with self._lock:
            port, self._port = self._port, None
            self._held.clear()
        if port is not None:
            with contextlib.suppress(MidiError):
                port.close()

    # ---------------------------------------------------------------- events

    def _on_message(self, status: int, data1: int, data2: int, device_ms: int) -> None:
        event = parse(status, data1, data2)
        if event is None:
            return
        with self._lock:
            self._held.apply(event)
            held = self._held.sounding
        msg: Message = {"t": round(time.time() * 1000, 1), "device_ms": device_ms}
        if isinstance(event, NoteEvent):
            msg |= {"type": "note", "note": event.note, "velocity": event.velocity, "on": event.on}
        else:
            msg |= {"type": "pedal", "on": event.on}
        msg["held"] = held
        if self.chord_namer is not None:
            msg["chord"] = self.chord_namer(held)
        self._broadcast(msg)

    def feed(self, status: int, data1: int, data2: int, device_ms: int = 0) -> None:
        """Inject a raw MIDI message (tests, and replays)."""
        self._on_message(status, data1, data2, device_ms)

    # ------------------------------------------------------------- listeners

    def subscribe(self, listener: Listener) -> Callable[[], None]:
        with self._lock:
            self._listeners.append(listener)

        def unsubscribe() -> None:
            with self._lock:
                if listener in self._listeners:
                    self._listeners.remove(listener)

        return unsubscribe

    def _broadcast(self, msg: Message) -> None:
        with self._lock:
            listeners = list(self._listeners)
        for listener in listeners:
            listener(msg)

    def _set_state(
        self, state: KeyboardState, error: str | None = None, port: str | None = None
    ) -> None:
        with self._lock:
            changed = (state, error) != (self._state, self._error)
            self._state, self._error = state, error
            if port is not None:
                self._port_name = port
        if changed:
            self._broadcast(self.keyboard())

    # --------------------------------------------------------------- queries

    def keyboard(self) -> Message:
        """{type: keyboard, state, port, error}: also what /api/health reports."""
        with self._lock:
            return {
                "type": "keyboard",
                "state": self._state,
                "port": self._port_name if self._state in ("connected", "busy") else None,
                "error": self._error,
            }

    def snapshot(self) -> Message:
        """What a new WebSocket client gets first: keyboard state and the notes sounding now."""
        with self._lock:
            held = self._held.sounding
        snap = self.keyboard() | {"held": held}
        if self.chord_namer is not None:
            snap["chord"] = self.chord_namer(held)
        return snap
