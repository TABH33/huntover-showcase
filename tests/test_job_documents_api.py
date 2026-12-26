from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api.ai_dependencies import provide_local_provider, provide_writing_local_provider
from app.api.dependencies import (
    provide_company_researcher,
    provide_cover_letter_file,
    provide_letter_writer,
)
from app.core.errors import AiUnavailableError
from app.main import app
from fakes import FakeCompanyResearcher, FakeCoverLetterFile, FakeLetterWriter, FakeLLMProvider

FULL_AD = "We build racing games and need a programmer who ships. " * 12
JOB = {
    "title": "Game Programmer",
    "company": "Example Studio",
    "url": "https://example.com/j/7",
    "description": FULL_AD,
}
PROFILE = {"full_name": "Ada Example", "email": "ada@example.com"}


def test_research_endpoint_returns_company_research(client: TestClient) -> None:
    app.dependency_overrides[provide_company_researcher] = FakeCompanyResearcher
    client.post("/jobs", json=JOB)

    response = client.post("/jobs/1/research")

    assert response.json()["summary"] == "Example Studio makes games"


def test_drafting_stores_the_letter_and_the_file_is_built_on_request(
    client: TestClient, tmp_path: Path
) -> None:
    app.dependency_overrides[provide_letter_writer] = FakeLetterWriter
    app.dependency_overrides[provide_cover_letter_file] = lambda: FakeCoverLetterFile(tmp_path)
    client.put("/profile", json=PROFILE)
    client.post("/jobs", json=JOB)

    drafted = client.post("/jobs/1/cover-letter")
    listed = client.get("/jobs/1/cover-letters").json()
    download = client.get("/jobs/1/cover-letter/file")

    assert (drafted.status_code, drafted.json()["version"]) == (201, 1)
    assert [letter["provider"] for letter in listed] == ["fake-model"]
    assert download.status_code == 200
    assert download.headers["content-type"].endswith("wordprocessingml.document")
    assert "Ada_Example_Example_Studio_Cover_Letter.docx" in download.headers["content-disposition"]


def test_a_stub_ad_that_cannot_be_fetched_is_flagged_and_gets_no_letter(
    client: TestClient,
) -> None:
    app.dependency_overrides[provide_letter_writer] = FakeLetterWriter
    client.put("/profile", json=PROFILE)
    client.post("/jobs", json={**JOB, "description": "stub"})

    drafted = client.post("/jobs/1/cover-letter")

    assert drafted.status_code == 422
    assert client.get("/jobs/1/cover-letters").json() == []
    assert client.get("/jobs/1").json()["thin_ad"] is True


def test_pasting_the_full_ad_clears_the_flag_and_lets_the_letter_be_written(
    client: TestClient, tmp_path: Path
) -> None:
    app.dependency_overrides[provide_letter_writer] = FakeLetterWriter
    client.put("/profile", json=PROFILE)
    client.post("/jobs", json={**JOB, "description": "stub"})
    client.post("/jobs/1/cover-letter")

    pasted = client.put("/jobs/1/ad", json={"description": FULL_AD})

    assert (pasted.json()["thin_ad"], pasted.json()["description"]) == (False, FULL_AD)
    assert client.post("/jobs/1/cover-letter").status_code == 201


def test_downloading_before_drafting_is_not_found(client: TestClient) -> None:
    client.put("/profile", json=PROFILE)
    client.post("/jobs", json=JOB)

    assert client.get("/jobs/1/cover-letter/file").status_code == 404


@pytest.mark.parametrize("action", ["research", "cover-letter"])
def test_ai_endpoints_are_unavailable_when_the_local_model_is_down(
    client: TestClient, action: str
) -> None:
    unreachable = FakeLLMProvider(
        outcomes=[AiUnavailableError("the local model server is not reachable")]
    )
    app.dependency_overrides[provide_local_provider] = lambda: unreachable
    app.dependency_overrides[provide_writing_local_provider] = lambda: unreachable
    client.put("/profile", json=PROFILE)
    client.post("/jobs", json=JOB)

    assert client.post(f"/jobs/1/{action}").status_code == 503
