"""MIDI messages -> note / pedal events, and which notes are sounding (sustain pedal included)."""

from dataclasses import dataclass, field
from typing import Literal

SUSTAIN_CC = 64


@dataclass(frozen=True)
class NoteEvent:
    note: int  # MIDI note number, middle C = 60
    velocity: int
    on: bool


@dataclass(frozen=True)
class PedalEvent:
    on: bool


Event = NoteEvent | PedalEvent


def parse(status: int, data1: int, data2: int) -> Event | None:
    """A channel message -> event; None for everything else (clock, other controllers...)."""
    kind = status & 0xF0
    if kind == 0x90:
        return NoteEvent(data1, data2, on=data2 > 0)  # note on with velocity 0 = note off
    if kind == 0x80:
        return NoteEvent(data1, data2, on=False)
    if kind == 0xB0 and data1 == SUSTAIN_CC:
        return PedalEvent(on=data2 >= 64)
    return None


@dataclass
class Held:
    """Keys down and notes the sustain pedal keeps sounding."""

    down: set[int] = field(default_factory=set)
    sustained: set[int] = field(default_factory=set)
    pedal: bool = False

    def apply(self, event: Event) -> None:
        if isinstance(event, NoteEvent):
            if event.on:
                self.down.add(event.note)
                self.sustained.discard(event.note)
            else:
                self.down.discard(event.note)
                if self.pedal:
                    self.sustained.add(event.note)
        else:
            self.pedal = event.on
            if not event.on:
                self.sustained.clear()

    @property
    def sounding(self) -> list[int]:
        return sorted(self.down | self.sustained)

    def clear(self) -> None:
        self.down.clear()
        self.sustained.clear()
        self.pedal = False


KeyboardState = Literal["disabled", "disconnected", "connected", "busy", "error"]
