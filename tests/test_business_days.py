import random
from datetime import UTC, date, datetime, timedelta

from app.modules.emailing import OutboundStatus
from app.modules.emailing.business_days import (
    easter_sunday,
    is_business_day,
    nsw_public_holidays,
)
from app.modules.emailing.rules import is_in_window, move_into_window
from test_emailing import RULES, Rig

SYDNEY = timedelta(hours=11)


def test_easter_is_found_for_known_years() -> None:
    assert easter_sunday(2026) == date(2026, 4, 5)
    assert easter_sunday(2027) == date(2027, 3, 28)


def test_nsw_public_holidays_for_2026() -> None:
    holidays = nsw_public_holidays(2026)

    assert {
        date(2026, 1, 26),
        date(2026, 4, 3),
        date(2026, 4, 6),
        date(2026, 6, 8),
        date(2026, 10, 5),
    } <= holidays


def test_a_holiday_on_a_weekend_moves_to_the_monday() -> None:
    assert date(2028, 1, 3) in nsw_public_holidays(2028)  # New Year's Day is a Saturday
    assert date(2026, 12, 28) in nsw_public_holidays(2026)  # Boxing Day is a Saturday


def test_a_sunday_anzac_day_also_gives_the_monday_off() -> None:
    assert date(2027, 4, 26) in nsw_public_holidays(2027)


def test_the_year_end_shutdown_runs_from_26_december_to_2_january() -> None:
    assert is_business_day(date(2026, 12, 24))
    assert not any(is_business_day(date(2026, 12, 26) + timedelta(days=n)) for n in range(8))
    assert not is_business_day(date(2027, 1, 1))
    assert is_business_day(date(2027, 1, 4))


def test_a_public_holiday_is_not_a_business_day() -> None:
    assert not is_business_day(date(2027, 1, 26))
    assert not is_business_day(date(2026, 4, 3))
    assert is_business_day(date(2026, 4, 7))


def test_the_send_window_is_closed_on_a_holiday_at_noon() -> None:
    good_friday_noon = datetime(2026, 4, 3, 2, 0, tzinfo=UTC)

    assert not is_in_window(good_friday_noon, RULES)


def test_a_slot_in_the_shutdown_moves_to_the_next_business_morning() -> None:
    christmas_eve_evening = datetime(2026, 12, 24, 7, 30, tzinfo=UTC)  # 18:30 Sydney

    slot = move_into_window(christmas_eve_evening, RULES, random.Random(3))
    local = slot + SYDNEY

    assert (local.date(), local.hour) == (date(2027, 1, 4), 9)


def test_a_queued_email_waits_through_the_shutdown_then_goes_out() -> None:
    rig = Rig()
    rig.after_preview()
    rig.service.prepare(rig.job())

    rig.clock.moment = datetime(2026, 12, 27, 23, 0, tzinfo=UTC)  # Monday 28 Dec, 10:00 Sydney
    during_shutdown = rig.service.dispatch_due()
    rig.clock.moment = datetime(2027, 1, 3, 23, 0, tzinfo=UTC)  # Monday 4 Jan, 10:00 Sydney
    after_shutdown = rig.service.dispatch_due()

    assert during_shutdown is None
    assert after_shutdown is not None and after_shutdown.status == OutboundStatus.SENT
