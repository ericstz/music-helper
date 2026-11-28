"""FastAPI application: the tablet's API (docs/plan-pc-backend.md section 3, stories C1/C2).

GET    /api/health                  status, GPU, pending jobs, PC host name
POST   /api/songs        {url}      analyze a YouTube link -> 202 {job} (or 200 {song} if known)
POST   /api/songs/upload (file)     analyze an uploaded audio/video file -> 202 {job}
GET    /api/jobs/{id}               job state
GET    /api/jobs/{id}/events        the same as Server-Sent Events until done/error
GET    /api/songs                   library (summaries, newest first)
GET    /api/songs/{id}              summary + per-song settings + the Analysis document
GET    /api/songs/{id}/audio        the audio, with HTTP Range (seeking)
PATCH  /api/songs/{id}   {title?, transpose?, capo?, speed?, simplify?}
DELETE /api/songs/{id}
"""

import asyncio
import json
import mimetypes
import socket
import uuid
from collections.abc import AsyncIterator, Callable
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from music_helper_server import __version__
from music_helper_server.config import Settings, get_settings
from music_helper_server.gpu import DeviceInfo, device_info
from music_helper_server.jobs import FINAL, AnalyzerLike, Downloader, JobManager
from music_helper_server.pipeline.analysis import Analysis
from music_helper_server.sources.youtube import download_audio, video_id
from music_helper_server.store import Song, Store

AUDIO_TYPES = {".m4a": "audio/mp4", ".webm": "audio/webm", ".opus": "audio/ogg", ".mp3": "audio/mpeg",
               ".wav": "audio/wav", ".flac": "audio/flac", ".ogg": "audio/ogg"}  # fmt: skip


class Health(BaseModel):
    status: str
    version: str
    cuda: bool
    gpu: str | None
    pending_jobs: int
    host: str  # PC name: YouTube refuses embeds on pages opened by IP address


class Job(BaseModel):
    id: str
    state: str
    progress: float | None
    title: str
    song_id: str | None
    error: str | None


class SongSummary(BaseModel):
    id: str
    source: str
    title: str
    artist: str
    thumbnail: str | None
    duration: float
    key: str | None
    tempo_bpm: float
    beats_per_bar: int
    created_at: float


class SongDetail(SongSummary):
    source_ref: str
    transpose: int
    capo: int
    speed: float
    simplify: bool
    audio_url: str
    analysis: Analysis


class AnalyzeRequest(BaseModel):
    url: str = Field(description="YouTube link, or text containing one (e.g. from a Share sheet)")


class AnalyzeResponse(BaseModel):
    job: Job | None = None
    song: SongSummary | None = None


class SongPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    transpose: int | None = Field(default=None, ge=-11, le=11)
    capo: int | None = Field(default=None, ge=0, le=11)
    speed: float | None = Field(default=None, ge=0.25, le=2)
    simplify: bool | None = None


def _summary(s: Song) -> SongSummary:
    a = s.analysis
    return SongSummary(
        id=s.id, source=s.source, title=s.title, artist=s.artist, thumbnail=s.thumbnail,
        duration=s.duration, key=a.key.name if a.key else None, tempo_bpm=a.tempo_bpm,
        beats_per_bar=a.beats_per_bar, created_at=s.created_at,
    )  # fmt: skip


def _detail(s: Song) -> SongDetail:
    return SongDetail(
        **_summary(s).model_dump(), source_ref=s.source_ref, transpose=s.transpose, capo=s.capo,
        speed=s.speed, simplify=s.simplify,
        audio_url=f"/api/songs/{s.id}/audio", analysis=s.analysis,
    )  # fmt: skip


@lru_cache
def _device() -> DeviceInfo:
    return device_info()  # CUDA initialisation takes a moment: probe once per process


def create_app(
    settings: Settings | None = None,
    analyzer_factory: Callable[[], AnalyzerLike] | None = None,
    downloader: Downloader | None = None,
) -> FastAPI:
    s = settings or get_settings()
    store = Store(s.data_dir)
    if analyzer_factory is None:

        def analyzer_factory() -> AnalyzerLike:
            from music_helper_server.pipeline.analysis import Analyzer  # heavy: torch models

            return Analyzer(s)

    jobs = JobManager(
        store=store, cache_dir=s.data_dir / "youtube", analyzer_factory=analyzer_factory,
        downloader=downloader or download_audio,
    )  # fmt: skip
    app = FastAPI(title="Music Helper", version=__version__)
    app.state.store = store
    app.state.jobs = jobs

    def job_or_404(job_id: str) -> Job:
        job = jobs.get(job_id)
        if job is None:
            raise HTTPException(404, "unknown job")
        return Job(**job.public())

    def song_or_404(song_id: str) -> Song:
        song = store.get(song_id)
        if song is None:
            raise HTTPException(404, "unknown song")
        return song

    @app.get("/api/health")
    def health() -> Health:
        dev = _device()
        return Health(
            status="ok",
            version=__version__,
            cuda=dev.cuda,
            gpu=dev.gpu,
            pending_jobs=jobs.pending(),
            host=socket.gethostname().lower(),
        )

    @app.post("/api/songs", status_code=202)
    def analyze_link(req: AnalyzeRequest, response: Response) -> AnalyzeResponse:
        vid = video_id(req.url)
        if vid is None:
            raise HTTPException(422, "No YouTube link found in the text.")
        if existing := store.get(f"yt-{vid}"):
            response.status_code = 200
            return AnalyzeResponse(song=_summary(existing))
        job = jobs.submit_url(req.url)
        return AnalyzeResponse(job=Job(**job.public()))

    @app.post("/api/songs/upload", status_code=202)
    def analyze_upload(file: UploadFile = File(...)) -> AnalyzeResponse:
        name = Path(file.filename or "upload").name
        ext = Path(name).suffix.lower()[:8] or ".bin"
        dest = s.data_dir / "uploads" / f"{uuid.uuid4().hex[:12]}{ext}"
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open("wb") as out:
            while chunk := file.file.read(1 << 20):
                out.write(chunk)
        job = jobs.submit_file(dest, name)
        return AnalyzeResponse(job=Job(**job.public()))

    @app.get("/api/jobs/{job_id}")
    def get_job(job_id: str) -> Job:
        return job_or_404(job_id)

    @app.get("/api/jobs/{job_id}/events")
    async def job_events(job_id: str, request: Request) -> StreamingResponse:
        job_or_404(job_id)

        async def stream() -> AsyncIterator[str]:
            last = -1
            idle = 0.0
            while True:
                job = jobs.get(job_id)
                if job is None:
                    return
                if job.version != last:
                    last = job.version
                    idle = 0.0
                    yield f"data: {json.dumps(job.public())}\n\n"
                    if job.state in FINAL:
                        return
                elif idle >= 15:  # keep proxies and the browser from timing out
                    idle = 0.0
                    yield ": keep-alive\n\n"
                if await request.is_disconnected():
                    return
                await asyncio.sleep(0.2)
                idle += 0.2

        return StreamingResponse(stream(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache"})  # fmt: skip

    @app.get("/api/songs")
    def list_songs() -> list[SongSummary]:
        return [_summary(x) for x in store.list()]

    @app.get("/api/songs/{song_id}")
    def get_song(song_id: str) -> SongDetail:
        return _detail(song_or_404(song_id))

    @app.get("/api/songs/{song_id}/audio")
    def get_audio(song_id: str) -> FileResponse:
        song = song_or_404(song_id)
        path = store.audio_file(song)
        if not path.exists():
            raise HTTPException(410, "audio file missing")
        media = AUDIO_TYPES.get(path.suffix.lower()) or mimetypes.guess_type(path.name)[0]
        return FileResponse(path, media_type=media or "application/octet-stream")

    @app.patch("/api/songs/{song_id}")
    def patch_song(song_id: str, patch: SongPatch) -> SongDetail:
        song_or_404(song_id)
        updated = store.update(song_id, **patch.model_dump())
        assert updated is not None
        return _detail(updated)

    @app.delete("/api/songs/{song_id}", status_code=204)
    def delete_song(song_id: str) -> Response:
        if not store.delete(song_id):
            raise HTTPException(404, "unknown song")
        return Response(status_code=204)

    # the web app (hash routing, so no SPA fallback is needed); mounted last so /api wins
    if (s.web_dist / "index.html").exists():
        app.mount("/", StaticFiles(directory=s.web_dist, html=True), name="web")

    return app
