from fastapi.testclient import TestClient

from app.api.ai_dependencies import provide_local_provider
from app.api.dependencies import provide_fit_scorer
from app.core.errors import AiUnavailableError
from app.main import app
from fakes import FakeFitScorer, FakeLLMProvider

JOB = {
    "title": "Game Programmer",
    "company": "Example Studio",
    "url": "https://example.com/jobs/7",
    "source": "seek",
    "description": "C++ and Unreal",
}
PROFILE = {"full_name": "Ada Example", "email": "ada@example.com", "skills": ["c++"]}


def test_added_job_is_listed_without_a_score(client: TestClient) -> None:
    client.post("/jobs", json=JOB)

    jobs = client.get("/jobs").json()

    assert [(job["title"], job["fit_score"]) for job in jobs] == [("Game Programmer", None)]


def test_adding_the_same_link_twice_conflicts(client: TestClient) -> None:
    client.post("/jobs", json=JOB)

    assert client.post("/jobs", json=JOB).status_code == 409


def test_unknown_job_returns_not_found(client: TestClient) -> None:
    assert client.get("/jobs/42").status_code == 404


def test_scoring_stores_the_score_on_the_job(client: TestClient) -> None:
    app.dependency_overrides[provide_fit_scorer] = FakeFitScorer
    client.put("/profile", json=PROFILE)
    client.post("/jobs", json={**JOB, "description": "Build services in Python. " * 30})

    response = client.post("/jobs/1/score")

    assert response.json()["score"] == 82
    assert client.get("/jobs/1").json()["fit_score"] == 82


def test_a_title_only_job_is_capped_at_seventy(client: TestClient) -> None:
    app.dependency_overrides[provide_fit_scorer] = FakeFitScorer
    client.put("/profile", json=PROFILE)
    client.post("/jobs", json={**JOB, "description": ""})

    response = client.post("/jobs/1/score")

    assert response.json()["score"] == 70


def test_scoring_is_unavailable_when_the_local_model_is_down(client: TestClient) -> None:
    app.dependency_overrides[provide_local_provider] = lambda: FakeLLMProvider(
        outcomes=[AiUnavailableError("the local model server is not reachable")]
    )
    client.put("/profile", json=PROFILE)
    client.post("/jobs", json=JOB)

    assert client.post("/jobs/1/score").status_code == 503


def test_training_programs_are_hidden_from_the_list_unless_requested(client: TestClient) -> None:
    client.post("/jobs", json={**JOB, "title": "Start your Tech Career - Junior", "url": ""})
    client.post("/jobs", json=JOB)

    assert [job["title"] for job in client.get("/jobs").json()] == ["Game Programmer"]
    shown = client.get("/jobs", params={"include_excluded": True}).json()
    assert [job["excluded_reason"] for job in shown] == ["training program", ""]


def test_existing_training_programs_can_be_flagged(client: TestClient) -> None:
    assert client.post("/jobs/exclude-training-programs").json() == {"excluded": 0}
