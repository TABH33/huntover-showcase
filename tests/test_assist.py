from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api.dependencies import (
    provide_company_researcher,
    provide_cover_letter_file,
    provide_cv_store,
    provide_fit_scorer,
    provide_letter_writer,
)
from app.core.assisted_apply import assisted_apply_url, split_name
from app.main import app
from fakes import FakeCompanyResearcher, FakeCoverLetterFile, FakeFitScorer, FakeLetterWriter

LEVER_URL = "https://jobs.lever.co/example/49b7579a-729e-44a9-b6c2-e8b95847708d"
FULL_AD = "We build tools for developers and need a software developer who ships. " * 10
PROFILE = {
    "full_name": "Ada Augusta Lovelace Example",
    "email": "ada@example.com",
    "phone": "0400 000 000",
    "location": "Sydney NSW",
    "linkedin": "linkedin.example/in/ada",
    "github": "https://github.example/ada",
    "portfolio": "https://ada.example",
    "skills": ["software", "developer", "tools"],
    "target_roles": ["software developer"],
}


class InMemoryCvStore:
    def read(self, stored_name: str) -> bytes:
        return b"%PDF-1.4 fictional cv"


@pytest.mark.parametrize(
    ("job_url", "expected"),
    [
        (LEVER_URL, f"{LEVER_URL}/apply#huntover=7"),
        (
            "https://jobs.ashbyhq.com/acme/abc-123",
            "https://jobs.ashbyhq.com/acme/abc-123/application#huntover=7",
        ),
        (
            "https://apply.workable.com/acme/j/ABC123/",
            "https://apply.workable.com/acme/j/ABC123/apply#huntover=7",
        ),
        (
            "https://job-boards.greenhouse.io/acme/jobs/555",
            "https://job-boards.greenhouse.io/acme/jobs/555#huntover=7",
        ),
        ("https://jobs.lever.co/example", ""),
        ("https://www.seek.com.au/job/123", ""),
    ],
)
def test_the_form_link_is_built_per_board_and_empty_for_unsupported_sites(
    job_url: str, expected: str
) -> None:
    assert assisted_apply_url(job_url, 7) == expected


def test_a_name_is_split_into_first_and_last() -> None:
    assert split_name("Ada Augusta Lovelace Example") == ("Ada", "Example")
    assert split_name("Ada") == ("Ada", "")


@pytest.fixture
def assist(client: TestClient, tmp_path: Path) -> TestClient:
    app.dependency_overrides[provide_fit_scorer] = FakeFitScorer
    app.dependency_overrides[provide_letter_writer] = FakeLetterWriter
    app.dependency_overrides[provide_company_researcher] = FakeCompanyResearcher
    app.dependency_overrides[provide_cover_letter_file] = lambda: FakeCoverLetterFile(tmp_path)
    app.dependency_overrides[provide_cv_store] = InMemoryCvStore
    client.put("/profile", json={**PROFILE, "cv_file": "1/cv.pdf"})
    return client


def create_job(client: TestClient) -> int:
    job = {"title": "Software Developer", "company": "Example", "description": FULL_AD}
    job_id = client.post("/jobs", json={**job, "url": LEVER_URL}).json()["id"]
    client.post("/jobs/score-new")
    return job_id


def test_the_assist_pack_carries_the_applicant_letter_and_links(assist: TestClient) -> None:
    job_id = create_job(assist)
    assist.post(f"/jobs/{job_id}/cover-letter")

    pack = assist.get(f"/assist/jobs/{job_id}").json()

    assert pack["apply_url"] == f"{LEVER_URL}/apply#huntover={job_id}"
    assert pack["applicant"]["first_name"] == "Ada"
    assert pack["applicant"]["github"] == "https://github.example/ada"
    assert pack["applicant"]["linkedin"] == "https://linkedin.example/in/ada"
    assert pack["cover_letter"] != ""
    assert pack["cover_letter_file_url"] == f"/jobs/{job_id}/cover-letter/file"
    assert pack["cv_filename"] == "Ada_Example_CV.pdf"


def test_the_cv_is_served_for_the_extension_to_attach(assist: TestClient) -> None:
    response = assist.get("/assist/cv")

    assert response.headers["content-type"] == "application/pdf"
    assert response.content.startswith(b"%PDF")


def test_ready_cards_for_supported_boards_carry_the_assist_link(assist: TestClient) -> None:
    job_id = create_job(assist)

    item = assist.get("/action-center").json()[0]

    assert item["assist_url"] == f"{LEVER_URL}/apply#huntover={job_id}"


def test_an_unknown_job_has_no_assist_pack(assist: TestClient) -> None:
    assert assist.get("/assist/jobs/9999").status_code == 404
