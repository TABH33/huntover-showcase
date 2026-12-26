import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app.api.job_dependencies import provide_run_launcher
from app.core.config import Settings
from app.main import app


def use_settings(monkeypatch: pytest.MonkeyPatch, **fields: object) -> None:
    settings = Settings(_env_file=None, google_oauth_client_file="/missing/client.json", **fields)
    monkeypatch.setattr("app.api.mail_dependencies.load_settings", lambda: settings)


def test_status_lists_only_gmail_while_outlook_is_disabled(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    use_settings(monkeypatch)
    statuses = {item["provider"]: item for item in client.get("/mail/status").json()}

    assert set(statuses) == {"gmail"}
    assert not statuses["gmail"]["connected"]
    assert any("Google OAuth client file" in item for item in statuses["gmail"]["missing"])


def test_outlook_appears_and_explains_its_setup_when_enabled(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    use_settings(monkeypatch, outlook_enabled=True, secret_key=Fernet.generate_key().decode())

    response = client.post("/mail/connect/outlook")

    assert response.status_code == 409
    assert "MS_CLIENT_ID" in response.json()["detail"]


def test_connecting_a_disabled_provider_is_not_found(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    use_settings(monkeypatch)
    assert client.post("/mail/connect/outlook").status_code == 404


def test_connecting_an_unknown_provider_is_not_found(client: TestClient) -> None:
    assert client.post("/mail/connect/yahoo").status_code == 404


class RecordingLauncher:
    def __init__(self) -> None:
        self.launched: list[str] = []

    def launch(self, run_id: str, max_messages: int | None) -> None:
        self.launched.append(run_id)


def test_starting_a_sync_returns_a_run_id_at_once(client: TestClient) -> None:
    launcher = RecordingLauncher()
    app.dependency_overrides[provide_run_launcher] = lambda: launcher

    response = client.post("/mail/sync")

    assert response.status_code == 202
    run = response.json()
    assert run["status"] == "queued"
    assert launcher.launched == [run["id"]]
    assert client.get(f"/mail/sync/{run['id']}").json()["status"] == "queued"


def test_starting_again_while_a_run_is_active_returns_that_run(client: TestClient) -> None:
    launcher = RecordingLauncher()
    app.dependency_overrides[provide_run_launcher] = lambda: launcher

    first = client.post("/mail/sync").json()
    second = client.post("/mail/sync").json()

    assert second["id"] == first["id"]
    assert len(launcher.launched) == 1


def test_an_unknown_run_is_not_found(client: TestClient) -> None:
    assert client.get("/mail/sync/nope").status_code == 404


def test_rematching_an_empty_review_list_resolves_nothing(client: TestClient) -> None:
    assert client.post("/applications/review/rematch").json() == {"resolved": 0}


def test_the_review_list_starts_empty(client: TestClient) -> None:
    response = client.get("/applications/review")

    assert response.status_code == 200
    assert response.json() == []


def test_a_callback_with_an_unknown_state_is_rejected(client: TestClient) -> None:
    response = client.get("/mail/callback/gmail", params={"state": "nope", "code": "x"})

    assert response.status_code == 502
