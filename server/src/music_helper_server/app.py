"""FastAPI application."""

from functools import lru_cache

from fastapi import FastAPI
from pydantic import BaseModel

from music_helper_server import __version__
from music_helper_server.gpu import DeviceInfo, device_info


class Health(BaseModel):
    status: str
    version: str
    cuda: bool
    gpu: str | None


@lru_cache
def _device() -> DeviceInfo:
    # CUDA initialisation takes a moment: probe once per process
    return device_info()


def create_app() -> FastAPI:
    app = FastAPI(title="Music Helper", version=__version__)

    @app.get("/api/health")
    def health() -> Health:
        dev = _device()
        return Health(status="ok", version=__version__, cuda=dev.cuda, gpu=dev.gpu)

    return app
