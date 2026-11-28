"""Windows MIDI input through winmm.dll (ctypes): what python-rtmidi uses on Windows, without
needing a C++ compiler (python-rtmidi has no wheel for Python 3.14 yet).

Classic Windows MIDI ports are single-client: opening one that another program holds fails with
MMSYSERR_ALLOCATED, reported as PortBusyError.
"""

import ctypes
import sys
import threading
from collections.abc import Callable
from ctypes import wintypes

MMSYSERR_NOERROR = 0
MMSYSERR_ALLOCATED = 4
CALLBACK_FUNCTION = 0x30000
MIM_DATA = 0x3C3

# (status, data1, data2, device time in ms since the port was started)
ShortMessage = Callable[[int, int, int, int], None]


class MidiError(Exception):
    pass


class PortBusyError(MidiError):
    """Another program (a DAW, Roland's editor) has the port open."""


class _MIDIINCAPSW(ctypes.Structure):
    _fields_ = [
        ("wMid", wintypes.WORD),
        ("wPid", wintypes.WORD),
        ("vDriverVersion", wintypes.UINT),
        ("szPname", wintypes.WCHAR * 32),
        ("dwSupport", wintypes.DWORD),
    ]


_PROC = ctypes.WINFUNCTYPE(
    None, wintypes.HANDLE, wintypes.UINT, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_size_t
)


def _winmm() -> ctypes.WinDLL:  # type: ignore[name-defined, unused-ignore]
    if sys.platform != "win32":
        raise MidiError("MIDI input needs Windows")
    return ctypes.WinDLL("winmm")


class WinMMPort:
    """One open MIDI input port. The callback runs on a winmm thread: keep it short."""

    def __init__(self, index: int, on_message: ShortMessage) -> None:
        self._dll = _winmm()
        self._handle = wintypes.HANDLE()
        self._lock = threading.Lock()

        def proc(_h: int, msg: int, _inst: int, param1: int, param2: int) -> None:
            if msg == MIM_DATA:
                on_message(param1 & 0xFF, (param1 >> 8) & 0x7F, (param1 >> 16) & 0x7F, param2)

        self._proc = _PROC(proc)  # keep a reference: winmm calls it until close()
        result = self._dll.midiInOpen(
            ctypes.byref(self._handle), index, self._proc, 0, CALLBACK_FUNCTION
        )
        if result == MMSYSERR_ALLOCATED:
            raise PortBusyError("MIDI port busy: another program has it open")
        if result != MMSYSERR_NOERROR:
            raise MidiError(f"midiInOpen failed (MMRESULT {result})")
        self._dll.midiInStart(self._handle)

    def close(self) -> None:
        with self._lock:
            if self._handle:
                self._dll.midiInStop(self._handle)
                self._dll.midiInReset(self._handle)
                self._dll.midiInClose(self._handle)  # fails harmlessly once unplugged
                self._handle = wintypes.HANDLE()


class WinMMBackend:
    def input_names(self) -> list[str]:
        dll = _winmm()
        names = []
        for i in range(dll.midiInGetNumDevs()):
            caps = _MIDIINCAPSW()
            ok = dll.midiInGetDevCapsW(i, ctypes.byref(caps), ctypes.sizeof(caps)) == 0
            names.append(caps.szPname if ok else "")
        return names

    def open(self, index: int, on_message: ShortMessage) -> WinMMPort:
        return WinMMPort(index, on_message)
