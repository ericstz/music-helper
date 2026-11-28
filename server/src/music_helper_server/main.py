"""`music-helper-server`: start the API (HTTP for now; HTTPS comes with story A1)."""

import uvicorn

from music_helper_server.config import get_settings


def run() -> None:
    settings = get_settings()
    uvicorn.run(
        "music_helper_server.app:create_app",
        factory=True,
        host=settings.host,
        port=settings.port,
    )
