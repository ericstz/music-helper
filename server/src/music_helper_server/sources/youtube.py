"""Download the audio of a YouTube video with yt-dlp, cached by video id; search YouTube (C3).

Personal use only: downloading from YouTube is against YouTube's Terms of Service (accepted by the
owner, see CLAUDE.md). yt-dlp needs a JavaScript runtime for YouTube (deno, installed with winget)
and frequent updates: `uv lock --directory server --upgrade-package yt-dlp`.

Cache layout (under Settings.data_dir / "youtube"):  <id>.<ext> (audio as served, usually m4a)
and <id>.json (title, uploader, duration, thumbnail, url).
"""

import json
import re
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import yt_dlp
from yt_dlp.utils import DownloadError

_ID = r"([A-Za-z0-9_-]{11})"
_PATTERNS = [
    re.compile(r"(?:youtube\.com|music\.youtube\.com)/watch\?(?:.*&)?v=" + _ID),
    re.compile(r"youtu\.be/" + _ID),
    re.compile(r"youtube\.com/(?:shorts|embed|live|v)/" + _ID),
]


def video_id(text: str) -> str | None:
    """The 11-character id of a YouTube link found in `text` (shared text may contain more)."""
    for p in _PATTERNS:
        if m := p.search(text):
            return m.group(1)
    return None


def is_youtube(text: str) -> bool:
    return video_id(text) is not None


@dataclass(frozen=True)
class Download:
    id: str
    title: str
    uploader: str
    duration: float
    thumbnail: str | None
    url: str
    audio: Path
    cached: bool


class YouTubeError(RuntimeError):
    """A download failed for a reason worth showing to the user as is."""


def _friendly(err: DownloadError) -> str:
    msg = str(err)
    rules = [
        ("Private video", "This video is private."),
        ("confirm your age", "This video is age-restricted: YouTube requires a signed-in account."),
        (
            "video is unavailable",
            "This video is unavailable (removed, or blocked in your country).",
        ),
        ("Video unavailable", "This video is unavailable (removed, or blocked in your country)."),
        ("members-only", "This video is for channel members only."),
        (
            "Sign in to confirm you",
            "YouTube is asking to confirm you're not a bot. Try again later.",
        ),
        ("HTTP Error 429", "YouTube is rate-limiting downloads (HTTP 429). Try again later."),
        (
            "No supported JavaScript runtime",
            "yt-dlp needs deno for YouTube: winget install DenoLand.Deno",
        ),
    ]
    for needle, text in rules:
        if needle.lower() in msg.lower():
            return text
    return f"YouTube download failed: {msg.removeprefix('ERROR: ')}"


class _SilentLogger:
    """yt-dlp prints errors itself even when quiet; we report them through YouTubeError."""

    def debug(self, msg: str) -> None:
        pass

    def warning(self, msg: str) -> None:
        pass

    def error(self, msg: str) -> None:
        pass


def _cached(cache: Path, vid: str) -> Download | None:
    meta = cache / f"{vid}.json"
    if not meta.exists():
        return None
    info = json.loads(meta.read_text(encoding="utf-8"))
    audio = cache / info["audio"]
    if not audio.exists():
        return None
    return Download(**{**info, "audio": audio, "cached": True})


def download_audio(
    url: str, cache: Path, progress: Callable[[float], None] | None = None
) -> Download:
    """Best audio-only stream of the video (no re-encoding), from the cache when present."""
    cache.mkdir(parents=True, exist_ok=True)
    vid = video_id(url)
    if vid and (hit := _cached(cache, vid)):
        return hit

    def hook(d: dict[str, Any]) -> None:
        if progress and d.get("status") == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate")
            if total:
                progress(float(d.get("downloaded_bytes", 0)) / float(total))

    opts: dict[str, Any] = {
        "format": "bestaudio[ext=m4a]/bestaudio/best",
        "outtmpl": str(cache / "%(id)s.%(ext)s"),
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "progress_hooks": [hook],
        "logger": _SilentLogger(),
    }
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True)
            if info is None:
                raise YouTubeError("YouTube returned no information for this link.")
            audio = Path(ydl.prepare_filename(info))
    except DownloadError as e:
        raise YouTubeError(_friendly(e)) from e
    result = Download(
        id=str(info["id"]),
        title=str(info.get("title") or info["id"]),
        uploader=str(info.get("uploader") or info.get("channel") or ""),
        duration=float(info.get("duration") or 0.0),
        thumbnail=info.get("thumbnail"),
        url=str(info.get("webpage_url") or url),
        audio=audio,
        cached=False,
    )
    meta = {k: v for k, v in asdict(result).items() if k not in ("audio", "cached")}
    meta["audio"] = audio.name
    (cache / f"{result.id}.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    return result


# ------------------------------------------------------------------------ search


@dataclass(frozen=True)
class SearchHit:
    id: str
    title: str
    channel: str
    duration: float
    thumbnail: str
    url: str


Searcher = Callable[[str, int], list[SearchHit]]  # (query, limit) -> hits


def hits_from(info: dict[str, Any] | None) -> list[SearchHit]:
    """Videos of a flat `ytsearch` result: no channels, playlists or live streams."""
    hits = []
    for e in (info or {}).get("entries") or []:
        vid = e.get("id")
        if not isinstance(vid, str) or not re.fullmatch(_ID, vid):
            continue  # a channel or a playlist
        if e.get("live_status") in ("is_live", "is_upcoming") or not e.get("duration"):
            continue
        hits.append(
            SearchHit(
                id=vid,
                title=str(e.get("title") or vid),
                channel=str(e.get("channel") or e.get("uploader") or ""),
                duration=float(e["duration"]),
                thumbnail=f"https://i.ytimg.com/vi/{vid}/mqdefault.jpg",  # 320x180, always there
                url=f"https://www.youtube.com/watch?v={vid}",
            )
        )
    return hits


def search(query: str, limit: int = 12) -> list[SearchHit]:
    """YouTube search through yt-dlp (no API key): one results page, nothing downloaded, ~1 s."""
    opts: dict[str, Any] = {
        "extract_flat": "in_playlist",
        "skip_download": True,
        "quiet": True,
        "no_warnings": True,
        "logger": _SilentLogger(),
    }
    query = " ".join(query.split())
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            # a few extra: live streams and channels are dropped
            info = ydl.extract_info(f"ytsearch{limit + 4}:{query}", download=False)
    except DownloadError as e:
        raise YouTubeError(_friendly(e).replace("download failed", "search failed")) from e
    return hits_from(info)[:limit]
