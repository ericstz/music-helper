"""PC monitor logic, without a display: the server process, status polling, what to show.

Stdlib only (no torch): the window opens instantly. The window (window.py) calls these from its
Tk loop; tests drive them directly.
"""

import json
import os
import ssl
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

if TYPE_CHECKING:
    from music_helper_server.monitor.usb import UsbLink

State = Literal["stopped", "starting", "running", "stopping", "error"]
NO_VALUE = "–"  # noqa: RUF001 (en dash: a metric while the server is down)
START_TIMEOUT_S = 120.0  # first start loads CUDA; the models load on the first analysis
STOP_TIMEOUT_S = 8.0
LOG_LINES = 200

# the server's own certificate on 127.0.0.1: nothing to verify, nothing leaves this PC
_LOOPBACK_TLS = ssl._create_unverified_context()


def base_url(port: int, https: bool) -> str:
    return f"{'https' if https else 'http'}://127.0.0.1:{port}"  # never localhost (IPv6 hang)


def fetch_status(base: str, timeout: float = 1.5) -> dict[str, Any] | None:
    """/api/status, or None when nothing answers."""
    try:
        with urllib.request.urlopen(
            f"{base}/api/status", timeout=timeout, context=_LOOPBACK_TLS
        ) as r:
            data: dict[str, Any] = json.load(r)
            return data
    except OSError, ValueError:
        return None


def request_shutdown(base: str, timeout: float = 2.0) -> bool:
    req = urllib.request.Request(f"{base}/api/shutdown", method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_LOOPBACK_TLS) as r:
            return bool(r.status == 202)
    except OSError, urllib.error.HTTPError:
        return False


def fresh_path(current: str | None = None) -> str:
    """PATH as set now in the registry (machine + user), then the inherited one.

    Started from a desktop shortcut, the monitor inherits Explorer's environment, which can predate
    tools installed since login (winget's ffmpeg and deno): the server would not find them.
    """
    current = os.environ.get("PATH", "") if current is None else current
    if sys.platform != "win32":
        return current
    import winreg

    parts: list[str] = []
    for hive, key in (
        (
            winreg.HKEY_LOCAL_MACHINE,
            r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment",
        ),
        (winreg.HKEY_CURRENT_USER, "Environment"),
    ):
        try:
            with winreg.OpenKey(hive, key) as k:
                value, _ = winreg.QueryValueEx(k, "Path")
        except OSError:
            continue
        parts += [os.path.expandvars(p) for p in str(value).split(";") if p]
    parts += [p for p in current.split(";") if p]
    unique: dict[str, str] = {}
    for p in parts:
        unique.setdefault(p.lower(), p)  # first occurrence wins
    return ";".join(unique.values())


def server_command() -> list[str]:
    """The server in this environment, with python.exe (pythonw runs the monitor itself)."""
    exe = Path(sys.executable)
    console = exe.with_name("python.exe") if exe.name.lower() == "pythonw.exe" else exe
    return [str(console if console.exists() else exe), "-m", "music_helper_server.main"]


@dataclass
class ServerProcess:
    """The server as a child of the monitor; its output goes to `log`."""

    command: list[str] = field(default_factory=server_command)
    cwd: Path | None = None
    log: deque[str] = field(default_factory=lambda: deque(maxlen=LOG_LINES))
    proc: subprocess.Popen[str] | None = None
    started_at: float | None = None

    def start(self) -> None:
        if self.alive():
            return
        env = {
            **os.environ,
            "PATH": fresh_path(),
            "PYTHONUNBUFFERED": "1",
            "PYTHONIOENCODING": "utf-8",
        }
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        self.log.append(f"$ {' '.join(self.command)}")
        self.proc = subprocess.Popen(
            self.command, cwd=self.cwd, env=env, creationflags=flags, text=True,
            encoding="utf-8", errors="replace", stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
        )  # fmt: skip
        self.started_at = time.time()
        threading.Thread(target=self._read, args=(self.proc,), daemon=True).start()

    def _read(self, proc: subprocess.Popen[str]) -> None:
        assert proc.stdout is not None
        for line in proc.stdout:
            self.log.append(line.rstrip())
        self.log.append(f"(server exited, code {proc.wait()})")

    def alive(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def exit_code(self) -> int | None:
        return None if self.proc is None else self.proc.poll()

    def kill(self) -> None:
        if self.proc is not None:
            kill_tree(self.proc)


def kill_tree(proc: subprocess.Popen[str]) -> None:
    """Force-stop, with children: a venv's python.exe on Windows is a launcher that runs the
    real interpreter as a child, so killing only `proc` would leave the server running."""
    if proc.poll() is None:
        if sys.platform == "win32":
            kill_pid(proc.pid)
        proc.kill()


def stop_server(
    base: str,
    proc: subprocess.Popen[str] | None,
    external_pid: int | None,
    log: deque[str],
    timeout: float = STOP_TIMEOUT_S,
    shutdown: Callable[[str], bool] = request_shutdown,
) -> Literal["clean", "killed"]:
    """Stop ONE server: ask it to shut down, then kill that very process if it does not.

    `proc` is the process to stop (captured when Stop was pressed: a Restart may start a new one
    meanwhile, which must survive); `external_pid` is for a server started outside the monitor.
    """
    shutdown(base)
    end = time.time() + timeout
    while time.time() < end:
        if proc is not None:
            if proc.poll() is not None:
                return "clean"
        elif fetch_status(base, timeout=0.5) is None:
            return "clean"
        time.sleep(0.3)
    log.append("(no clean stop: killing the server)")
    if proc is not None:
        kill_tree(proc)
    elif external_pid:
        kill_pid(external_pid)
    return "killed"


def kill_pid(pid: int) -> None:
    """Last resort for a server this monitor did not start."""
    subprocess.run(
        ["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=False,
    )  # fmt: skip


def derive_state(
    *, answering: bool, own_alive: bool, own_exit: int | None, stopping: bool,
    starting_since: float | None, now: float,
) -> State:  # fmt: skip
    """What the status dot shows."""
    if stopping:
        return "stopping" if (answering or own_alive) else "stopped"
    if answering:
        return "running"
    if own_alive:
        if starting_since is not None and now - starting_since > START_TIMEOUT_S:
            return "error"  # running but not answering
        return "starting"
    if own_exit not in (None, 0):
        return "error"
    return "stopped"


# ------------------------------------------------------------------------ display


def duration(seconds: float) -> str:
    s = int(seconds)
    if s < 60:
        return f"{s} s"
    if s < 3600:
        return f"{s // 60} min"
    return f"{s // 3600} h {s % 3600 // 60:02d} min"


@dataclass(frozen=True)
class Tablet:
    connected: bool
    title: str
    detail: str


def _link(client: dict[str, Any]) -> str:
    return "USB cable" if client.get("link") == "usb" else "Wi-Fi"


def usb_text(link: UsbLink | None) -> str:
    """The USB cable line (story E4)."""
    if link is None:
        return "USB cable: checking…"
    if not link.adb:
        return "USB cable: adb not found (Android SDK platform-tools)"
    if not link.devices:
        return "USB cable: tablet not plugged in (or USB debugging not allowed)"
    if link.linked:
        return "USB cable: linked: open https://localhost:8443 on the tablet"
    return "USB cable: plugged in, link failed"


def tablet_view(status: dict[str, Any] | None) -> Tablet:
    if status is None:
        return Tablet(False, "No tablet", "the server is not running")
    clients = status.get("clients") or []
    live = [c for c in clients if c["connected"]]
    if live:
        c = live[0]
        more = f" (+{len(live) - 1} more)" if len(live) > 1 else ""
        return Tablet(True, f"Tablet connected · {_link(c)}", f"{c['agent']} · {c['ip']}{more}")
    if clients:
        c = clients[0]
        return Tablet(
            False, "Tablet idle", f"last seen {duration(c['seen_s_ago'])} ago · {_link(c)}"
        )
    return Tablet(False, "No tablet yet", f"open {status.get('url', 'the app')} on the tablet")


def metrics_view(status: dict[str, Any] | None) -> list[tuple[str, str]]:
    """(label, value) rows; dashes while the server is down."""
    labels = ["Uptime", "GPU", "Analyses", "Analysis time", "Library", "Requests", "Keyboard"]
    if status is None:
        return [(label, NO_VALUE) for label in labels]
    j = status["jobs"]
    name = (status.get("gpu") or "").removeprefix("NVIDIA ").removeprefix("GeForce ")
    if status.get("gpu_mem_total_mb"):
        gpu = (f"{name or 'GPU'} · {status['gpu_mem_used_mb'] / 1024:.1f}"
               f" / {status['gpu_mem_total_mb'] / 1024:.1f} GB")  # fmt: skip
    else:
        gpu = name or "CPU only"
    analyses = f"{j['done']} done"
    if j["failed"]:
        analyses += f" · {j['failed']} failed"
    if j["running"] or j["queued"]:
        analyses += f" · {j['running']} running · {j['queued']} queued"
    if j["avg_seconds"] is not None:
        timing = f"avg {j['avg_seconds']:.1f} s · last {j['last_seconds']:.1f} s"
    else:
        timing = "no analysis yet"
    size = status["data_mb"]
    size_text = f"{size / 1024:.1f} GB" if size >= 1024 else f"{size:.0f} MB"
    return [
        ("Uptime", duration(status["uptime_s"])),
        ("GPU", gpu),
        ("Analyses", analyses),
        ("Analysis time", timing),
        ("Library", f"{status['songs']} songs · {size_text}"),
        ("Requests", f"{status['requests_per_minute']} / min"),
        ("Keyboard", keyboard_text(status.get("keyboard"))),
    ]


def keyboard_text(kb: dict[str, Any] | None) -> str:
    if not kb:
        return NO_VALUE
    state = kb["state"]
    if state == "connected":
        return f"{kb['port']} · connected"
    if state == "disconnected":
        return "not plugged in"
    if state == "disabled":
        return "MIDI off"
    return f"{kb.get('port') or 'MIDI'} · {kb.get('error') or state}"


# ------------------------------------------------------------------------ web build

WEB_SOURCES = ("src", "public", "index.html", "package.json")


def web_build_note(web: Path) -> str | None:
    """What is wrong with the tablet app the server serves (web/dist), or None.

    After a `git pull`, web/src can be newer than the build: the tablet would get the old app.
    """
    if not (web / "package.json").exists():
        return None  # not a source checkout: nothing to compare
    built = web / "dist" / "index.html"
    if not built.exists():
        return "The tablet app is not built: run scripts\\setup.ps1"
    newest = 0.0
    for name in WEB_SOURCES:
        p = web / name
        files = p.rglob("*") if p.is_dir() else [p]
        newest = max([newest, *(f.stat().st_mtime for f in files if f.is_file())])
    if newest > built.stat().st_mtime:
        return "The tablet app is older than its source: run scripts\\setup.ps1"
    return None


# ------------------------------------------------------------------------ settings


@dataclass
class MonitorSettings:
    autostart: bool = True  # start the server when the monitor opens

    @classmethod
    def load(cls, path: Path) -> MonitorSettings:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return cls(autostart=bool(data.get("autostart", True)))
        except OSError, ValueError:
            return cls()

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"autostart": self.autostart}), encoding="utf-8")
