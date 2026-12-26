from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from app.core.closing_date import find_closing_date
from app.db.models import ApplicationStatus, current_time
from app.modules.applied.matcher import is_same_company, is_same_role
from app.modules.inbox import AppliedNote, JobRecord
from app.modules.tracker import TrackedApplication, TrackerService

COMPANY_BADGE = "Already applied to this company"


@dataclass(frozen=True)
class AppliedRules:
    company_cooldown_days: int


class AppliedJobsService:
    """Links jobs to applications already made, so they are never recommended twice."""

    def __init__(
        self,
        tracker: TrackerService,
        rules: AppliedRules,
        clock: Callable[[], datetime] = current_time,
    ) -> None:
        self._tracker = tracker
        self._rules = rules
        self._clock = clock

    def annotate(self, jobs: list[JobRecord]) -> list[JobRecord]:
        applications = self._made_applications()
        return [self._with_note(job, applications) for job in jobs]

    def applied_job_ids(self, jobs: list[JobRecord]) -> list[int]:
        return [job.id for job in self.annotate(jobs) if _is_already_applied(job)]

    def recommendable(self, jobs: list[JobRecord]) -> list[JobRecord]:
        """Jobs worth showing as matches: not applied to in any status, and not past closing."""
        today = self._clock().date()
        open_jobs = [job for job in jobs if not _has_closed(job, today)]
        return [job for job in self.annotate(open_jobs) if not _is_already_applied(job)]

    def _made_applications(self) -> list[TrackedApplication]:
        return [
            application
            for application in self._tracker.list_applications(None)
            if application.status != ApplicationStatus.NEEDS_ACTION
        ]

    def _with_note(self, job: JobRecord, applications: list[TrackedApplication]) -> JobRecord:
        note = self._note_for(job, applications)
        return job.model_copy(update={"application": note})

    def _note_for(
        self, job: JobRecord, applications: list[TrackedApplication]
    ) -> AppliedNote | None:
        for application in applications:
            if is_same_role(job, application):
                return AppliedNote(
                    application_id=application.id,
                    summary=_describe(application),
                    same_role=True,
                )
        recent = self._recent_at_same_company(job, applications)
        if recent is None:
            return None
        return AppliedNote(application_id=recent.id, summary=COMPANY_BADGE, same_role=False)

    def _recent_at_same_company(
        self, job: JobRecord, applications: list[TrackedApplication]
    ) -> TrackedApplication | None:
        earliest = self._clock().date() - timedelta(days=self._rules.company_cooldown_days)
        for application in applications:
            applied_on = _applied_date(application)
            if (
                applied_on
                and applied_on >= earliest
                and is_same_company(job.company, application.company)
            ):
                return application
        return None


def _has_closed(job: JobRecord, today: date) -> bool:
    closing = find_closing_date(job.description, today)
    return closing is not None and closing < today


def _is_already_applied(job: JobRecord) -> bool:
    return job.application is not None and job.application.same_role


def _applied_date(application: TrackedApplication) -> date | None:
    return application.applied_at.date() if application.applied_at else None


def _describe(application: TrackedApplication) -> str:
    applied_on = _applied_date(application)
    when = f"applied on {applied_on.isoformat()}" if applied_on else "applied"
    return f"{when} ({application.status.value})"
