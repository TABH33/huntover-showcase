from app.core.errors import DuplicateJobError, JobNotFoundError
from app.core.job_text import job_key, normalise_location
from app.core.training_programs import TRAINING_PROGRAM_REASON, is_training_program
from app.modules.inbox.repository import JobRepository
from app.modules.inbox.schemas import (
    CleanReport,
    FitDetails,
    JobFacts,
    JobRecord,
    JobResolution,
    JobTidy,
    NewJob,
)

EXPIRED_REASON = "expired"
ALERT_SOURCE_SUFFIX = "_alert"
DISMISSED_REASON = "Dismissed by you"


class InboxService:
    def __init__(self, repository: JobRepository) -> None:
        self._repository = repository

    def add_job(self, new: NewJob) -> JobRecord:
        duplicate = self._repository.find_duplicate(new)
        if duplicate is not None:
            raise DuplicateJobError(duplicate.id)
        created = self._repository.create(new)
        if is_training_program(new.title, new.company):
            self._repository.mark_excluded(created.id, TRAINING_PROGRAM_REASON)
            return self.get_job(created.id)
        return created

    def is_known(self, new: NewJob) -> bool:
        return self._repository.find_duplicate(new) is not None

    def get_job(self, job_id: int) -> JobRecord:
        job = self._repository.find(job_id)
        if job is None:
            raise JobNotFoundError(job_id)
        return job

    def list_jobs(self, include_excluded: bool = False) -> list[JobRecord]:
        return self._repository.list_all(include_excluded)

    def list_job_facts(self) -> list[JobFacts]:
        return self._repository.list_facts()

    def list_scored_jobs(self, minimum_score: int) -> list[JobRecord]:
        return self._repository.list_scored(minimum_score)

    def record_full_description(self, job_id: int, description: str) -> None:
        self.get_job(job_id)
        self._repository.update_description(job_id, description)
        self._repository.set_thin_ad(job_id, False)

    def record_resolution(self, job_id: int, resolution: JobResolution) -> None:
        self.get_job(job_id)
        self._repository.update_resolution(job_id, resolution)

    def dismiss(self, job_id: int) -> None:
        self.get_job(job_id)
        self._repository.mark_excluded(job_id, DISMISSED_REASON)

    def set_pinned(self, job_id: int, pinned: bool) -> None:
        self.get_job(job_id)
        self._repository.set_pinned(job_id, pinned)

    def flag_thin_ad(self, job_id: int) -> None:
        self.get_job(job_id)
        self._repository.set_thin_ad(job_id, True)

    def record_fit(self, job_id: int, details: FitDetails) -> None:
        self.get_job(job_id)
        self._repository.update_fit(job_id, details)

    def mark_expired(self, url: str) -> int:
        open_jobs = [job for job in self._repository.find_by_url(url) if not job.excluded]
        for job in open_jobs:
            self._repository.mark_excluded(job.id, EXPIRED_REASON)
        return len(open_jobs)

    def clean(self) -> CleanReport:
        report = CleanReport(normalised=self._normalise_existing())
        report.training_programs = self.exclude_training_programs()
        report.duplicates = self._hide_duplicates()
        return report

    def exclude_training_programs(self) -> int:
        matches = [
            job
            for job in self._repository.list_all(include_excluded=False)
            if is_training_program(job.title, job.company)
        ]
        for job in matches:
            self._repository.mark_excluded(job.id, TRAINING_PROGRAM_REASON)
        return len(matches)

    def _normalise_existing(self) -> int:
        changed = 0
        for job in self._repository.list_all(include_excluded=True):
            location = job.location or self._location_from_alert(job)
            tidy = JobTidy(
                location=normalise_location(location), dedupe_key=job_key(job.title, job.company)
            )
            self._repository.tidy(job.id, tidy)
            changed += 1
        return changed

    @staticmethod
    def _location_from_alert(job: JobRecord) -> str:
        # Alert jobs were first stored with the place in the description.
        return job.description if job.source.endswith(ALERT_SOURCE_SUFFIX) else ""

    def _hide_duplicates(self) -> int:
        tracked = self._repository.tracked_job_ids()
        groups: dict[str, list[JobRecord]] = {}
        for job in self._repository.list_all(include_excluded=False):
            groups.setdefault(job_key(job.title, job.company), []).append(job)
        hidden = 0
        for jobs in groups.values():
            keeper = min(jobs, key=lambda job: (job.id not in tracked, not job.url, job.id))
            for job in jobs:
                if job.id != keeper.id:
                    self._repository.mark_excluded(job.id, f"duplicate of job {keeper.id}")
                    hidden += 1
        return hidden
