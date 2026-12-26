from datetime import timedelta

import pytest

from app.db.models import ApplicationStatus
from app.modules.emailing import OutboundStatus
from app.modules.emailing.schemas import EmailKind
from app.modules.tracker import ApplicationEdit, NewApplication
from test_emailing import Rig

THREE_WEEKS = timedelta(days=21)


def send_original(rig: Rig, email: str = "careers@acme.example"):
    outcome = rig.service.prepare(rig.job(email=email))
    rig.service.approve(outcome.outbound_id)
    rig.clock.moment += timedelta(hours=2)
    rig.service.dispatch_due()
    return rig.tracker.list_applications(None)[0]


def due_application(rig: Rig):
    application = send_original(rig)
    rig.clock.moment += THREE_WEEKS
    return rig.tracker.get_application(application.id)


def test_a_follow_up_is_held_for_approval_during_the_first_week_of_follow_ups() -> None:
    rig = Rig()
    application = due_application(rig)

    outcome = rig.service.prepare_follow_up(application)

    record = rig.outbox.records[outcome.outbound_id]
    assert (record.kind, record.status) == (EmailKind.FOLLOW_UP, OutboundStatus.PENDING_APPROVAL)


def test_a_follow_up_replies_in_the_original_thread_with_a_re_subject() -> None:
    rig = Rig()
    application = due_application(rig)
    original = rig.outbox.records[1]

    outcome = rig.service.prepare_follow_up(application)
    rig.service.approve(outcome.outbound_id)
    rig.clock.moment += timedelta(hours=2)
    rig.service.dispatch_due()

    _, mail = rig.mail.sent[-1]
    assert mail.thread_id == "thread-1"
    assert mail.reply_to_message_id == "<id1@mail.example>"
    assert mail.subject == f"Re: {original.subject}"
    assert not mail.attachments


def test_a_sent_follow_up_notes_the_chase_on_the_application() -> None:
    rig = Rig()
    application = due_application(rig)
    outcome = rig.service.prepare_follow_up(application)
    rig.service.approve(outcome.outbound_id)
    rig.clock.moment += timedelta(hours=2)

    rig.service.dispatch_due()

    assert rig.tracker.get_application(application.id).next_step.startswith("Followed up on")


def test_a_follow_up_is_not_prepared_when_there_is_no_contact_email() -> None:
    rig = Rig()
    application = rig.tracker.record_application(
        NewApplication(
            job_id=rig.job().id,
            title="Developer",
            company="Acme",
            status=ApplicationStatus.APPLIED,
            applied_at=rig.clock.moment - THREE_WEEKS,
        )
    )

    outcome = rig.service.prepare_follow_up(application)

    assert "no contact email" in outcome.skipped_because


def test_a_follow_up_is_not_prepared_for_a_no_reply_address() -> None:
    rig = Rig()
    application = rig.tracker.record_application(
        NewApplication(
            job_id=rig.job().id,
            title="Developer",
            company="Acme",
            status=ApplicationStatus.APPLIED,
            contact_email="noreply@acme.example",
            applied_at=rig.clock.moment - THREE_WEEKS,
        )
    )

    assert "no-reply" in rig.service.prepare_follow_up(application).skipped_because


@pytest.mark.parametrize("address", ["support@acme.example", "info@acme.example", "a@lever.co"])
def test_a_follow_up_is_not_prepared_for_a_shared_or_system_mailbox(address) -> None:
    rig = Rig()
    application = rig.tracker.record_application(
        NewApplication(
            job_id=rig.job().id,
            title="Developer",
            company="Acme",
            status=ApplicationStatus.APPLIED,
            contact_email=address,
            applied_at=rig.clock.moment - THREE_WEEKS,
        )
    )

    outcome = rig.service.prepare_follow_up(application)

    assert "shared or system mailbox" in outcome.skipped_because


def test_a_follow_up_is_not_prepared_when_we_sent_no_email_to_that_address() -> None:
    rig = Rig()
    application = rig.tracker.record_application(
        NewApplication(
            job_id=rig.job().id,
            title="Developer",
            company="Acme",
            status=ApplicationStatus.APPLIED,
            contact_email="recruiter@acme.example",
            applied_at=rig.clock.moment - THREE_WEEKS,
        )
    )

    outcome = rig.service.prepare_follow_up(application)

    assert "no Gmail thread" in outcome.skipped_because


def test_a_queued_follow_up_without_a_thread_is_cancelled_instead_of_sent() -> None:
    rig = Rig()
    application = due_application(rig)
    outcome = rig.service.prepare_follow_up(application)
    rig.service.approve(outcome.outbound_id)
    rig.outbox.records[1].thread_id = ""
    rig.clock.moment += timedelta(hours=2)
    sent_before = len(rig.mail.sent)

    rig.service.dispatch_due()

    assert len(rig.mail.sent) == sent_before
    assert rig.outbox.records[outcome.outbound_id].status == OutboundStatus.CANCELLED


def test_a_follow_up_is_not_prepared_after_any_exchange_since_applying() -> None:
    rig = Rig()
    application = due_application(rig)
    rig.tracker.edit_application(
        application.id, ApplicationEdit(last_exchange_at=rig.clock.moment - timedelta(days=3))
    )

    outcome = rig.service.prepare_follow_up(rig.tracker.get_application(application.id))

    assert "already wrote" in outcome.skipped_because


def test_a_follow_up_is_not_prepared_when_the_employer_wrote_last() -> None:
    rig = Rig()
    application = due_application(rig)
    rig.tracker.edit_application(
        application.id, ApplicationEdit(employer_activity_at=rig.clock.moment)
    )

    outcome = rig.service.prepare_follow_up(rig.tracker.get_application(application.id))

    assert "already wrote" in outcome.skipped_because


def test_a_follow_up_is_not_prepared_too_soon_after_applying() -> None:
    rig = Rig()
    application = send_original(rig)

    outcome = rig.service.prepare_follow_up(application)

    assert "too soon" in outcome.skipped_because


def test_only_one_follow_up_is_prepared_for_an_application() -> None:
    rig = Rig()
    application = due_application(rig)
    rig.service.prepare_follow_up(application)

    outcome = rig.service.prepare_follow_up(application)

    assert "already prepared" in outcome.skipped_because


def test_a_follow_up_is_never_urgent_on_a_closed_day() -> None:
    rig = Rig()
    application = due_application(rig)
    outcome = rig.service.prepare_follow_up(application)
    rig.service.approve(outcome.outbound_id)
    saturday_offset = (5 - (rig.clock.moment + timedelta(hours=11)).weekday()) % 7 or 7
    rig.clock.moment += timedelta(days=saturday_offset, hours=2)
    sent_before = len(rig.mail.sent)

    rig.service.dispatch_due()

    assert len(rig.mail.sent) == sent_before


def test_the_outbox_preview_lists_the_attached_file_names() -> None:
    rig = Rig()
    outcome = rig.service.prepare(rig.job("Acme"))

    listed = {item.id: item for item in rig.service.list_outbox()}

    assert listed[outcome.outbound_id].attachments == [
        "Ada_Lovelace_Example_CV.pdf",
        "Ada_Lovelace_Example_Cover_Letter_Acme.pdf",
    ]
