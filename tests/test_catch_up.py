from datetime import UTC, datetime, timedelta

from sqlmodel import Session

from app.modules.scheduler import DailyRunGate, SqlRunLedger, latest_slot

ZONE = "Australia/Sydney"
HOUR = 20


def sydney(day: int, hour: int, minute: int = 0) -> datetime:
    """A moment on 25 Dec 2026 plus day offsets, given in Sydney time (UTC+11 in December)."""
    return datetime(2026, 12, 25 + day, hour, minute, tzinfo=UTC) - timedelta(hours=11)


class MemoryLedger:
    def __init__(self) -> None:
        self.started: dict[str, datetime] = {}

    def last_started(self, job_id: str) -> datetime | None:
        return self.started.get(job_id)

    def save_started(self, job_id: str, moment: datetime) -> None:
        self.started[job_id] = moment


class Clock:
    def __init__(self, moment: datetime) -> None:
        self.moment = moment

    def __call__(self) -> datetime:
        return self.moment


def build(now: datetime) -> tuple[DailyRunGate, MemoryLedger, Clock]:
    ledger, clock = MemoryLedger(), Clock(now)
    return DailyRunGate(ledger, clock, ZONE), ledger, clock


def test_the_latest_slot_is_today_after_the_hour_and_yesterday_before_it() -> None:
    assert latest_slot(sydney(0, 21), HOUR, ZONE) == sydney(0, 20)
    assert latest_slot(sydney(0, 19), HOUR, ZONE) == sydney(-1, 20)


def test_a_job_runs_once_per_slot_however_many_ask() -> None:
    gate, _, clock = build(sydney(0, 20, 1))

    first = gate.claim("daily-pipeline", HOUR)
    clock.moment = sydney(0, 20, 30)
    second = gate.claim("daily-pipeline", HOUR)

    assert (first, second) == (True, False)


def test_the_next_days_slot_runs_again() -> None:
    gate, _, clock = build(sydney(0, 20, 1))
    gate.claim("daily-pipeline", HOUR)
    clock.moment = sydney(1, 20, 1)

    assert gate.claim("daily-pipeline", HOUR) is True


def test_a_run_missed_while_the_pc_was_off_is_found_and_caught_up_once() -> None:
    gate, ledger, clock = build(sydney(-1, 20, 1))
    gate.claim("daily-pipeline", HOUR)  # ran yesterday evening
    clock.moment = sydney(1, 9)  # the PC was off at 20:00 and comes back at 09:00

    assert gate.is_missed("daily-pipeline", HOUR)
    assert gate.claim("daily-pipeline", HOUR) is True
    assert not gate.is_missed("daily-pipeline", HOUR)
    assert gate.claim("daily-pipeline", HOUR) is False
    assert ledger.started["daily-pipeline"] == sydney(1, 9)


def test_three_missed_days_still_give_one_catch_up_run() -> None:
    gate, _, clock = build(sydney(0, 20, 1))
    gate.claim("daily-pipeline", HOUR)
    clock.moment = sydney(3, 21)

    runs = [gate.claim("daily-pipeline", HOUR), gate.claim("daily-pipeline", HOUR)]

    assert runs == [True, False]


def test_the_first_start_has_no_history_so_nothing_counts_as_missed() -> None:
    gate, _, _ = build(sydney(0, 21))

    gate.start_counting_from_now("daily-pipeline")

    assert not gate.is_missed("daily-pipeline", HOUR)
    assert gate.claim("daily-pipeline", HOUR) is False


def test_a_job_that_never_ran_is_not_reported_missed_but_runs_when_due() -> None:
    gate, _, _ = build(sydney(0, 21))

    assert not gate.is_missed("daily-pipeline", HOUR)
    assert gate.claim("daily-pipeline", HOUR) is True


def test_the_ledger_keeps_times_in_the_database_as_utc(session: Session) -> None:
    ledger = SqlRunLedger(session)
    moment = sydney(0, 20, 5)

    ledger.save_started("daily-pipeline", moment)
    ledger.save_started("daily-pipeline", moment + timedelta(days=1))

    assert ledger.last_started("daily-pipeline") == moment + timedelta(days=1)
    assert ledger.last_started("other") is None
