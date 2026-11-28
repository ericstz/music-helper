"""`music-helper-server`: start the API and the web app.

HTTPS when scripts/make-cert.ps1 has written a certificate (needed on the tablet for installing the
PWA, the Share target and the microphone), plain HTTP otherwise.
"""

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


def run() -> None:
    settings = get_settings()
    certs = settings.cert_files
    scheme = "https" if certs else "http"
    # the host name first: YouTube refuses to embed videos in pages opened by IP address
    for host in [socket.gethostname().lower(), *lan_addresses()]:
        print(f"Music Helper: {scheme}://{host}:{settings.port}/", flush=True)
    uvicorn.run(
        "music_helper_server.app:create_app",
        factory=True,
        host=settings.host,
        port=settings.port,
        ssl_certfile=str(certs[0]) if certs else None,
        ssl_keyfile=str(certs[1]) if certs else None,
    )
