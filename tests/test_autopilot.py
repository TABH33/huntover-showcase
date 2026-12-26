from fastapi.testclient import TestClient
from sqlmodel import Session

from app.db.users import ensure_user
from app.modules.autopilot import AutopilotSwitch, SqlAutopilotStore, list_running_users


def test_autopilot_starts_running(client: TestClient) -> None:
    status = client.get("/autopilot").json()

    assert status == {"paused": False, "paused_at": None}


def test_pausing_and_resuming_are_remembered_by_the_server(client: TestClient) -> None:
    paused = client.post("/autopilot/pause").json()
    after_pause = client.get("/autopilot").json()
    resumed = client.post("/autopilot/resume").json()

    assert paused["paused"] is True
    assert after_pause["paused_at"] == paused["paused_at"]
    assert resumed == {"paused": False, "paused_at": None}


def test_pausing_twice_keeps_the_first_pause_time(client: TestClient) -> None:
    first = client.post("/autopilot/pause").json()
    second = client.post("/autopilot/pause").json()

    assert second["paused_at"] == first["paused_at"]


def test_resuming_when_running_changes_nothing(client: TestClient) -> None:
    assert client.post("/autopilot/resume").json()["paused"] is False


def test_only_the_paused_user_is_skipped_by_scheduled_work(session: Session) -> None:
    for user_id in (1, 2, 3):
        ensure_user(session, user_id)
    AutopilotSwitch(SqlAutopilotStore(session, 2)).pause()

    assert list_running_users(session, [1, 2, 3]) == [1, 3]
    assert AutopilotSwitch(SqlAutopilotStore(session, 1)).is_paused() is False
