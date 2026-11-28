"""`music-helper-server`: start the API and the web app.

HTTPS when scripts/make-cert.ps1 has written a certificate (needed on the tablet for installing the
PWA, the Share target and the microphone), plain HTTP otherwise.
"""

import contextlib
import logging
import socket

import uvicorn

from music_helper_server.config import get_settings


def lan_addresses() -> list[str]:
    """IPv4 addresses of this PC on the local network (for the startup message)."""
    try:
        infos = socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)
    except OSError:
        return []
    return sorted({str(i[4][0]) for i in infos if not str(i[4][0]).startswith("127.")})


QUIET_PATHS = ("/api/status", "/api/health")  # polled every few seconds by the monitor / tablet


class QuietPolling(logging.Filter):
    """Keep polling out of the access log: the monitor shows that state anyway."""

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        return not any(f'"GET {path} ' in message for path in QUIET_PATHS)


def run() -> None:
    settings = get_settings()
    certs = settings.cert_files
    scheme = "https" if certs else "http"
    # the host name first: YouTube refuses to embed videos in pages opened by IP address
    for host in [socket.gethostname().lower(), *lan_addresses()]:
        print(f"Music Helper: {scheme}://{host}:{settings.port}/", flush=True)
    config = uvicorn.Config(
        "music_helper_server.app:create_app",
        factory=True,
        host=settings.host,
        port=settings.port,
        ssl_certfile=str(certs[0]) if certs else None,
        ssl_keyfile=str(certs[1]) if certs else None,
    )  # configures logging: add the filter after
    logging.getLogger("uvicorn.access").addFilter(QuietPolling())
    # uvicorn re-raises SIGINT after a graceful shutdown; like uvicorn.run(), exit with code 0
    with contextlib.suppress(KeyboardInterrupt):
        uvicorn.Server(config).run()


if __name__ == "__main__":  # python -m music_helper_server.main (the PC monitor uses this)
    run()
