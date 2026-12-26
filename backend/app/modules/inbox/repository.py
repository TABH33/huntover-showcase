from typing import Protocol

from sqlalchemy import or_
from sqlmodel import Session, select

from app.core.job_text import (
    collapse_spaces,
    job_key,
    normalise_company,
    normalise_location,
    normalise_title,
)
from app.db.models import Application, Job, current_time
from app.modules.inbox.schemas import (
    FitDetails,
    JobFacts,
    JobRecord,
    JobResolution,
    JobTidy,
    NewJob,
)


class JobRepository(Protocol):
    def create(self, new: NewJob) -> JobRecord: ...

    def find(self, job_id: int) -> JobRecord | None: ...

    def find_duplicate(self, new: NewJob) -> JobRecord | None: ...

    def list_all(self, include_excluded: bool) -> list[JobRecord]: ...

    def list_scored(self, minimum_score: int) -> list[JobRecord]: ...

    def list_facts(self) -> list[JobFacts]: ...

    def find_by_url(self, url: str) -> list[JobRecord]: ...

    def tracked_job_ids(self) -> frozenset[int]: ...

    def mark_excluded(self, job_id: int, reason: str) -> None: ...

    def tidy(self, job_id: int, tidy: JobTidy) -> None: ...

    def update_fit(self, job_id: int, details: FitDetails) -> None: ...

    def update_description(self, job_id: int, description: str) -> None: ...

    def set_thin_ad(self, job_id: int, thin: bool) -> None: ...

    def set_pinned(self, job_id: int, pinned: bool) -> None: ...

    def update_resolution(self, job_id: int, resolution: JobResolution) -> None: ...


def normalise_new(new: NewJob) -> NewJob:
    return new.model_copy(
        update={
            "title": normalise_title(new.title),
            "company": normalise_company(new.company),
            "location": normalise_location(new.location),
            "salary": collapse_spaces(new.salary),
        }
    )


class SqlJobRepository:
    def __init__(self, session: Session, user_id: int) -> None:
        self._session = session
        self._user_id = user_id

    def create(self, new: NewJob) -> JobRecord:
        clean = normalise_new(new)
        key = job_key(clean.title, clean.company)
        job = Job.model_validate(clean, update={"user_id": self._user_id, "dedupe_key": key})
        self._session.add(job)
        self._session.commit()
        return self._present(job)

    def find(self, job_id: int) -> JobRecord | None:
        job = self._find_owned(job_id)
        return None if job is None else self._present(job)

    def find_duplicate(self, new: NewJob) -> JobRecord | None:
        key = job_key(normalise_title(new.title), normalise_company(new.company))
        same_link = Job.url == new.url if new.url else Job.url == "\0"
        job = self._session.exec(
            self._select_owned().where(or_(same_link, Job.dedupe_key == key)).order_by(Job.id)
        ).first()
        return None if job is None else self._present(job)

    def list_all(self, include_excluded: bool) -> list[JobRecord]:
        query = self._select_owned()
        if not include_excluded:
            query = query.where(Job.excluded == False)  # noqa: E712 - SQL comparison
        return [self._present(job) for job in self._session.exec(query.order_by(Job.id))]

    def list_scored(self, minimum_score: int) -> list[JobRecord]:
        query = self._select_owned().where(
            Job.excluded == False,  # noqa: E712 - SQL comparison
            Job.fit_score != None,  # noqa: E711 - SQL comparison
            Job.fit_score >= minimum_score,
        )
        return [self._present(job) for job in self._session.exec(query.order_by(Job.id))]

    def list_facts(self) -> list[JobFacts]:
        columns = (
            Job.created_at,
            Job.source,
            Job.company,
            Job.thin_ad,
            Job.fit_score,
            Job.excluded,
        )
        rows = self._session.exec(select(*columns).where(Job.user_id == self._user_id))
        return [JobFacts(**dict(zip(JobFacts.model_fields, row, strict=True))) for row in rows]

    def find_by_url(self, url: str) -> list[JobRecord]:
        jobs = self._session.exec(self._select_owned().where(Job.url == url))
        return [self._present(job) for job in jobs]

    def tracked_job_ids(self) -> frozenset[int]:
        rows = self._session.exec(
            select(Application.job_id).where(Application.user_id == self._user_id)
        )
        return frozenset(rows)

    def mark_excluded(self, job_id: int, reason: str) -> None:
        job = self._find_owned(job_id)
        if job is None:
            return
        job.excluded = True
        job.excluded_reason = reason
        self._save(job)

    def tidy(self, job_id: int, tidy: JobTidy) -> None:
        job = self._find_owned(job_id)
        if job is None:
            return
        job.location = tidy.location
        job.dedupe_key = tidy.dedupe_key
        self._save(job)

    def update_fit(self, job_id: int, details: FitDetails) -> None:
        job = self._find_owned(job_id)
        if job is None:
            return
        job.fit_score = details.score
        job.model_score = details.score if details.model_score is None else details.model_score
        job.fit_reasons = details.reasons
        job.missing_skills = details.missing_skills
        self._save(job)

    def update_description(self, job_id: int, description: str) -> None:
        job = self._find_owned(job_id)
        if job is None:
            return
        job.description = description
        self._save(job)

    def set_thin_ad(self, job_id: int, thin: bool) -> None:
        job = self._find_owned(job_id)
        if job is None:
            return
        job.thin_ad = thin
        self._save(job)

    def set_pinned(self, job_id: int, pinned: bool) -> None:
        job = self._find_owned(job_id)
        if job is None:
            return
        job.pinned = pinned
        self._save(job)

    def update_resolution(self, job_id: int, resolution: JobResolution) -> None:
        job = self._find_owned(job_id)
        if job is None:
            return
        job.sqlmodel_update(
            {**resolution.model_dump(exclude={"status"}), "resolver_status": resolution.status}
        )
        job.resolver_checked_at = current_time()
        self._save(job)

    def _save(self, job: Job) -> None:
        self._session.add(job)
        self._session.commit()

    def _select_owned(self):
        return select(Job).where(Job.user_id == self._user_id)

    def _find_owned(self, job_id: int) -> Job | None:
        return self._session.exec(self._select_owned().where(Job.id == job_id)).first()

    @staticmethod
    def _present(job: Job) -> JobRecord:
        return JobRecord.model_validate(job, from_attributes=True)
