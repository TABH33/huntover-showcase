from typing import Protocol

from app.adapters.email_categories import JobListing
from app.core.errors import DuplicateJobError
from app.core.training_programs import is_training_program
from app.modules.inbox import InboxService, NewJob


class JobDiscovery(Protocol):
    def discover(self, listings: list[JobListing], source: str) -> int: ...

    def expire(self, url: str) -> None: ...


class NoJobDiscovery:
    def discover(self, listings: list[JobListing], source: str) -> int:
        return 0

    def expire(self, url: str) -> None:
        return None


class InboxJobDiscovery:
    """Adds the jobs a job-alert email lists to the Job inbox, once each."""

    def __init__(self, inbox: InboxService) -> None:
        self._inbox = inbox

    def discover(self, listings: list[JobListing], source: str) -> int:
        added = 0
        for listing in listings:
            if is_training_program(listing.title, listing.company):
                continue
            job = NewJob(
                title=listing.title,
                company=listing.company,
                url=listing.url,
                source=source,
                location=listing.location,
                salary=listing.salary,
            )
            added += self._add_once(job)
        return added

    def expire(self, url: str) -> None:
        self._inbox.mark_expired(url)

    def _add_once(self, job: NewJob) -> int:
        unnamed = NewJob(title=job.title, company=job.company)
        if not job.company or self._inbox.is_known(unnamed):
            return 0
        try:
            self._inbox.add_job(job)
        except DuplicateJobError:
            return 0
        return 1
