from fastapi.testclient import TestClient

from music_helper_server.app import create_app
from music_helper_server.cli import main


def test_health_reports_status_and_device() -> None:
    client = TestClient(create_app(), base_url="http://127.0.0.1")
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert isinstance(body["cuda"], bool)
    assert (body["gpu"] is None) == (not body["cuda"])
    assert body["host"]


def test_cli_info_runs() -> None:
    assert main(["info"]) == 0
