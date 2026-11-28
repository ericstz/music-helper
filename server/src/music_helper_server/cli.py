"""`mh`: command line for the analysis pipeline.

mh info                                  versions, compute device, data folder
mh analyze <youtube link | audio file>   download if needed, analyze, print the chord sheet,
                                         write the Analysis JSON
mh monitor                               window to start / stop the server and watch it
"""

import argparse
import json
import sys
import time
from pathlib import Path

from music_helper_server import __version__
from music_helper_server.config import get_settings


def _info(_: argparse.Namespace) -> int:
    from music_helper_server.gpu import device_info  # torch: slow to import

    dev = device_info()
    settings = get_settings()
    print(f"music-helper-server {__version__}")
    print(f"torch {dev.torch_version}, device {dev.device}" + (f" ({dev.gpu})" if dev.gpu else ""))
    print(f"data dir {settings.data_dir}")
    return 0


def _analyze(args: argparse.Namespace) -> int:
    # heavy imports here so `mh info` / `mh --help` stay fast
    from music_helper_server.pipeline.analysis import Analyzer
    from music_helper_server.pipeline.chords import decode_audio
    from music_helper_server.sheet import chord_sheet, summary
    from music_helper_server.sources.youtube import YouTubeError, download_audio, is_youtube

    settings = get_settings()
    timings: dict[str, float] = {}
    source: str = args.source
    t0 = time.perf_counter()
    if is_youtube(source):

        def show(frac: float) -> None:
            print(f"\r  downloading {frac:4.0%}", end="", file=sys.stderr, flush=True)

        try:
            dl = download_audio(source, settings.data_dir / "youtube", progress=show)
        except YouTubeError as e:
            print(f"error: {e}", file=sys.stderr)
            return 2
        if not dl.cached:
            print(file=sys.stderr)
        audio, title, song_id = dl.audio, f"{dl.title} ({dl.uploader})", dl.id
        timings["download" + (" (cached)" if dl.cached else "")] = time.perf_counter() - t0
    else:
        audio = Path(source)
        if not audio.is_file():
            print(f"error: not a YouTube link or an existing file: {source}", file=sys.stderr)
            return 2
        title, song_id = audio.name, audio.stem
    t = time.perf_counter()
    try:
        wav = decode_audio(audio)
    except RuntimeError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    timings["decode"] = time.perf_counter() - t
    t = time.perf_counter()
    analyzer = Analyzer(settings, device=args.device)
    timings["load models"] = time.perf_counter() - t
    result = analyzer.analyze(wav, timings)

    out = Path(args.out) if args.out else settings.data_dir / "analyses" / f"{song_id}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(result.model_dump_json(indent=1), encoding="utf-8")

    if args.json:
        print(json.dumps(json.loads(result.model_dump_json()), indent=1))
        return 0
    print(title)
    print(summary(result))
    print("timing: " + ", ".join(f"{k} {v:.2f} s" for k, v in timings.items()))
    print(f"saved {out}\n")
    print(chord_sheet(result, simple=args.simple, max_bars=args.bars))
    return 0


def _monitor(args: argparse.Namespace) -> int:
    from music_helper_server.monitor.window import main as monitor_main

    return monitor_main(["--write-icon", args.write_icon] if args.write_icon else [])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="mh", description="Music Helper analysis tools")
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("info", help="versions, compute device and data folder").set_defaults(func=_info)
    an = sub.add_parser(
        "analyze", help="chords, beats, bars and key of a YouTube link or audio file"
    )
    an.add_argument(
        "source", help="YouTube link (or text containing one) or path to an audio/video file"
    )
    an.add_argument(
        "--out", help="where to write the Analysis JSON (default: data dir/analyses/<id>.json)"
    )
    an.add_argument(
        "--json", action="store_true", help="print the Analysis JSON instead of the sheet"
    )
    an.add_argument("--simple", action="store_true", help="major/minor chords only (Simplify)")
    an.add_argument("--bars", type=int, default=None, help="print only the first N bars")
    an.add_argument(
        "--device", choices=["cpu", "cuda"], default=None, help="default: cuda if available"
    )
    an.set_defaults(func=_analyze)
    mon = sub.add_parser("monitor", help="window to start / stop the server and watch it")
    mon.add_argument("--write-icon", metavar="ICO", help="write the app icon (.ico) and exit")
    mon.set_defaults(func=_monitor)
    args = parser.parse_args(argv)
    result: int = args.func(args)
    return result


if __name__ == "__main__":
    sys.exit(main())
