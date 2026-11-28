"""The USB link to the tablet (story E4): `adb reverse` makes the tablet's localhost:8443 reach this
PC's server over the cable, so the app at https://localhost:8443 avoids Wi-Fi latency spikes
(measured: p95 21 ms over USB vs 45-66 ms over Wi-Fi).

The rule is lost when the tablet is unplugged or adb restarts: the monitor calls `ensure_reverse`
every few seconds. Everything here is optional: no adb, no tablet, or an unauthorized tablet just
means "Wi-Fi only".
"""

import os
import shutil
import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

Runner = Callable[[Sequence[str]], str]  # runs a command, returns stdout ("" on failure)


def find_adb(path: str | None = None) -> str | None:
    """adb on PATH, else the Android SDK's (Android Studio's default location on Windows)."""
    found = shutil.which("adb", path=path)
    if found:
        return found
    sdk = (
        Path(os.environ.get("LOCALAPPDATA", "")) / "Android" / "Sdk" / "platform-tools" / "adb.exe"
    )
    return str(sdk) if sdk.is_file() else None


def run(cmd: Sequence[str]) -> str:
    try:
        done = subprocess.run(
            list(cmd), capture_output=True, text=True, timeout=10, check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )  # fmt: skip
    except OSError, subprocess.TimeoutExpired:
        return ""
    return done.stdout if done.returncode == 0 else ""


@dataclass
class UsbLink:
    adb: bool  # adb found on this PC
    devices: list[str] = field(default_factory=list)  # authorized devices attached
    linked: list[str] = field(default_factory=list)  # devices with the reverse rule in place
    added: list[str] = field(default_factory=list)  # rules (re)created by this call


def devices(adb: str, runner: Runner = run) -> list[str]:
    """Serials of attached, authorized devices (`adb devices`: '<serial>\\tdevice')."""
    out = runner([adb, "devices"])
    return [
        parts[0]
        for line in out.splitlines()[1:]
        if len(parts := line.split()) == 2 and parts[1] == "device"
    ]


def ensure_reverse(port: int, adb: str | None, runner: Runner = run) -> UsbLink:
    """Make sure every attached tablet forwards its localhost:port to this PC."""
    if adb is None:
        return UsbLink(adb=False)
    link = UsbLink(adb=True, devices=devices(adb, runner))
    rule = f"tcp:{port}"
    for serial in link.devices:
        rules = runner([adb, "-s", serial, "reverse", "--list"])
        if any(line.split()[1:3] == [rule, rule] for line in rules.splitlines()):
            link.linked.append(serial)
            continue
        runner([adb, "-s", serial, "reverse", rule, rule])
        rules = runner([adb, "-s", serial, "reverse", "--list"])
        if any(line.split()[1:3] == [rule, rule] for line in rules.splitlines()):
            link.linked.append(serial)
            link.added.append(serial)
    return link
