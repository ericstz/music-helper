"""Who uses the server: LAN clients seen recently and the request rate (for the PC monitor).

In memory only. The web app polls /api/health every 5 s while it is open and visible, so a client
seen in the last CONNECTED_S seconds has the app on screen.
"""

import re
import threading
import time
from collections import deque
from dataclasses import dataclass

CONNECTED_S = 30.0
FORGET_S = 3600.0  # clients not seen for an hour are dropped


@dataclass
class Client:
    ip: str
    agent: str
    last_seen: float
    requests: int = 0


def short_agent(user_agent: str) -> str:
    """'Mozilla/5.0 (Linux; Android 10; K) ... Chrome/142.0 Mobile Safari/537.36' -> 'Chrome · Android'."""
    ua = user_agent or ""
    if "Android" in ua:
        system = "Android"
    elif re.search(r"iPhone|iPad", ua):
        system = "iOS"
    elif "Windows" in ua:
        system = "Windows"
    elif "Mac OS" in ua:
        system = "macOS"
    elif "Linux" in ua:
        system = "Linux"
    else:
        system = ""
    for pattern, name in (
        (r"SamsungBrowser/", "Samsung Internet"),
        (r"Edg/", "Edge"),
        (r"Firefox/", "Firefox"),
        (r"Chrome/", "Chrome"),
        (r"Safari/", "Safari"),
        (r"^curl/", "curl"),
        (r"^python", "Python"),
    ):
        if re.search(pattern, ua):
            browser = name
            break
    else:
        browser = ua.split("/")[0][:24] or "unknown"
    return f"{browser} · {system}" if system else browser


MOBILE = ("Android", "iOS")


def link_of(ip: str) -> str:
    """'usb' for a device on 127.0.0.1 (adb reverse), else 'wifi' (the LAN)."""
    return "usb" if is_local(ip) else "wifi"


def is_local(ip: str) -> bool:
    return ip in ("127.0.0.1", "::1", "localhost", "testclient") or ip.startswith("127.")


class Activity:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        # by (ip, browser): over the USB cable the tablet and this PC's browser share 127.0.0.1
        self._clients: dict[tuple[str, str], Client] = {}
        self._recent: deque[float] = deque()  # request times, last 60 s

    def record(self, ip: str, user_agent: str, now: float | None = None) -> None:
        now = time.time() if now is None else now
        agent = short_agent(user_agent)
        with self._lock:
            c = self._clients.get((ip, agent))
            if c is None:
                c = self._clients[(ip, agent)] = Client(ip, agent, now)
            c.last_seen = now
            c.requests += 1
            self._recent.append(now)
            self._trim(now)

    def _trim(self, now: float) -> None:
        while self._recent and self._recent[0] < now - 60:
            self._recent.popleft()
        for key in [k for k, c in self._clients.items() if c.last_seen < now - FORGET_S]:
            del self._clients[key]

    def requests_per_minute(self, now: float | None = None) -> int:
        now = time.time() if now is None else now
        with self._lock:
            self._trim(now)
            return len(self._recent)

    def clients(self, now: float | None = None) -> list[Client]:
        """Other devices, most recent first: LAN clients, and a phone or tablet on 127.0.0.1, which
        reaches the server over the USB cable (`adb reverse`, story E4), not this PC's browser."""
        now = time.time() if now is None else now
        with self._lock:
            self._trim(now)
            seen = [Client(**vars(c)) for c in self._clients.values() if not self._this_pc(c)]
        return sorted(seen, key=lambda c: -c.last_seen)

    @staticmethod
    def _this_pc(c: Client) -> bool:
        return is_local(c.ip) and not c.agent.endswith(MOBILE)
