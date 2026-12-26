from fastapi.testclient import TestClient

WAITING = {
    "title": "Game Programmer",
    "company": "Example Studio",
    "url": "https://example.com/jobs/7",
    "status": "needs_action",
    "next_step": "Submit on SEEK",
}


def test_action_center_lists_applications_that_need_action(client: TestClient) -> None:
    client.post("/applications", json=WAITING)
    client.post("/applications", json={**WAITING, "status": "applied"})

    pending = client.get("/action-center").json()

    assert [item["reason"] for item in pending] == ["Submit on SEEK"]


def test_action_without_next_step_gets_a_default_reason(client: TestClient) -> None:
    client.post("/applications", json={**WAITING, "next_step": ""})

    pending = client.get("/action-center").json()

    assert pending[0]["reason"] == "Needs your action."


def test_action_center_is_empty_when_nothing_waits(client: TestClient) -> None:
    assert client.get("/action-center").json() == []
