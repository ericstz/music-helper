"""`mh monitor`: a small window on the PC to start / stop the server and watch it.

Polls /api/status every 2 s in a background thread; the Tk loop only draws. Closing the window
stops a server it started (the server's output goes to this window).
"""

import argparse
import base64
import contextlib
import sys
import threading
import time
import tkinter as tk
import webbrowser
from pathlib import Path
from typing import Any

from music_helper_server.config import get_settings
from music_helper_server.monitor.core import (
    MonitorSettings,
    ServerProcess,
    State,
    base_url,
    derive_state,
    fetch_status,
    fresh_path,
    metrics_view,
    stop_server,
    tablet_view,
    usb_text,
    web_build_note,
)
from music_helper_server.monitor.usb import UsbLink, ensure_reverse, find_adb

# web/src/index.css tokens
BG, SURFACE, SURFACE_2, LINE = "#0f1217", "#161a21", "#1e242e", "#2b3340"
INK, MUTED, ACCENT, ACCENT_INK = "#e7eaf0", "#9aa3b2", "#3fb6a8", "#052420"
WARM, DANGER = "#f2a541", "#ef6b6b"
STATE_COLOUR: dict[State, str] = {
    "running": ACCENT, "starting": WARM, "stopping": WARM, "stopped": MUTED, "error": DANGER,
}  # fmt: skip
STATE_TEXT: dict[State, str] = {
    "running": "Running", "starting": "Starting…", "stopping": "Stopping…", "stopped": "Stopped",
    "error": "Not answering",
}  # fmt: skip
POLL_S = 2.0
USB_CHECK_S = 3.0
FONT = "Segoe UI"


class Monitor:
    def __init__(self, root: tk.Tk) -> None:
        settings = get_settings()
        self.base = base_url(settings.port, https=settings.cert_files is not None)
        self.app_url = f"{'https' if settings.cert_files else 'http'}://gill:{settings.port}/"
        self.prefs_path = settings.data_dir / "monitor.json"
        self.prefs = MonitorSettings.load(self.prefs_path)
        server_dir = (
            Path(__file__).resolve().parents[3]
        )  # server/ (src/music_helper_server/monitor)
        self.server = ServerProcess(
            cwd=server_dir if (server_dir / "pyproject.toml").exists() else None
        )
        self.web_dir = server_dir.parent / "web"

        self.status: dict[str, Any] | None = None
        self.polling = False
        self.last_poll = 0.0
        self.stopping_since: float | None = None
        self.restart_pending = False
        self.closing = False
        self.shown_log = ""

        self.root = root
        self._build()
        if self.prefs.autostart:
            self.root.after(300, self._autostart)
        self.usb: UsbLink | None = None
        self.port = settings.port
        threading.Thread(target=self._usb_loop, daemon=True).start()
        self._tick()

    # ------------------------------------------------------------------ layout

    def _build(self) -> None:
        r = self.root
        r.title("Music Helper")
        r.configure(bg=BG)
        k = r.winfo_fpixels("1i") / 96  # display scaling (150% on this PC): sizes in pixels
        r.geometry(f"{int(720 * k)}x{int(720 * k)}")
        r.minsize(int(600 * k), int(560 * k))
        r.protocol("WM_DELETE_WINDOW", self.close)

        top = tk.Frame(r, bg=BG)
        top.pack(fill="x", padx=20, pady=(18, 8))
        self.dot = tk.Canvas(top, width=22, height=22, bg=BG, highlightthickness=0)
        self.dot.pack(side="left")
        self.dot_id = self.dot.create_oval(3, 3, 19, 19, fill=MUTED, outline="")
        title = tk.Frame(top, bg=BG)
        title.pack(side="left", padx=12)
        self.state_label = tk.Label(title, text="Stopped", font=(FONT, 18, "bold"), fg=INK, bg=BG)
        self.state_label.pack(anchor="w")
        self.detail_label = tk.Label(title, text="", font=(FONT, 10), fg=MUTED, bg=BG)
        self.detail_label.pack(anchor="w")
        self.warning_label = tk.Label(title, text="", font=(FONT, 10, "bold"), fg=WARM, bg=BG)
        self.warning_label.pack(anchor="w")
        self._check_web()

        bar = tk.Frame(r, bg=BG)
        bar.pack(fill="x", padx=20, pady=(4, 12))
        self.start_btn = self._button(bar, "Start", self.start, primary=True)
        self.stop_btn = self._button(bar, "Stop", self.stop)
        self.restart_btn = self._button(bar, "Restart", self.restart)
        self.open_btn = self._button(bar, "Open the app", self.open_app)
        self.autostart = tk.BooleanVar(value=self.prefs.autostart)
        tk.Checkbutton(
            r, text="Start the server when this window opens", variable=self.autostart,
            command=self._save_prefs, font=(FONT, 10), fg=MUTED, bg=BG, activebackground=BG,
            activeforeground=INK, selectcolor=SURFACE_2, highlightthickness=0, bd=0,
        ).pack(anchor="w", padx=20)  # fmt: skip

        tablet = tk.Frame(r, bg=SURFACE, highlightbackground=LINE, highlightthickness=1)
        tablet.pack(fill="x", padx=20, pady=12)
        self.tablet_dot = tk.Canvas(tablet, width=16, height=16, bg=SURFACE, highlightthickness=0)
        self.tablet_dot.grid(row=0, column=0, rowspan=2, padx=(16, 10), pady=12)
        self.tablet_dot_id = self.tablet_dot.create_oval(2, 2, 14, 14, fill=MUTED, outline="")
        self.tablet_title = tk.Label(tablet, font=(FONT, 14, "bold"), fg=INK, bg=SURFACE)
        self.tablet_title.grid(row=0, column=1, sticky="w", pady=(10, 0))
        self.tablet_detail = tk.Label(tablet, font=(FONT, 10), fg=MUTED, bg=SURFACE)
        self.tablet_detail.grid(row=1, column=1, sticky="w")
        self.usb_label = tk.Label(tablet, font=(FONT, 10), fg=MUTED, bg=SURFACE)
        self.usb_label.grid(row=2, column=1, sticky="w", pady=(0, 10))

        grid = tk.Frame(r, bg=BG)
        grid.pack(fill="x", padx=20)
        self.metric_values: list[tuple[tk.Label, tk.Label]] = []
        for i in range(len(metrics_view(None))):
            row, col = divmod(i, 2)
            cell = tk.Frame(grid, bg=BG)
            cell.grid(row=row, column=col, sticky="we", padx=(0, 24), pady=4)
            label = tk.Label(cell, font=(FONT, 9), fg=MUTED, bg=BG)
            label.pack(anchor="w")
            value = tk.Label(cell, font=(FONT, 12), fg=INK, bg=BG)
            value.pack(anchor="w")
            self.metric_values.append((label, value))
        grid.columnconfigure(0, weight=1, uniform="m")
        grid.columnconfigure(1, weight=1, uniform="m")

        tk.Label(r, text="SERVER LOG", font=(FONT, 9, "bold"), fg=MUTED, bg=BG).pack(
            anchor="w", padx=20, pady=(12, 2)
        )
        log_frame = tk.Frame(r, bg=SURFACE, highlightbackground=LINE, highlightthickness=1)
        log_frame.pack(fill="both", expand=True, padx=20, pady=(0, 18))
        self.log = tk.Text(
            log_frame, bg=SURFACE, fg=MUTED, insertbackground=INK, font=("Consolas", 9), bd=0,
            wrap="none", state="disabled", padx=10, pady=8,
        )  # fmt: skip
        scroll = tk.Scrollbar(log_frame, command=self.log.yview)
        self.log.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.log.pack(fill="both", expand=True)

    def _button(
        self, parent: tk.Frame, text: str, command: Any, primary: bool = False
    ) -> tk.Button:
        b = tk.Button(
            parent, text=text, command=command, font=(FONT, 11, "bold" if primary else "normal"),
            fg=ACCENT_INK if primary else INK, bg=ACCENT if primary else SURFACE_2,
            activebackground=ACCENT if primary else LINE, activeforeground=INK, relief="flat",
            bd=0, padx=16, pady=6, cursor="hand2", disabledforeground=MUTED,
        )  # fmt: skip
        b.pack(side="left", padx=(0, 8))
        return b

    # ----------------------------------------------------------------- actions

    def _autostart(self) -> None:
        # one direct probe first: a server started elsewhere is reused, not doubled
        if self.status is None and not self.server.alive() and fetch_status(self.base) is None:
            self.start()

    def start(self) -> None:
        if self.status is not None or self.server.alive():
            return
        self.stopping_since = None
        self._check_web()
        self.server.start()

    def _check_web(self) -> None:
        """Warn when web/dist is missing or older than web/src (after a git pull)."""
        self.warning_label.configure(text=web_build_note(self.web_dir) or "")

    def stop(self) -> None:
        if self.stopping_since is not None:
            return
        self.stopping_since = time.time()
        own = self.server.proc if self.server.alive() else None
        pid = self.status.get("pid") if self.status and own is None else None
        threading.Thread(
            target=stop_server, args=(self.base, own, pid, self.server.log), daemon=True
        ).start()

    def restart(self) -> None:
        self.restart_pending = True
        self.stop()

    def open_app(self) -> None:
        webbrowser.open(self.status["url"] if self.status else self.app_url)

    def close(self) -> None:
        if self.server.alive():
            self.closing = True
            self.stop()
            self.root.withdraw()
        else:
            self.root.destroy()

    def _save_prefs(self) -> None:
        self.prefs.autostart = bool(self.autostart.get())
        self.prefs.save(self.prefs_path)

    # ------------------------------------------------------------------- loop

    def _usb_loop(self) -> None:
        """Keeps `adb reverse` in place while the tablet is plugged in (story E4)."""
        adb = find_adb(fresh_path())
        while True:
            link = ensure_reverse(self.port, adb)
            for serial in link.added:
                self.server.log.append(f"(USB link to the tablet set up: {serial})")
            self.usb = link
            time.sleep(USB_CHECK_S)

    def _poll(self) -> None:
        self.status = fetch_status(self.base)
        self.polling = False

    def _tick(self) -> None:
        now = time.time()
        fast = self.stopping_since is not None or (self.server.alive() and self.status is None)
        if not self.polling and now - self.last_poll >= (0.5 if fast else POLL_S):
            self.polling, self.last_poll = True, now
            threading.Thread(target=self._poll, daemon=True).start()

        state = derive_state(
            answering=self.status is not None, own_alive=self.server.alive(),
            own_exit=self.server.exit_code(), stopping=self.stopping_since is not None,
            starting_since=self.server.started_at, now=now,
        )  # fmt: skip
        if self.stopping_since is not None and state == "stopped":
            self.stopping_since = None
            if self.closing:
                self.root.destroy()
                return
            if self.restart_pending:
                self.restart_pending = False
                self.server.start()
        self._draw(state)
        self.root.after(250, self._tick)

    def _draw(self, state: State) -> None:
        self.dot.itemconfigure(self.dot_id, fill=STATE_COLOUR[state])
        self.state_label.configure(text=STATE_TEXT[state])
        if self.status:
            owner = (
                "started by this window" if self.server.alive() else "started outside this window"
            )
            self.detail_label.configure(
                text=f"{self.status['url']}  ·  pid {self.status['pid']}  ·  {owner}"
            )
        elif state == "starting":
            self.detail_label.configure(text="loading CUDA…")
        else:
            self.detail_label.configure(text=f"{self.app_url} when running")
        busy = state in ("starting", "stopping")
        self.start_btn.configure(
            state="normal" if state in ("stopped", "error") and not busy else "disabled"
        )
        self.stop_btn.configure(
            state="normal" if state in ("running", "error", "starting") else "disabled"
        )
        self.restart_btn.configure(state="normal" if state == "running" else "disabled")
        self.open_btn.configure(state="normal" if state == "running" else "disabled")

        t = tablet_view(self.status)
        self.tablet_dot.itemconfigure(self.tablet_dot_id, fill=ACCENT if t.connected else MUTED)
        self.tablet_title.configure(text=t.title, fg=ACCENT if t.connected else INK)
        self.tablet_detail.configure(text=t.detail)
        self.usb_label.configure(text=usb_text(self.usb))

        for (label, value), (name, text) in zip(
            self.metric_values, metrics_view(self.status), strict=True
        ):
            label.configure(text=name.upper())
            value.configure(text=text)

        if self.server.proc is None and self.status:
            text = "The server was started outside this window: its log is in that console."
        else:
            text = "\n".join(self.server.log)
        if text != self.shown_log:
            at_end = self.log.yview()[1] >= 0.999
            self.log.configure(state="normal")
            self.log.delete("1.0", "end")
            self.log.insert("end", text)
            self.log.configure(state="disabled")
            if at_end:
                self.log.see("end")
            self.shown_log = text


def _windows_setup() -> None:
    if sys.platform != "win32":
        return
    import ctypes

    with contextlib.suppress(AttributeError, OSError):  # crisp text on scaled displays
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    with contextlib.suppress(AttributeError, OSError):  # own taskbar entry and icon
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("MusicHelper.Monitor")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="mh monitor", description="Start, stop and watch the server."
    )
    parser.add_argument(
        "--write-icon", type=Path, metavar="ICO", help="write the app icon and exit"
    )
    parser.add_argument(
        "--minimized", action="store_true", help="open in the taskbar (the log-in shortcut)"
    )
    args = parser.parse_args(argv)
    from music_helper_server.monitor.icon import ico_bytes, png_bytes, render

    if args.write_icon:
        args.write_icon.parent.mkdir(parents=True, exist_ok=True)
        args.write_icon.write_bytes(ico_bytes())
        print(f"wrote {args.write_icon}")
        return 0
    _windows_setup()
    root = tk.Tk()
    icon = tk.PhotoImage(data=base64.b64encode(png_bytes(render(64))).decode())
    root.iconphoto(True, icon)
    Monitor(root)
    if args.minimized:
        root.iconify()
    root.mainloop()
    return 0
