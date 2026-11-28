"""Plain-text chord sheet of an Analysis: one line per bar, one cell per beat.

     1.4s | Ebm7    Ab      .       .
     3.5s | Fm      Bbm     .       .

A chord is written at the start of every bar and where it changes, "." where it continues within
the bar. Beats before the first downbeat form a pickup bar.
"""

from music_helper_server.pipeline.analysis import Analysis
from music_helper_server.pipeline.vocab import display_name


def bars(a: Analysis) -> list[range]:
    """Beat index ranges of the bars, pickup first (if any)."""
    starts = sorted(set(a.downbeats))
    if not starts or starts[0] != 0:
        starts = [0, *starts]
    ends = [*starts[1:], len(a.beats)]
    return [range(s, e) for s, e in zip(starts, ends, strict=True) if e > s]


def chord_sheet(a: Analysis, simple: bool = False, max_bars: int | None = None) -> str:
    key = (a.key.tonic, a.key.mode == "minor") if a.key else None
    labels = a.chords_simple if simple else a.chords
    names = [display_name(lab, key) for lab in labels]
    width = max((len(n) for n in names), default=4) + 2
    lines = []
    for bar in bars(a)[:max_bars]:
        cells = []
        prev = None
        for i in bar:
            cells.append(names[i] if names[i] != prev else ".")
            prev = names[i]
        lines.append(
            f"{a.beats[bar.start]:7.1f}s | " + "".join(c.ljust(width) for c in cells).rstrip()
        )
    return "\n".join(lines)


def summary(a: Analysis) -> str:
    key = a.key.name if a.key else "unknown key"
    return f"{key}, {a.tempo_bpm:.1f} BPM, {a.beats_per_bar}/4, {len(a.beats)} beats, {a.duration:.0f} s"
