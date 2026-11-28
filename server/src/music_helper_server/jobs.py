"""Analysis jobs: a queue and ONE worker thread (one GPU), states the tablet can follow.

States: queued -> downloading (progress 0..1, YouTube only) -> decoding -> chords -> beats -> done,
or error (message meant for the user). Jobs live in memory; a restart loses only in-flight jobs.
Every change bumps `version`, which the SSE endpoint uses to send updates.
"""

import logging
import queue
import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, Protocol

import numpy as np
import numpy.typing as npt

from music_helper_server.pipeline.analysis import Analysis
from music_helper_server.pipeline.chords import decode_audio
from music_helper_server.sources.youtube import Download, YouTubeError, video_id
from music_helper_server.store import Store

log = logging.getLogger(__name__)

State = Literal["queued", "downloading", "decoding", "chords", "beats", "done", "error"]
FINAL: tuple[State, ...] = ("done", "error")


class AnalyzerLike(Protocol):
    def analyze(
        self,
        wav: npt.NDArray[np.float32],
        timings: dict[str, float] | None = None,
        progress: Callable[[str], None] | None = None,
    ) -> Analysis: ...


Downloader = Callable[..., Download]  # (url, cache_dir, progress=...) -> Download


@dataclass
class Job:
    id: str
    kind: Literal["youtube", "file"]
    source: str  # YouTube URL, or path of the uploaded file
    original_name: str = ""
    state: State = "queued"
    progress: float | None = None
    song_id: str | None = None
    error: str | None = None
    version: int = 0
    title: str = ""

    def public(self) -> dict[str, object]:
        return {
            "id": self.id, "state": self.state, "progress": self.progress, "title": self.title,
            "song_id": self.song_id, "error": self.error,
        }  # fmt: skip


@dataclass
class JobManager:
    store: Store
    cache_dir: Path
    analyzer_factory: Callable[[], AnalyzerLike]
    downloader: Downloader
    jobs: dict[str, Job] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self._lock = threading.Lock()
        self._durations: list[float] = []  # seconds per finished analysis (decode to done)
        self._queue: queue.Queue[Job] = queue.Queue()
        self._analyzer: AnalyzerLike | None = None
        self._thread = threading.Thread(target=self._run, name="analysis-worker", daemon=True)
        self._thread.start()

    # ----------------------------------------------------------- submitting

    def submit_url(self, url: str) -> Job:
        vid = video_id(url)
        with self._lock:  # the same video already in flight: share its job
            for j in self.jobs.values():
                if (
                    j.kind == "youtube"
                    and j.state not in FINAL
                    and vid
                    and video_id(j.source) == vid
                ):
                    return j
        return self._submit(Job(id=uuid.uuid4().hex[:12], kind="youtube", source=url))

    def submit_file(self, path: Path, original_name: str) -> Job:
        job = Job(
            id=uuid.uuid4().hex[:12], kind="file", source=str(path), original_name=original_name
        )
        job.title = Path(original_name).stem
        return self._submit(job)

    def _submit(self, job: Job) -> Job:
        with self._lock:
            self.jobs[job.id] = job
        self._queue.put(job)
        return job

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            return self.jobs.get(job_id)

    def pending(self) -> int:
        with self._lock:
            return sum(j.state not in FINAL for j in self.jobs.values())

    def stats(self) -> dict[str, float | int | None]:
        """Counts by state and analysis times, for the PC monitor."""
        with self._lock:
            states = [j.state for j in self.jobs.values()]
            durations = list(self._durations)
        return {
            "queued": states.count("queued"),
            "running": sum(s not in FINAL and s != "queued" for s in states),
            "done": states.count("done"),
            "failed": states.count("error"),
            "last_seconds": durations[-1] if durations else None,
            "avg_seconds": sum(durations) / len(durations) if durations else None,
        }

    def _set(self, job: Job, **changes: object) -> None:
        with self._lock:
            for k, v in changes.items():
                setattr(job, k, v)
            job.version += 1

    # --------------------------------------------------------------- worker

    def _run(self) -> None:
        while True:
            job = self._queue.get()
            try:
                self._process(job)
            except YouTubeError as e:
                self._set(job, state="error", error=str(e))
            except Exception as e:
                log.exception("job %s failed", job.id)
                self._set(job, state="error", error=f"Analysis failed: {e}")

    def _process(self, job: Job) -> None:
        if job.kind == "youtube":
            self._set(job, state="downloading", progress=0.0)
            dl = self.downloader(
                job.source, self.cache_dir, progress=lambda f: self._set(job, progress=round(f, 3))
            )
            song_id, audio = f"yt-{dl.id}", dl.audio
            self._set(job, title=dl.title)
            if self.store.get(song_id):  # analyzed meanwhile (or posted twice): reuse
                self._set(job, state="done", progress=1.0, song_id=song_id)
                return
            meta = {"source": "youtube", "source_ref": dl.url, "title": dl.title,
                    "artist": dl.uploader, "thumbnail": dl.thumbnail}  # fmt: skip
        else:
            audio = Path(job.source)
            song_id = f"f-{job.id}"
            meta = {"source": "file", "source_ref": job.original_name, "title": job.title,
                    "artist": "", "thumbnail": None}  # fmt: skip
        self._set(job, state="decoding", progress=None)
        t0 = time.perf_counter()
        wav = decode_audio(audio)
        if self._analyzer is None:
            self._analyzer = self.analyzer_factory()  # models load once, in this thread
        analysis = self._analyzer.analyze(wav, progress=lambda stage: self._set(job, state=stage))
        self.store.add(id=song_id, audio_path=audio, analysis=analysis, **meta)  # type: ignore[arg-type]
        with self._lock:
            self._durations.append(time.perf_counter() - t0)
        self._set(job, state="done", progress=1.0, song_id=song_id)
