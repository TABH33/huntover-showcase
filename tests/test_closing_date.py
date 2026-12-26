from datetime import UTC, date, datetime, timedelta

import pytest

from app.core.closing_date import find_closing_date
from app.modules.emailing import OutboundStatus
from app.modules.emailing.business_days import next_business_day
from app.modules.emailing.rules import is_urgent
from test_emailing import Rig

SYDNEY = timedelta(hours=11)
SATURDAY_BOXING_DAY = date(2026, 12, 26)
SATURDAY_10AM_SYDNEY = datetime(2026, 12, 25, 23, 0, tzinfo=UTC)
SATURDAY_8PM_SYDNEY = datetime(2026, 12, 26, 9, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Applications close 5 January 2027.", date(2027, 1, 5)),
        ("Closing date: 2nd Jan, 2027", date(2027, 1, 2)),
        ("Please apply by January 4th", date(2027, 1, 4)),
        ("Deadline 31/12/2026", date(2026, 12, 31)),
        ("Applications close on Friday 1st of January 2027", date(2027, 1, 1)),
        ("Closing the gap in tech on 5 May", None),
        ("A great team and benefits", None),
    ],
)
def test_the_closing_date_is_read_from_the_ad_wording(text: str, expected: date | None) -> None:
    assert find_closing_date(text, SATURDAY_BOXING_DAY) == expected


def test_the_next_business_day_skips_the_shutdown() -> None:
    assert next_business_day(SATURDAY_BOXING_DAY) == date(2027, 1, 4)


def test_an_ad_closing_before_the_next_business_day_is_urgent() -> None:
    assert is_urgent(date(2027, 1, 2), SATURDAY_BOXING_DAY)
    assert not is_urgent(date(2027, 1, 5), SATURDAY_BOXING_DAY)
    assert not is_urgent(date(2026, 12, 20), SATURDAY_BOXING_DAY)
    assert not is_urgent(None, SATURDAY_BOXING_DAY)


def rig_with_closing(closing_text: str, moment: datetime = SATURDAY_10AM_SYDNEY) -> Rig:
    rig = Rig()
    rig.after_preview()
    rig.clock.moment = moment
    job = rig.job()
    rig.jobs.record_full_description(job.id, f"{job.description}\n{closing_text}")
    rig.service.prepare(rig.jobs.get_job(job.id))
    return rig


def test_an_urgent_email_is_sent_during_the_shutdown_within_hours() -> None:
    rig = rig_with_closing("Applications close 2 January 2027.")
    queued = rig.outbox.list_all()[-1]
    rig.clock.moment = queued.scheduled_for

    sent = rig.service.dispatch_due()

    assert queued.status == OutboundStatus.QUEUED
    assert sent is not None and sent.status == OutboundStatus.SENT
    assert "urgent" in [entry.event for entry in rig.service.read_audit(sent.id)]


def test_a_non_urgent_email_is_still_held_through_the_shutdown() -> None:
    rig = rig_with_closing("Applications close 20 January 2027.")
    rig.clock.moment = SATURDAY_10AM_SYDNEY.replace(hour=23, day=26)

    assert rig.service.dispatch_due() is None
    assert (rig.outbox.list_all()[-1].scheduled_for + SYDNEY).date() >= date(2027, 1, 4)


def test_an_urgent_email_still_waits_for_business_hours() -> None:
    rig = rig_with_closing("Applications close 2 January 2027.", SATURDAY_8PM_SYDNEY)
    queued = rig.outbox.list_all()[-1]

    assert queued.scheduled_for > SATURDAY_8PM_SYDNEY
    rig.clock.moment = SATURDAY_8PM_SYDNEY
    assert rig.service.dispatch_due() is None


def test_an_urgent_email_still_needs_approval_in_the_first_week() -> None:
    rig = Rig()
    rig.clock.moment = SATURDAY_10AM_SYDNEY
    job = rig.job()
    rig.jobs.record_full_description(
        job.id, f"{job.description}\nApplications close 2 January 2027."
    )

    rig.service.prepare(rig.jobs.get_job(job.id))

    assert rig.outbox.list_all()[-1].status == OutboundStatus.PENDING_APPROVAL
