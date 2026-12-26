from dataclasses import dataclass
from datetime import timedelta

from app.core.errors import (
    AiReplyError,
    AiUnavailableError,
    ApplicationMovedOnError,
    ApplicationNotFoundError,
    JobAdTooThinError,
    ReviewItemNotFoundError,
)
from app.core.job_text import is_stub_ad
from app.core.keyed_lock import KeyedLock
from app.db.models import ApplicationStatus, ChangeSource, current_time
from app.modules.action_center.schemas import PasteAdResult
from app.modules.action_center.service import ActionRules
from app.modules.documents import DocumentService, LetterRecord
from app.modules.email_watcher import ReviewItem, ReviewQueue
from app.modules.inbox import InboxService
from app.modules.scoring import ScoringService
from app.modules.tracker import (
    ApplicationEdit,
    NewApplication,
    StatusUpdate,
    TrackedApplication,
    TrackerService,
)

# Two requests for one job (a double click, or the extension and the page) must not both create it.
MARK_LOCKS = KeyedLock()
MARKED_NOTE = "Marked as applied from the Action Center"
MARKED_WITHOUT_LETTER_NOTE = "Applied without a letter (marked from the Action Center)"
UNDONE_NOTE = "Undone from the Action Center"
CREATED_BY_MARK = 1


@dataclass(frozen=True)
class PasteParts:
    inbox: InboxService
    scoring: ScoringService
    documents: DocumentService


class AdPasteWorkflow:
    """A pasted ad is saved, the job is re-scored, and a qualifying job gets its letter."""

    def __init__(self, parts: PasteParts, rules: ActionRules) -> None:
        self._parts = parts
        self._rules = rules

    def paste(self, job_id: int, description: str) -> PasteAdResult:
        ad = description.strip()
        if is_stub_ad(ad):
            raise JobAdTooThinError(job_id, len(ad))
        self._parts.inbox.record_full_description(job_id, ad)
        fit = self._parts.scoring.score_job(job_id, self._rules.scoring)
        qualifies = fit.score >= self._rules.threshold
        letter, problem = self._write_letter(job_id) if qualifies else (None, "")
        job = self._parts.inbox.get_job(job_id)
        return PasteAdResult(job=job, fit=fit, qualifies=qualifies, letter=letter, problem=problem)

    def _write_letter(self, job_id: int) -> tuple[LetterRecord | None, str]:
        try:
            return self._parts.documents.draft_cover_letter(job_id), ""
        except (AiReplyError, AiUnavailableError) as error:
            return None, str(error)


@dataclass(frozen=True)
class ApplyParts:
    tracker: TrackerService
    inbox: InboxService
    documents: DocumentService


class ApplicationActions:
    def __init__(self, parts: ApplyParts, rules: ActionRules) -> None:
        self._tracker = parts.tracker
        self._inbox = parts.inbox
        self._documents = parts.documents
        self._rules = rules

    def mark_applied(self, job_id: int) -> TrackedApplication:
        with MARK_LOCKS.hold(job_id):
            return self._mark_applied(job_id)

    def _mark_applied(self, job_id: int) -> TrackedApplication:
        job = self._inbox.get_job(job_id)
        note = MARKED_NOTE if self._has_letter(job_id) else MARKED_WITHOUT_LETTER_NOTE
        moment = current_time()
        follow_up_on = (moment + timedelta(days=self._rules.follow_up_days)).date()
        existing = self._applications_for(job_id)
        if not existing:
            return self._tracker.record_application(
                NewApplication(
                    job_id=job.id,
                    title=job.title,
                    company=job.company,
                    url=job.url,
                    source=job.source,
                    status=ApplicationStatus.APPLIED,
                    applied_at=moment,
                    follow_up_on=follow_up_on,
                    note=note,
                )
            )
        application = existing[0]
        if application.status == ApplicationStatus.NEEDS_ACTION:
            update = StatusUpdate(
                status=ApplicationStatus.APPLIED, source=ChangeSource.MANUAL, note=note
            )
            self._tracker.change_status(application.id, update)
            edit = ApplicationEdit(applied_at=moment, follow_up_on=follow_up_on, next_step="")
            self._tracker.edit_application(application.id, edit)
        return self._tracker.get_application(application.id)

    def undo_applied(self, job_id: int) -> None:
        """Takes back a fresh "applied" mark; refused once the application has moved on."""
        existing = self._applications_for(job_id)
        if not existing:
            raise ApplicationNotFoundError(job_id)
        application = existing[0]
        events = self._tracker.list_history(application.id)
        if (
            application.status != ApplicationStatus.APPLIED
            or events[-1].source != ChangeSource.MANUAL
        ):
            raise ApplicationMovedOnError
        if len(events) == CREATED_BY_MARK:
            self._tracker.remove_application(application.id)
            return
        update = StatusUpdate(
            status=ApplicationStatus.NEEDS_ACTION, source=ChangeSource.MANUAL, note=UNDONE_NOTE
        )
        self._tracker.change_status(application.id, update)
        self._tracker.edit_application(application.id, ApplicationEdit(applied_at=None))

    def _applications_for(self, job_id: int) -> list[TrackedApplication]:
        return [item for item in self._tracker.list_applications(None) if item.job_id == job_id]

    def _has_letter(self, job_id: int) -> bool:
        return any(
            letter.text_deleted_at is None for letter in self._documents.list_letters(job_id)
        )

    def acknowledge_activity(self, application_id: int) -> TrackedApplication:
        self._tracker.edit_application(application_id, ApplicationEdit(employer_activity_at=None))
        return self._tracker.get_application(application_id)


class ReviewActions:
    def __init__(self, queue: ReviewQueue, tracker: TrackerService) -> None:
        self._queue = queue
        self._tracker = tracker

    def track(self, item_id: int) -> TrackedApplication:
        item = self._find(item_id)
        application = self._tracker.record_application(
            NewApplication(
                title=item.role_hint or item.subject,
                company=item.company_hint or item.sender,
                source=item.provider,
                status=ApplicationStatus.APPLIED,
                applied_at=item.received_at,
            )
        )
        self._queue.dismiss(item_id)
        return application

    def dismiss(self, item_id: int) -> None:
        self._find(item_id)
        self._queue.dismiss(item_id)

    def _find(self, item_id: int) -> ReviewItem:
        for item in self._queue.list_items():
            if item.id == item_id:
                return item
        raise ReviewItemNotFoundError(item_id)
