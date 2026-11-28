"""FastAPI application: the tablet's API (docs/plan-pc-backend.md section 3, stories C1/C2).

GET    /api/health                  status, GPU, pending jobs, PC host name
GET    /api/status                  for the PC monitor: uptime, GPU memory, jobs, library, LAN clients
POST   /api/shutdown                stop the server gracefully (from this PC only: the monitor's Stop)
GET    /share?title&text&url        Android Share target (PWA manifest) -> /#/share?... in the web app
WS     /ws/midi                     keyboard state, then note / pedal events with the notes held
GET    /api/search?q&limit          YouTube search (yt-dlp): videos, with in_library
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
import contextlib
import json
import mimetypes
import os
import signal
import socket
import sys
import threading
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import asdict
from functools import lru_cache
from pathlib import Path

from fastapi import (
    FastAPI,
    File,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
)  # fmt: skip
from fastapi.responses import FileResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from music_helper_server import __version__
from music_helper_server.activity import CONNECTED_S, Activity, is_local, link_of
from music_helper_server.config import Settings, get_settings
from music_helper_server.gpu import DeviceInfo, device_info
from music_helper_server.jobs import FINAL, AnalyzerLike, Downloader, JobManager
from music_helper_server.midi.hub import Message, MidiHub
from music_helper_server.pipeline.analysis import Analysis
from music_helper_server.sources.youtube import (
    Searcher,
    YouTubeError,
    download_audio,
    video_id,
)
from music_helper_server.sources.youtube import search as youtube_search
from music_helper_server.store import Song, Store

# Windows takes MIME types from the registry: .js can come back as text/plain (a service worker
# is then refused) and .webmanifest is unknown
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("application/manifest+json", ".webmanifest")

# web app files whose names do not change between builds
ALWAYS_CHECK = frozenset({"/", "/index.html", "/sw.js", "/manifest.webmanifest"})

AUDIO_TYPES = {".m4a": "audio/mp4", ".webm": "audio/webm", ".opus": "audio/ogg", ".mp3": "audio/mpeg",
               ".wav": "audio/wav", ".flac": "audio/flac", ".ogg": "audio/ogg"}  # fmt: skip


class Keyboard(BaseModel):
    state: str  # disabled | disconnected | connected | busy | error
    port: str | None
    error: str | None


class Health(BaseModel):
    status: str
    version: str
    cuda: bool
    gpu: str | None
    pending_jobs: int
    host: str  # PC name: YouTube refuses embeds on pages opened by IP address
    keyboard: Keyboard


class ClientInfo(BaseModel):
    ip: str
    agent: str  # "Chrome · Android"
    seen_s_ago: float
    connected: bool  # seen in the last 30 s: the app is open on that device
    link: str  # usb (adb reverse over the cable, story E4) | wifi
    requests: int


class JobStats(BaseModel):
    queued: int
    running: int
    done: int
    failed: int
    last_seconds: float | None  # analysis time of the last song (decode to done)
    avg_seconds: float | None


class Status(BaseModel):
    version: str
    pid: int
    uptime_s: float
    url: str  # what to open on the tablet
    gpu: str | None
    gpu_mem_used_mb: int | None  # whole GPU, all processes
    gpu_mem_total_mb: int | None
    jobs: JobStats
    songs: int
    data_mb: float  # library, YouTube cache, uploads
    clients: list[ClientInfo]  # LAN devices seen in the last hour, most recent first
    keyboard: Keyboard
    requests_per_minute: int  # not counting /api/status itself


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


class SearchResult(BaseModel):
    id: str = Field(description="YouTube video id")
    title: str
    channel: str
    duration: float
    thumbnail: str
    url: str
    in_library: bool = Field(description="already analyzed: POST /api/songs answers with the song")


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


def _gpu_memory_mb() -> tuple[int | None, int | None]:
    if not _device().cuda:
        return None, None
    import torch

    free, total = torch.cuda.mem_get_info()
    return (total - free) // 2**20, total // 2**20


def _folder_mb(path: Path) -> float:
    total = 0
    for root, _, files in os.walk(path):
        for f in files:
            with contextlib.suppress(OSError):
                total += os.stat(os.path.join(root, f)).st_size
    return round(total / 2**20, 1)


async def _receive(ws: WebSocket, replies: asyncio.Queue[Message]) -> None:
    """Answers the client's pings (clock sync for latency measurement); returns on disconnect.

    {"type": "ping", "t0": <client ms>} -> {"type": "pong", "t0": ..., "t": <server ms>}
    """
    with contextlib.suppress(WebSocketDisconnect, RuntimeError):
        while True:
            text = await ws.receive_text()
            try:
                msg = json.loads(text)
            except ValueError:
                continue
            if isinstance(msg, dict) and msg.get("type") == "ping":
                pong = {"type": "pong", "t0": msg.get("t0"), "t": round(time.time() * 1000, 1)}
                replies.put_nowait(pong)


def create_app(
    settings: Settings | None = None,
    analyzer_factory: Callable[[], AnalyzerLike] | None = None,
    downloader: Downloader | None = None,
    shutdown: Callable[[], None] | None = None,
    midi: MidiHub | None = None,
    searcher: Searcher | None = None,
) -> FastAPI:
    """`shutdown` stops the process (default: SIGINT to itself, which uvicorn handles gracefully)."""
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
    if midi is None:
        backend = None
        if s.midi_enabled and sys.platform == "win32":
            from music_helper_server.midi.winmm import WinMMBackend

            backend = WinMMBackend()
        from music_helper_server.midi.chords import name_chord

        midi = MidiHub(backend, want=s.midi_port, chord_namer=name_chord)
    hub = midi

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        hub.start()
        yield
        hub.stop()

    app = FastAPI(title="Music Helper", version=__version__, lifespan=lifespan)
    app.state.midi = hub
    app.state.store = store
    app.state.jobs = jobs
    activity = Activity()
    started = time.time()
    folder_cache: dict[str, tuple[float, float]] = {}  # walking the data dir: at most every 30 s

    @app.middleware("http")
    async def record_client(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        path = request.url.path
        if path != "/api/status":  # the monitor's own polling
            ip = request.client.host if request.client else "unknown"
            activity.record(ip, request.headers.get("user-agent", ""))
        response = await call_next(request)
        # without these, browsers may reuse an old index.html / sw.js / manifest for hours
        if path in ALWAYS_CHECK:
            response.headers["Cache-Control"] = "no-cache"
        elif path.startswith("/assets/"):  # hashed names: a new build has new names
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return response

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
            keyboard=Keyboard.model_validate(hub.keyboard()),
        )

    @app.get("/api/status")
    def status() -> Status:
        now = time.time()
        cached = folder_cache.get("data")
        if cached is None or now - cached[0] > 30:
            folder_cache["data"] = cached = (now, _folder_mb(s.data_dir))
        used, total = _gpu_memory_mb()
        scheme = "https" if s.cert_files else "http"
        return Status(
            version=__version__,
            pid=os.getpid(),
            uptime_s=round(now - started, 1),
            url=f"{scheme}://{socket.gethostname().lower()}:{s.port}/",
            gpu=_device().gpu,
            gpu_mem_used_mb=used,
            gpu_mem_total_mb=total,
            jobs=JobStats.model_validate(jobs.stats()),
            songs=store.count(),
            data_mb=cached[1],
            clients=[
                ClientInfo(
                    ip=c.ip,
                    agent=c.agent,
                    seen_s_ago=round(now - c.last_seen, 1),
                    connected=now - c.last_seen <= CONNECTED_S,
                    link=link_of(c.ip),
                    requests=c.requests,
                )
                for c in activity.clients(now)
            ],
            requests_per_minute=activity.requests_per_minute(now),
            keyboard=Keyboard.model_validate(hub.keyboard()),
        )

    @app.post("/api/shutdown", status_code=202)
    def shutdown_server(request: Request) -> dict[str, str]:
        if not (request.client and is_local(request.client.host)):
            raise HTTPException(403, "only from this PC")
        stop = shutdown or (lambda: signal.raise_signal(signal.SIGINT))
        threading.Timer(0.2, stop).start()  # answer first
        return {"status": "stopping"}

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

    find = searcher or youtube_search

    @app.get("/api/search")
    def search(
        q: str = Query(min_length=1, max_length=200), limit: int = Query(12, ge=1, le=25)
    ) -> list[SearchResult]:
        try:
            hits = find(q, limit)
        except YouTubeError as e:
            raise HTTPException(502, str(e)) from e
        return [
            SearchResult(**asdict(h), in_library=store.get(f"yt-{h.id}") is not None) for h in hits
        ]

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

    @app.websocket("/ws/midi")
    async def midi_events(ws: WebSocket) -> None:
        """Keyboard state and held notes first, then every note / pedal event as it happens.

        Every event carries `t`, the server time it arrived (ms); clients ping for the clock offset
        and measure key-to-display latency (story E3)."""
        await ws.accept()
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue[Message] = asyncio.Queue(maxsize=1000)

        def push(msg: Message) -> None:  # on the MIDI thread
            loop.call_soon_threadsafe(lambda: None if queue.full() else queue.put_nowait(msg))

        unsubscribe = hub.subscribe(push)
        receiver = asyncio.ensure_future(_receive(ws, queue))
        try:
            await ws.send_json(hub.snapshot())
            while True:
                getter = asyncio.ensure_future(queue.get())
                done, _ = await asyncio.wait(
                    {getter, receiver}, return_when=asyncio.FIRST_COMPLETED
                )
                if receiver in done:
                    getter.cancel()
                    break
                await ws.send_json(getter.result())
        except WebSocketDisconnect, RuntimeError:
            pass  # the tablet went away
        finally:
            unsubscribe()
            receiver.cancel()

    @app.get("/share", include_in_schema=False)
    def share(request: Request) -> RedirectResponse:
        """The installed app's Share target: hand what was shared to the web app's share page."""
        query = request.url.query
        return RedirectResponse(f"/#/share?{query}" if query else "/#/share", status_code=303)

    @app.get("/manifest.webmanifest", include_in_schema=False)
    def manifest(request: Request) -> Response:
        """The web app's manifest; through the USB cable (localhost, story E4) the installed app
        is named "Music Helper (USB)" so it is not confused with the Wi-Fi one."""
        path = s.web_dist / "manifest.webmanifest"
        if not path.is_file():
            raise HTTPException(404, "web app not built")
        data = json.loads(path.read_text(encoding="utf-8"))
        if request.url.hostname in ("localhost", "127.0.0.1"):
            data["name"] = data["short_name"] = f"{data['name']} (USB)"
        return Response(json.dumps(data), media_type="application/manifest+json")

    # the web app (hash routing, so no SPA fallback is needed); mounted last so /api wins
    if (s.web_dist / "index.html").exists():
        app.mount("/", StaticFiles(directory=s.web_dist, html=True), name="web")

    return app
