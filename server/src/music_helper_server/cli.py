"""`mh`: command line for the analysis pipeline. Subcommands are added by later stories (B6: analyze)."""

import argparse
import sys

from music_helper_server import __version__
from music_helper_server.config import get_settings
from music_helper_server.gpu import device_info


def _info(_: argparse.Namespace) -> int:
    dev = device_info()
    settings = get_settings()
    print(f"music-helper-server {__version__}")
    print(f"torch {dev.torch_version}, device {dev.device}" + (f" ({dev.gpu})" if dev.gpu else ""))
    print(f"data dir {settings.data_dir}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="mh", description="Music Helper analysis tools")
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("info", help="versions, compute device and data folder").set_defaults(func=_info)
    args = parser.parse_args(argv)
    result: int = args.func(args)
    return result


if __name__ == "__main__":
    sys.exit(main())
