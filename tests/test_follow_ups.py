from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.adapters.follow_up_writing import (
    AiFollowUpWriter,
    CheckedFollowUpWriter,
    DraftedFollowUp,
    FollowUpRequest,
)
from app.api.dependencies import provide_follow_up_writer
from app.core.errors import AiReplyError, FollowUpNotFoundError
from app.db.models import ApplicationStatus, ProfileData
from app.main import app
from app.modules.followups import FollowUpRules, FollowUpService, FollowUpTools
from app.modules.profile import ProfileService
from app.modules.tracker import ApplicationEdit, NewApplication, TrackerService
from fakes import (
    FakeFollowUpWriter,
    FakeTaskAi,
    InMemoryApplicationRepository,
    InMemoryFollowUpRepository,
    InMemoryProfileRepository,
)

NOW = datetime(2026, 12, 24, 9, 0, tzinfo=UTC)
GOOD_EMAIL = " ".join(["I remain very interested in this role at the company and the team."] * 4)


def build_service(writer: FakeFollowUpWriter | None = None, limit: int = 5):
    tracker = TrackerService(InMemoryApplicationRepository())
    profiles = ProfileService(InMemoryProfileRepository())
    profiles.save_profile(ProfileData(full_name="Ada Example", email="ada@example.com"))
    tools = FollowUpTools(
        InMemoryFollowUpRepository(), writer or FakeFollowUpWriter(), profiles, lambda: NOW
    )
    return tracker, FollowUpService(tracker, tools, FollowUpRules(10, limit)), tools


def apply(tracker: TrackerService, days_ago: int, **fields) -> int:
    fields.setdefault("contact_email", "recruiter@example.com")
    new = NewApplication(
        title="Junior Developer",
        company="Example Studio",
        status=fields.pop("status", ApplicationStatus.APPLIED),
        applied_at=NOW - timedelta(days=days_ago),
        **fields,
    )
    return tracker.record_application(new).id


def test_an_application_without_a_reply_after_ten_days_is_due() -> None:
    tracker, service, _ = build_service()
    due = apply(tracker, 10)
    apply(tracker, 9)

    assert [item.id for item in service.find_due()] == [due]


@pytest.mark.parametrize("status", [ApplicationStatus.INTERVIEW, ApplicationStatus.REJECTED])
def test_an_application_that_got_an_answer_is_not_due(status) -> None:
    tracker, service, _ = build_service()
    apply(tracker, 20, status=status)

    assert service.find_due() == []


@pytest.mark.parametrize(
    "address",
    [
        "",
        "support@acme.example",
        "info@acme.example",
        "noreply@acme.example",
        "customercare@acme.example",
        "x@greenhouse.io",
    ],
)
def test_an_application_without_a_human_contact_is_not_due(address) -> None:
    tracker, service, _ = build_service()
    apply(tracker, 20, contact_email=address)

    assert service.find_due() == []


def test_an_application_with_employer_activity_is_not_due() -> None:
    tracker, service, _ = build_service()
    flagged = apply(tracker, 20)
    tracker.edit_application(flagged, ApplicationEdit(employer_activity_at=NOW))

    assert service.find_due() == []


def test_drafting_stores_a_greeting_the_body_and_the_owner_name() -> None:
    tracker, service, _ = build_service()
    apply(tracker, 12, contact_email="recruiter@example.com")

    report = service.draft_due()
    draft = service.list_drafts()[0]

    assert report.drafted == 1
    assert draft.text.startswith("Hello,\n\nI applied for the role")
    assert draft.text.endswith("\n\nKind regards,\nAda Example")
    assert draft.subject == "Following up on my application: Junior Developer"
    assert (draft.company, draft.contact_email) == ("Example Studio", "recruiter@example.com")


def test_an_application_is_chased_only_once() -> None:
    tracker, service, _ = build_service()
    apply(tracker, 12)

    service.draft_due()
    second = service.draft_due()

    assert second.drafted == 0
    assert len(service.list_drafts()) == 1


def test_a_run_drafts_no_more_than_the_batch_limit() -> None:
    tracker, service, _ = build_service(limit=2)
    for _ in range(4):
        apply(tracker, 12)

    assert service.draft_due().drafted == 2


def test_a_failed_draft_is_reported_and_left_for_the_next_run() -> None:
    tracker, service, _ = build_service(FakeFollowUpWriter(failing=True))
    apply(tracker, 12)

    report = service.draft_due()

    assert (report.drafted, report.failed) == (0, 1)
    assert len(service.find_due()) == 1


def test_sending_or_dismissing_a_draft_removes_it_from_the_list() -> None:
    tracker, service, _ = build_service()
    for _ in range(2):
        apply(tracker, 12)
    service.draft_due()
    first, second = (draft.id for draft in service.list_drafts())

    service.mark_sent(first)
    service.dismiss(second)

    assert service.list_drafts() == []


def test_editing_a_draft_keeps_the_owner_text() -> None:
    tracker, service, _ = build_service()
    apply(tracker, 12)
    service.draft_due()
    draft = service.list_drafts()[0]

    edited = service.edit_text(draft.id, "My own words")

    assert edited.text == "My own words"


def test_an_unknown_follow_up_is_not_found() -> None:
    _, service, _ = build_service()

    with pytest.raises(FollowUpNotFoundError):
        service.dismiss(5)


REQUEST = FollowUpRequest("Junior Developer", "Example Studio", NOW.date(), "Name: Ada")


def test_the_ai_writer_strips_a_greeting_and_the_email_tags() -> None:
    ai = FakeTaskAi(f"<email>Hello,\n\n{GOOD_EMAIL}\n\nKind regards,\nAda</email>")

    drafted = AiFollowUpWriter(ai).write(REQUEST)

    assert drafted.body == GOOD_EMAIL
    assert ai.requests[0].task.value == "follow_up_email"


def test_the_ai_writer_retries_a_reply_with_placeholders_then_succeeds() -> None:
    ai = FakeTaskAi([f"{GOOD_EMAIL} [Your Name]", GOOD_EMAIL])

    assert AiFollowUpWriter(ai).write(REQUEST).body == GOOD_EMAIL
    assert len(ai.prompts) == 2


def test_the_ai_writer_gives_up_after_three_unusable_replies() -> None:
    with pytest.raises(AiReplyError):
        AiFollowUpWriter(FakeTaskAi("Too short.")).write(REQUEST)


def test_the_fact_checker_flags_travel_with_the_draft() -> None:
    class Checker:
        def unsupported_claims(self, letter: str, facts: str, context: str) -> list[str]:
            return ["5 years of Rust"]

    class Writer:
        def write(self, request: FollowUpRequest) -> DraftedFollowUp:
            return DraftedFollowUp("body", "premium")

    checked = CheckedFollowUpWriter(Writer(), Checker()).write(REQUEST)

    assert checked.flags == ["5 years of Rust"]


def test_the_follow_up_api_drafts_lists_and_closes(client: TestClient) -> None:
    client.put("/profile", json={"full_name": "Ada Example", "email": "ada@example.com"})
    app.dependency_overrides[provide_follow_up_writer] = FakeFollowUpWriter
    old = (datetime.now(UTC) - timedelta(days=12)).isoformat()
    client.post(
        "/applications",
        json={
            "title": "Dev",
            "company": "Studio",
            "status": "applied",
            "applied_at": old,
            "contact_email": "recruiter@studio.example",
        },
    )

    report = client.post("/follow-ups/draft-due").json()
    listed = client.get("/follow-ups").json()
    closed = client.post(f"/follow-ups/{listed[0]['id']}/sent")

    assert report["drafted"] == 1
    assert listed[0]["company"] == "Studio"
    assert closed.status_code == 204
    assert client.get("/follow-ups").json() == []
    assert client.post("/follow-ups/99/dismiss").status_code == 404


def test_the_ai_writer_rejects_a_chase_that_asks_for_updates() -> None:
    asking = GOOD_EMAIL.replace("the team", "any updates")
    ai = FakeTaskAi([asking, GOOD_EMAIL])

    assert AiFollowUpWriter(ai).write(REQUEST).body == GOOD_EMAIL


def test_the_ai_writer_rejects_a_chase_longer_than_four_sentences() -> None:
    ai = FakeTaskAi([f"{GOOD_EMAIL} One more sentence here.", GOOD_EMAIL])

    assert AiFollowUpWriter(ai).write(REQUEST).body == GOOD_EMAIL


def test_an_application_the_owner_already_replied_on_is_not_due() -> None:
    tracker, service, _ = build_service()
    replied = apply(tracker, 20)
    tracker.edit_application(replied, ApplicationEdit(last_exchange_at=NOW - timedelta(days=5)))

    assert service.find_due() == []
