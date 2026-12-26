from datetime import datetime, timedelta
from typing import Protocol

from sqlmodel import Session, select

from app.db.models import (
    Application,
    ApplicationEvent,
    ApplicationStatus,
    ChangeSource,
    Job,
    current_time,
)
from app.modules.tracker.schemas import (
    ApplicationEdit,
    NewApplication,
    ReplyEvent,
    StatusEvent,
    StatusUpdate,
    TrackedApplication,
)

JOB_FIELDS = ("title", "company")


IMPORT_GAP = timedelta(days=1)


def is_backdated(applied_at: datetime | None, now: datetime) -> bool:
    """An application logged well after it was sent came from history, not from live use."""
    return applied_at is not None and applied_at < now - IMPORT_GAP


def default_applied_at(status: ApplicationStatus) -> datetime | None:
    return current_time() if status == ApplicationStatus.APPLIED else None


class ApplicationRepository(Protocol):
    def create(self, new: NewApplication) -> TrackedApplication: ...

    def find(self, application_id: int) -> TrackedApplication | None: ...

    def list_all(self) -> list[TrackedApplication]: ...

    def list_with_status(self, status: ApplicationStatus) -> list[TrackedApplication]: ...

    def update_status(self, application_id: int, update: StatusUpdate) -> None: ...

    def update_details(self, application_id: int, edit: ApplicationEdit) -> None: ...

    def delete(self, application_id: int) -> None: ...

    def list_events(self, application_id: int) -> list[StatusEvent]: ...

    def list_replies_since(self, since: datetime) -> list[ReplyEvent]: ...


class SqlApplicationRepository:
    def __init__(self, session: Session, user_id: int) -> None:
        self._session = session
        self._user_id = user_id

    def create(self, new: NewApplication) -> TrackedApplication:
        job = self._linked_job(new) or self._create_job(new)
        application = Application(
            user_id=self._user_id,
            job_id=job.id,
            status=new.status,
            next_step=new.next_step,
            contact_email=new.contact_email,
            follow_up_on=new.follow_up_on,
            applied_at=new.applied_at or default_applied_at(new.status),
            imported=new.imported or is_backdated(new.applied_at, current_time()),
        )
        self._session.add(application)
        self._session.flush()
        self._add_event(
            application.id,
            "",
            StatusUpdate(status=new.status, source=ChangeSource.MANUAL, note=new.note),
        )
        self._session.commit()
        return self._present(application, job)

    def _linked_job(self, new: NewApplication) -> Job | None:
        if new.job_id is None:
            return None
        job = self._session.get(Job, new.job_id)
        return job if job is not None and job.user_id == self._user_id else None

    def _create_job(self, new: NewApplication) -> Job:
        job = Job(
            user_id=self._user_id,
            title=new.title,
            company=new.company,
            url=new.url,
            source=new.source,
        )
        self._session.add(job)
        self._session.flush()
        return job

    def find(self, application_id: int) -> TrackedApplication | None:
        row = self._session.exec(self._select_tracked().where(Application.id == application_id))
        found = row.first()
        return None if found is None else self._present(*found)

    def list_all(self) -> list[TrackedApplication]:
        rows = self._session.exec(self._select_tracked().order_by(Application.id))
        return [self._present(*row) for row in rows]

    def list_with_status(self, status: ApplicationStatus) -> list[TrackedApplication]:
        query = self._select_tracked().where(Application.status == status)
        rows = self._session.exec(query.order_by(Application.id))
        return [self._present(*row) for row in rows]

    def update_status(self, application_id: int, update: StatusUpdate) -> None:
        application = self._find_owned(application_id)
        if application is None:
            return
        previous = application.status
        application.status = update.status
        if update.status == ApplicationStatus.APPLIED and application.applied_at is None:
            application.applied_at = current_time()
        self._session.add(application)
        self._add_event(application_id, previous, update)
        self._session.commit()

    def update_details(self, application_id: int, edit: ApplicationEdit) -> None:
        application = self._find_owned(application_id)
        if application is None:
            return
        changes = edit.model_dump(exclude_unset=True)
        job_changes = {name: changes.pop(name) for name in JOB_FIELDS if name in changes}
        application.sqlmodel_update(changes)
        self._session.add(application)
        if job_changes:
            job = self._session.get(Job, application.job_id)
            job.sqlmodel_update(job_changes)
            self._session.add(job)
        self._session.commit()

    def delete(self, application_id: int) -> None:
        application = self._find_owned(application_id)
        if application is None:
            return
        events = select(ApplicationEvent).where(ApplicationEvent.application_id == application_id)
        for event in self._session.exec(events):
            self._session.delete(event)
        self._session.delete(application)
        self._session.commit()

    def list_events(self, application_id: int) -> list[StatusEvent]:
        rows = self._session.exec(
            select(ApplicationEvent)
            .where(
                ApplicationEvent.application_id == application_id,
                ApplicationEvent.user_id == self._user_id,
            )
            .order_by(ApplicationEvent.id)
        )
        return [StatusEvent.model_validate(row, from_attributes=True) for row in rows]

    def list_replies_since(self, since: datetime) -> list[ReplyEvent]:
        rows = self._session.exec(
            select(ApplicationEvent, Application, Job)
            .join(Application, ApplicationEvent.application_id == Application.id)
            .join(Job, Application.job_id == Job.id)
            .where(
                ApplicationEvent.user_id == self._user_id,
                ApplicationEvent.source == ChangeSource.EMAIL,
                ApplicationEvent.to_status != ApplicationStatus.APPLIED,
                ApplicationEvent.created_at >= since,
            )
            .order_by(ApplicationEvent.id.desc())
        )
        return [
            ReplyEvent(
                application_id=application.id,
                title=job.title,
                company=job.company,
                status=event.to_status,
                note=event.note,
                received_at=event.created_at,
            )
            for event, application, job in rows
        ]

    def _add_event(self, application_id: int, previous: str, update: StatusUpdate) -> None:
        self._session.add(
            ApplicationEvent(
                user_id=self._user_id,
                application_id=application_id,
                from_status=previous,
                to_status=update.status,
                source=update.source,
                note=update.note,
            )
        )

    def _find_owned(self, application_id: int) -> Application | None:
        return self._session.exec(
            select(Application).where(
                Application.id == application_id, Application.user_id == self._user_id
            )
        ).first()

    def _select_tracked(self):
        query = select(Application, Job).join(Job, Application.job_id == Job.id)
        return query.where(Application.user_id == self._user_id)

    @staticmethod
    def _present(application: Application, job: Job) -> TrackedApplication:
        return TrackedApplication(
            id=application.id,
            job_id=application.job_id,
            title=job.title,
            company=job.company,
            url=job.url,
            source=job.source,
            status=application.status,
            next_step=application.next_step,
            contact_email=application.contact_email,
            follow_up_on=application.follow_up_on,
            applied_at=application.applied_at,
            employer_activity_at=application.employer_activity_at,
            last_exchange_at=application.last_exchange_at,
            activity_sender=application.activity_sender,
            activity_excerpt=application.activity_excerpt,
            due_on=application.due_on,
            action_url=application.action_url,
            imported=application.imported,
        )
