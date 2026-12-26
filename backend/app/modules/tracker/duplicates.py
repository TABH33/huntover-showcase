from collections import defaultdict
from datetime import UTC, datetime

from app.modules.tracker.schemas import ApplicationEdit, TrackedApplication

MERGEABLE_FIELDS = ("contact_email", "next_step", "action_url")
NO_DATE = datetime.max.replace(tzinfo=UTC)


def duplicate_groups(applications: list[TrackedApplication]) -> list[list[TrackedApplication]]:
    """Applications for the same job; an application without a job is never a duplicate."""
    by_job: dict[int, list[TrackedApplication]] = defaultdict(list)
    for application in applications:
        if application.job_id:
            by_job[application.job_id].append(application)
    return [group for group in by_job.values() if len(group) > 1]


def pick_survivor(group: list[TrackedApplication]) -> TrackedApplication:
    """The earliest application wins, because that is when the application was really made."""
    return min(group, key=lambda item: (item.applied_at or NO_DATE, item.id))


def fill_gaps(survivor: TrackedApplication, others: list[TrackedApplication]) -> ApplicationEdit:
    """Details the survivor lacks but a copy has, so merging loses nothing."""
    gaps: dict[str, str] = {}
    for name in MERGEABLE_FIELDS:
        if getattr(survivor, name):
            continue
        value = next((getattr(other, name) for other in others if getattr(other, name)), "")
        if value:
            gaps[name] = value
    return ApplicationEdit(**gaps)
