from fastapi.testclient import TestClient

NEW_APPLICATION = {
    "title": "Backend Engineer",
    "company": "Example Pty",
    "url": "https://example.com/jobs/1",
    "source": "seek",
    "status": "applied",
    "next_step": "Wait for reply",
    "follow_up_on": "2027-01-10",
}


def test_recording_an_application_returns_it_with_an_identifier(client: TestClient) -> None:
    response = client.post("/applications", json=NEW_APPLICATION)

    assert response.status_code == 201
    assert response.json()["id"] == 1
    assert response.json()["company"] == "Example Pty"


def test_application_marked_applied_gets_an_applied_date(client: TestClient) -> None:
    response = client.post("/applications", json=NEW_APPLICATION)

    assert response.json()["applied_at"] is not None


def test_listing_can_be_filtered_by_status(client: TestClient) -> None:
    client.post("/applications", json=NEW_APPLICATION)
    client.post("/applications", json={**NEW_APPLICATION, "status": "rejected"})

    response = client.get("/applications", params={"status": "rejected"})

    assert [item["status"] for item in response.json()] == ["rejected"]


def test_status_change_is_stored(client: TestClient) -> None:
    client.post("/applications", json=NEW_APPLICATION)

    response = client.patch("/applications/1/status", json={"status": "interview"})

    assert response.json()["status"] == "interview"


def test_unknown_application_returns_not_found(client: TestClient) -> None:
    assert client.get("/applications/42").status_code == 404
    assert client.patch("/applications/42/status", json={"status": "closed"}).status_code == 404


def test_history_endpoint_lists_status_changes_in_order(client: TestClient) -> None:
    client.post("/applications", json={"title": "Dev", "company": "Example Pty"})
    client.patch("/applications/1/status", json={"status": "applied", "note": "Sent by email"})

    history = client.get("/applications/1/history").json()

    assert [event["to_status"] for event in history] == ["needs_action", "applied"]
    assert history[1]["source"] == "manual"
    assert history[1]["note"] == "Sent by email"


def test_patching_an_application_updates_its_details(client: TestClient) -> None:
    client.post("/applications", json={"title": "Dev", "company": "Example Pty"})

    response = client.patch("/applications/1", json={"contact_email": "jobs@example.com"})

    assert response.json()["contact_email"] == "jobs@example.com"
