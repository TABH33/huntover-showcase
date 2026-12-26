from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.adapters.fit_scoring import FitScore
from app.api.ai_dependencies import provide_ai_service
from app.api.dependencies import (
    provide_company_researcher,
    provide_cover_letter_file,
    provide_fit_scorer,
    provide_follow_up_writer,
    provide_letter_writer,
    provide_page_fetcher,
)
from app.core.errors import AiReplyError, ReviewItemNotFoundError
from app.main import app
from app.modules.action_center import ReviewActions
from app.modules.email_watcher import ReviewItem, ReviewQueue
from app.modules.tracker import TrackerService
from fakes import (
    FakeCompanyResearcher,
    FakeCoverLetterFile,
    FakeFitScorer,
    FakeFollowUpWriter,
    FakeLetterWriter,
    FakePageFetcher,
    FakeTaskAi,
    InMemoryApplicationRepository,
    InMemoryMailLedger,
)

FULL_AD = "We build tools for developers and need a software developer who ships. " * 10
PROFILE = {
    "full_name": "Ada Example",
    "email": "ada@example.com",
    "has_full_work_rights": True,
    "skills": ["software", "developer", "tools"],
    "target_roles": ["software developer"],
}
STUB_JOB = {"title": "Software Developer", "company": "Example Studio", "description": "stub"}
FULL_JOB = {**STUB_JOB, "company": "Full Ad Studio", "description": FULL_AD}


class LowScorer:
    def score(self, profile_text: str, job_text: str) -> FitScore:
        return FitScore(score=20, reasons=["Weak match"], missing_skills=[])


class BrokenLetterWriter:
    def write_letter(self, profile_text: str, job_text: str):
        raise AiReplyError("the model returned nothing")


@pytest.fixture
def ready(client: TestClient, tmp_path: Path) -> TestClient:
    app.dependency_overrides[provide_fit_scorer] = FakeFitScorer
    app.dependency_overrides[provide_letter_writer] = FakeLetterWriter
    app.dependency_overrides[provide_company_researcher] = FakeCompanyResearcher
    app.dependency_overrides[provide_cover_letter_file] = lambda: FakeCoverLetterFile(tmp_path)
    app.dependency_overrides[provide_follow_up_writer] = FakeFollowUpWriter
    app.dependency_overrides[provide_ai_service] = lambda: FakeTaskAi("")
    client.put("/profile", json=PROFILE)
    return client


def add_scored_job(client: TestClient, job: dict) -> int:
    created = client.post("/jobs", json=job).json()["id"]
    client.post("/jobs/score-new")
    return created


def kinds(client: TestClient) -> list[str]:
    return [item["kind"] for item in client.get("/action-center").json()]


def test_a_title_only_job_is_not_queued_until_the_resolver_has_run_and_a_letter_exists(
    ready: TestClient,
) -> None:
    job_id = add_scored_job(ready, STUB_JOB)
    app.dependency_overrides[provide_page_fetcher] = lambda: FakePageFetcher({})

    assert kinds(ready) == []
    ready.post(f"/resolver/jobs/{job_id}")
    assert kinds(ready) == []
    ready.post(f"/jobs/{job_id}/title-based-letter")
    item = ready.get("/action-center").json()[0]

    assert (item["kind"], item["job_id"], item["score"]) == ("quick_apply", job_id, 70)
    assert "title-based" in item["reason"]
    assert item["letter_ready"] is True


def test_a_full_ad_job_without_a_letter_asks_for_one(ready: TestClient) -> None:
    add_scored_job(ready, FULL_JOB)

    item = ready.get("/action-center").json()[0]

    assert (item["kind"], item["letter_ready"]) == ("ready_to_apply", False)


def test_a_job_with_a_letter_is_ready_with_copy_blocks_and_the_word_file(ready: TestClient) -> None:
    job_id = add_scored_job(ready, FULL_JOB)
    ready.post(f"/jobs/{job_id}/cover-letter")

    item = ready.get("/action-center").json()[0]
    labels = [block["label"] for block in item["blocks"]]

    assert item["letter_ready"] is True
    assert labels[0].startswith("Cover letter")
    assert "Do you have the right to work in Australia?" in labels
    assert item["downloads"][0]["url"] == f"/jobs/{job_id}/cover-letter/file"


def test_jobs_with_letters_come_before_jobs_without(ready: TestClient) -> None:
    add_scored_job(ready, FULL_JOB)
    second = add_scored_job(ready, {**FULL_JOB, "company": "Second Studio"})
    ready.post(f"/jobs/{second}/cover-letter")

    items = ready.get("/action-center").json()

    assert [item["job_id"] for item in items][0] == second


def test_pasting_a_full_ad_scores_the_job_and_writes_the_letter(ready: TestClient) -> None:
    job_id = add_scored_job(ready, STUB_JOB)

    result = ready.post(f"/action-center/jobs/{job_id}/ad", json={"description": FULL_AD}).json()

    assert (result["fit"]["score"], result["qualifies"]) == (82, True)
    assert result["letter"]["version"] == 1
    assert result["job"]["thin_ad"] is False
    assert kinds(ready) == ["ready_to_apply"]


def test_a_pasted_ad_that_is_still_a_stub_is_refused(ready: TestClient) -> None:
    job_id = add_scored_job(ready, STUB_JOB)

    response = ready.post(f"/action-center/jobs/{job_id}/ad", json={"description": "too short"})

    assert response.status_code == 422
    assert ready.get(f"/jobs/{job_id}").json()["description"] == "stub"


def test_a_pasted_ad_below_the_threshold_gets_no_letter(ready: TestClient) -> None:
    app.dependency_overrides[provide_fit_scorer] = LowScorer
    job_id = add_scored_job(ready, STUB_JOB)

    result = ready.post(f"/action-center/jobs/{job_id}/ad", json={"description": FULL_AD}).json()

    assert (result["qualifies"], result["letter"]) == (False, None)
    assert ready.get(f"/jobs/{job_id}/cover-letters").json() == []


def test_a_letter_failure_keeps_the_saved_ad_and_reports_the_problem(ready: TestClient) -> None:
    app.dependency_overrides[provide_letter_writer] = BrokenLetterWriter
    job_id = add_scored_job(ready, STUB_JOB)

    response = ready.post(f"/action-center/jobs/{job_id}/ad", json={"description": FULL_AD})

    assert response.status_code == 200
    assert "returned nothing" in response.json()["problem"]
    assert ready.get(f"/jobs/{job_id}").json()["description"] == FULL_AD.strip()


def test_marking_a_job_applied_creates_a_linked_application_with_a_follow_up_date(
    ready: TestClient,
) -> None:
    job_id = add_scored_job(ready, FULL_JOB)

    application = ready.post(f"/action-center/jobs/{job_id}/applied").json()

    expected = (datetime.now(UTC) + timedelta(days=10)).date().isoformat()
    assert (application["job_id"], application["status"]) == (job_id, "applied")
    assert application["follow_up_on"] == expected
    assert application["applied_at"] is not None
    assert (
        ready.get(f"/applications/{application['id']}/history").json()[0]["to_status"] == "applied"
    )


def test_an_applied_job_leaves_the_queue_and_is_not_recommended_again(ready: TestClient) -> None:
    job_id = add_scored_job(ready, FULL_JOB)

    ready.post(f"/action-center/jobs/{job_id}/applied")

    assert kinds(ready) == []
    assert len(ready.get("/applications").json()) == 1


def test_marking_applied_moves_a_waiting_application_instead_of_duplicating_it(
    ready: TestClient,
) -> None:
    job_id = add_scored_job(ready, FULL_JOB)
    waiting = ready.post(
        "/applications",
        json={"job_id": job_id, "title": "x", "company": "y", "status": "needs_action"},
    ).json()

    application = ready.post(f"/action-center/jobs/{job_id}/applied").json()

    assert (application["id"], application["status"]) == (waiting["id"], "applied")
    assert len(ready.get("/applications").json()) == 1


def test_a_pinned_job_is_listed_before_everything_else_including_employer_activity(
    ready: TestClient,
) -> None:
    application = ready.post(
        "/applications", json={"title": "Dev", "company": "Studio", "status": "applied"}
    ).json()
    ready.patch(
        f"/applications/{application['id']}",
        json={"employer_activity_at": datetime.now(UTC).isoformat(), "next_step": "Reply"},
    )
    job_id = add_scored_job(ready, FULL_JOB)

    ready.put(f"/jobs/{job_id}/pin")
    pinned_first = ready.get("/action-center").json()[0]
    ready.delete(f"/jobs/{job_id}/pin")

    assert (pinned_first["job_id"], pinned_first["pinned"]) == (job_id, True)
    assert ready.get("/action-center").json()[0]["kind"] == "employer_activity"


def history_notes(client: TestClient, application_id: int) -> list[str]:
    return [event["note"] for event in client.get(f"/applications/{application_id}/history").json()]


def test_a_job_without_a_letter_can_be_marked_applied_and_says_so_in_the_history(
    ready: TestClient,
) -> None:
    job_id = add_scored_job(ready, FULL_JOB)

    application = ready.post(f"/action-center/jobs/{job_id}/applied").json()

    assert application["status"] == "applied"
    assert history_notes(ready, application["id"]) == [
        "Applied without a letter (marked from the Action Center)"
    ]
    assert job_id not in [item["job_id"] for item in ready.get("/action-center").json()]


def test_a_job_with_a_letter_is_marked_with_the_usual_note(ready: TestClient) -> None:
    job_id = add_scored_job(ready, FULL_JOB)
    ready.post(f"/jobs/{job_id}/cover-letter")

    application = ready.post(f"/action-center/jobs/{job_id}/applied").json()

    assert history_notes(ready, application["id"]) == ["Marked as applied from the Action Center"]


def test_undoing_a_fresh_mark_returns_the_job_to_the_queue(ready: TestClient) -> None:
    job_id = add_scored_job(ready, FULL_JOB)
    ready.post(f"/action-center/jobs/{job_id}/applied")

    undone = ready.delete(f"/action-center/jobs/{job_id}/applied")

    assert undone.status_code == 204
    assert ready.get("/applications").json() == []
    assert job_id in [item["job_id"] for item in ready.get("/action-center").json()]


def test_a_mark_cannot_be_undone_once_the_application_has_moved_on(ready: TestClient) -> None:
    job_id = add_scored_job(ready, FULL_JOB)
    application = ready.post(f"/action-center/jobs/{job_id}/applied").json()
    ready.patch(f"/applications/{application['id']}/status", json={"status": "interview"})

    refused = ready.delete(f"/action-center/jobs/{job_id}/applied")

    assert refused.status_code >= 400
    assert len(ready.get("/applications").json()) == 1


def test_employer_activity_is_listed_first_and_cleared_once_handled(ready: TestClient) -> None:
    add_scored_job(ready, STUB_JOB)
    application = ready.post(
        "/applications", json={"title": "Dev", "company": "Studio", "status": "applied"}
    ).json()
    ready.patch(
        f"/applications/{application['id']}",
        json={"employer_activity_at": datetime.now(UTC).isoformat(), "next_step": "Reply to Sam"},
    )

    first = ready.get("/action-center").json()[0]
    ready.post(f"/action-center/applications/{application['id']}/handled")

    assert (first["kind"], first["reason"]) == ("employer_activity", "Reply to Sam")
    assert "employer_activity" not in kinds(ready)


def test_a_follow_up_draft_appears_with_copy_ready_subject_and_email(ready: TestClient) -> None:
    old = (datetime.now(UTC) - timedelta(days=12)).isoformat()
    ready.post(
        "/applications",
        json={
            "title": "Dev",
            "company": "Studio",
            "status": "applied",
            "applied_at": old,
            "contact_email": "hr@example.com",
        },
    )
    ready.post("/follow-ups/draft-due")

    item = ready.get("/action-center").json()[0]

    assert item["kind"] == "follow_up"
    assert [block["label"] for block in item["blocks"]] == ["To", "Subject", "Email"]
    assert "No reply after 12 days" in item["reason"]


def test_an_assessment_card_carries_the_deadline_and_link_and_no_mark_applied_path(
    ready: TestClient,
) -> None:
    created = ready.post(
        "/applications",
        json={"title": "Graduate Engineer", "company": "Zentra", "status": "applied"},
    ).json()
    ready.patch(
        f"/applications/{created['id']}",
        json={"due_on": "2026-12-30", "action_url": "https://assess.example/start"},
    )
    ready.patch(f"/applications/{created['id']}/status", json={"status": "assessment"})

    item = ready.get("/action-center").json()[0]

    assert (item["kind"], item["due_on"]) == ("assessment", "2026-12-30")
    assert item["url"] == "https://assess.example/start"
    assert item["application_id"] == created["id"]


def test_an_assessment_marked_done_moves_to_waiting_and_leaves_the_queue(ready: TestClient) -> None:
    created = ready.post(
        "/applications", json={"title": "Dev", "company": "Studio", "status": "assessment"}
    ).json()

    ready.patch(f"/applications/{created['id']}/status", json={"status": "waiting"})

    assert kinds(ready) == []


def test_an_interview_shows_in_the_queue_only_once_it_has_a_date(ready: TestClient) -> None:
    created = ready.post(
        "/applications", json={"title": "Dev", "company": "Studio", "status": "interview"}
    ).json()
    assert kinds(ready) == []

    ready.patch(f"/applications/{created['id']}", json={"due_on": "2026-12-31"})

    assert kinds(ready) == ["upcoming"]


def test_employer_activity_shows_the_latest_message_text(ready: TestClient) -> None:
    created = ready.post(
        "/applications", json={"title": "Dev", "company": "Studio", "status": "applied"}
    ).json()
    ready.patch(
        f"/applications/{created['id']}",
        json={
            "employer_activity_at": "2026-12-24T01:00:00Z",
            "activity_sender": "sam@studio.example",
            "activity_excerpt": "Thanks for applying.\nWe will be in touch.",
        },
    )

    block = ready.get("/action-center").json()[0]["blocks"][0]

    assert block["label"] == "Latest message from sam@studio.example, 24 Dec"
    assert block["text"] == "Thanks for applying.\nWe will be in touch."


def build_review_actions() -> tuple[ReviewActions, ReviewQueue, TrackerService]:
    ledger = InMemoryMailLedger()
    ledger.review.append(
        _review_item(1, company="Example Studio", role="Junior Developer"),
    )
    tracker = TrackerService(InMemoryApplicationRepository())
    queue = ReviewQueue(ledger)
    return ReviewActions(queue, tracker), queue, tracker


def _review_item(item_id: int, company: str, role: str):
    return ReviewItem(
        id=item_id,
        provider="gmail",
        sender="jobs@example.com",
        subject="Application received",
        excerpt="Thanks for applying",
        category="application_received",
        company_hint=company,
        role_hint=role,
        received_at=datetime(2026, 12, 20, tzinfo=UTC),
    )


def test_tracking_a_review_email_creates_an_applied_application_and_clears_the_item() -> None:
    actions, queue, tracker = build_review_actions()

    application = actions.track(1)

    assert (application.company, application.status.value) == ("Example Studio", "applied")
    assert queue.list_items() == []
    assert len(tracker.list_applications(None)) == 1


def test_dismissing_a_review_email_removes_it_without_an_application() -> None:
    actions, queue, tracker = build_review_actions()

    actions.dismiss(1)

    assert queue.list_items() == []
    assert tracker.list_applications(None) == []


def test_an_unknown_review_item_is_not_found() -> None:
    actions, _, _ = build_review_actions()

    with pytest.raises(ReviewItemNotFoundError):
        actions.dismiss(9)


def test_marking_the_same_job_applied_twice_keeps_one_application(ready: TestClient) -> None:
    job_id = add_scored_job(ready, FULL_JOB)

    first = ready.post(f"/action-center/jobs/{job_id}/applied").json()
    second = ready.post(f"/action-center/jobs/{job_id}/applied").json()

    assert first["id"] == second["id"]
    assert len(ready.get("/applications").json()) == 1


def test_duplicate_applications_for_one_job_merge_into_the_earliest(ready: TestClient) -> None:
    job_id = add_scored_job(ready, FULL_JOB)
    later = {"job_id": job_id, "title": "x", "company": "y", "status": "applied"}
    ready.post("/applications", json={**later, "applied_at": "2026-12-25T07:15:03Z"})
    ready.post(
        "/applications",
        json={**later, "applied_at": "2026-12-25T07:15:02Z", "contact_email": "hr@example.com"},
    )
    ready.post("/applications", json={"title": "other", "company": "z", "status": "applied"})

    removed = ready.post("/applications/merge-duplicates").json()

    kept = [item for item in ready.get("/applications").json() if item["job_id"] == job_id]
    assert removed == {"removed": 1}
    assert [item["applied_at"][:19] for item in kept] == ["2026-12-25T07:15:02"]
    assert len(ready.get("/applications").json()) == 2


def test_merging_keeps_a_contact_email_only_the_later_copy_had(ready: TestClient) -> None:
    job_id = add_scored_job(ready, FULL_JOB)
    base = {"job_id": job_id, "title": "x", "company": "y", "status": "applied"}
    ready.post("/applications", json={**base, "applied_at": "2026-12-25T07:00:00Z"})
    ready.post(
        "/applications",
        json={**base, "applied_at": "2026-12-25T08:00:00Z", "contact_email": "hr@example.com"},
    )

    ready.post("/applications/merge-duplicates")

    [kept] = [item for item in ready.get("/applications").json() if item["job_id"] == job_id]
    assert kept["contact_email"] == "hr@example.com"
