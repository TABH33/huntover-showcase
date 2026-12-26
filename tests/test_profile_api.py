from fastapi.testclient import TestClient

PROFILE = {
    "full_name": "Ada Example",
    "email": "ada@example.com",
    "phone": "",
    "location": "Sydney",
    "summary": "",
    "skills": ["python"],
    "target_roles": ["backend engineer"],
    "target_locations": ["Sydney"],
    "linkedin": "",
    "github": "",
    "portfolio": "",
    "work_rights": "",
    "has_full_work_rights": False,
    "is_citizen_or_resident": False,
    "sponsorship_answer": "",
    "background": "",
    "cv_file": "",
    "previous_cv_file": "",
}


def test_get_profile_is_not_found_before_first_save(client: TestClient) -> None:
    response = client.get("/profile")

    assert response.status_code == 404


def test_put_profile_stores_and_returns_the_profile(client: TestClient) -> None:
    response = client.put("/profile", json=PROFILE)

    assert response.status_code == 200
    assert response.json() == PROFILE


def test_get_profile_returns_the_stored_profile(client: TestClient) -> None:
    client.put("/profile", json=PROFILE)

    assert client.get("/profile").json() == PROFILE


def test_put_profile_updates_the_single_stored_profile(client: TestClient) -> None:
    client.put("/profile", json=PROFILE)
    client.put("/profile", json={**PROFILE, "location": "Melbourne"})

    assert client.get("/profile").json()["location"] == "Melbourne"
