"""The web app's copy of the chord vocabulary (web/src/music/vocab.json) matches the server's."""

import json
from pathlib import Path

from music_helper_server.pipeline.vocab import web_tables, web_tables_json

WEB_VOCAB = Path(__file__).resolve().parents[2] / "web" / "src" / "music" / "vocab.json"


def test_web_vocab_matches_the_server() -> None:
    regen = "uv run --directory server python -m music_helper_server.pipeline.vocab"
    assert WEB_VOCAB.exists(), f"missing {WEB_VOCAB}: {regen} > web/src/music/vocab.json"
    assert json.loads(WEB_VOCAB.read_text(encoding="utf-8")) == json.loads(
        json.dumps(web_tables())
    ), f"stale {WEB_VOCAB}: {regen} > web/src/music/vocab.json"
    assert WEB_VOCAB.read_text(encoding="utf-8") == web_tables_json()
