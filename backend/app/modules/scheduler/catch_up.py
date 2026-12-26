"""Daily jobs that were missed while the PC was off or asleep run once when it is back."""

from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Protocol
from zoneinfo import ZoneInfo


class RunLedger(Protocol):
    def last_started(self, job_id: str) -> datetime | None: ...

    def save_started(self, job_id: str, moment: datetime) -> None: ...


def latest_slot(now: datetime, hour: int, timezone: str) -> datetime:
    """The most recent moment, at or before now, when a daily job at this hour was due."""
    local = now.astimezone(ZoneInfo(timezone))
    slot = local.replace(hour=hour, minute=0, second=0, microsecond=0)
    if slot > local:
        slot -= timedelta(days=1)
    return slot.astimezone(now.tzinfo)


class DailyRunGate:
    """Lets each daily job run once per scheduled slot, whoever asks first: the clock, a late
    wake-up or the catch-up check."""

    def __init__(self, ledger: RunLedger, clock: Callable[[], datetime], timezone: str) -> None:
        self._ledger = ledger
        self._clock = clock
        self._timezone = timezone

    def claim(self, job_id: str, hour: int) -> bool:
        now = self._clock()
        last = self._ledger.last_started(job_id)
        if last is not None and last >= latest_slot(now, hour, self._timezone):
            return False
        self._ledger.save_started(job_id, now)
        return True

    def is_missed(self, job_id: str, hour: int) -> bool:
        last = self._ledger.last_started(job_id)
        return last is not None and last < latest_slot(self._clock(), hour, self._timezone)

    def start_counting_from_now(self, job_id: str) -> None:
        """First start after an upgrade: there is no history, so nothing counts as missed."""
        if self._ledger.last_started(job_id) is None:
            self._ledger.save_started(job_id, self._clock())
