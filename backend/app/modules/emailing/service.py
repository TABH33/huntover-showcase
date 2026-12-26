import random
import re
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from pathlib import PurePath
from typing import Protocol
from zoneinfo import ZoneInfo

from app.adapters.application_email_writing import ApplicationEmailRequest, ApplicationEmailWriter
from app.adapters.cv_store import CvStore
from app.adapters.follow_up_writing import FollowUpRequest, FollowUpWriter
from app.adapters.mail_sender import Attachment, OutgoingMail, SentMail
from app.adapters.pdf_documents import FpdfRenderer, PdfRenderer
from app.core.ad_excerpt import excerpt_for_scoring
from app.core.closing_date import find_closing_date
from app.core.descriptions import describe_letter_facts
from app.core.errors import AiReplyError, AiUnavailableError, HuntOverError, MailAccessError
from app.core.job_text import company_key, is_stub_ad, short_title
from app.core.names import display_name
from app.db.models import ApplicationStatus, ProfileData, current_time
from app.modules.applied import AppliedJobsService
from app.modules.documents import DocumentService
from app.modules.emailing.follow_up_rules import (
    FollowUpContext,
    follow_up_problem,
    original_email,
    reply_subject,
    send_problem,
)
from app.modules.emailing.repository import OutboxRepository
from app.modules.emailing.rules import (
    EmailRules,
    SendCalendar,
    business_calendar,
    is_in_hours,
    is_in_window,
    is_preview,
    is_urgent,
    needs_approval,
    recipient_problem,
    urgent_calendar,
)
from app.modules.emailing.schemas import (
    AuditEntry,
    EmailKind,
    NewOutbound,
    OutboundRecord,
    OutboundStatus,
    OutboxSummary,
    PrepareOutcome,
    PrepareReport,
)
from app.modules.inbox import InboxService, JobRecord
from app.modules.profile import ProfileService
from app.modules.tracker import ApplicationEdit, NewApplication, TrackedApplication, TrackerService

PROVIDER = "gmail"
SCHEDULE_DAYS_AHEAD = 14
WEEK_DAYS = 7
SPECULATIVE_TITLE = "Speculative CV (no open role)"
COUNTED = (OutboundStatus.QUEUED, OutboundStatus.SENT)
BLOCKING = (OutboundStatus.PENDING_APPROVAL, OutboundStatus.QUEUED, OutboundStatus.SENT)
ROLE_NOISE = frozenset({"graduate", "junior", "senior", "intern", "engineer", "developer"})
FILE_SAFE = re.compile(r"[^A-Za-z0-9]+")


class SendingPort(Protocol):
    def can_send(self, provider: str) -> bool: ...

    def send_message(self, provider: str, mail: OutgoingMail) -> SentMail: ...


@dataclass(frozen=True)
class EmailParties:
    outbox: OutboxRepository
    jobs: InboxService
    tracker: TrackerService
    applied: AppliedJobsService


@dataclass(frozen=True)
class EmailTools:
    profiles: ProfileService
    writer: ApplicationEmailWriter
    documents: DocumentService
    mail: SendingPort
    cv_store: CvStore
    follow_up_writer: FollowUpWriter


@dataclass(frozen=True)
class EmailConfig:
    rules: EmailRules
    follow_up_days: int = 10
    now: Callable[[], datetime] = current_time
    rng: random.Random = field(default_factory=random.Random)
    pdf: PdfRenderer = field(default_factory=FpdfRenderer)


def attachment_names(job: JobRecord, profile: ProfileData) -> tuple[str, ...]:
    name = FILE_SAFE.sub("_", profile.full_name).strip("_")
    suffix = PurePath(profile.cv_file).suffix.lower()
    cv_name = f"{name}_CV{suffix}"
    if job.apply_email_speculative:
        return (cv_name,)
    company = FILE_SAFE.sub("_", job.company).strip("_")
    return (cv_name, f"{name}_Cover_Letter_{company}.pdf")


class EmailApplicationService:
    """Application emails: guarded, previewed first, spaced out, and always on the audit log."""

    def __init__(self, parties: EmailParties, tools: EmailTools, config: EmailConfig) -> None:
        self._parties = parties
        self._tools = tools
        self._config = config
        self._rules = config.rules

    def prepare_all(self, jobs: list[JobRecord], minimum_score: int) -> PrepareReport:
        report = PrepareReport()
        wanted = [job for job in jobs if (job.fit_score or 0) >= minimum_score and job.apply_email]
        for job in sorted(wanted, key=lambda item: -(item.fit_score or 0)):
            outcome = self.prepare(job)
            if outcome.skipped_because:
                report.skipped.append(outcome)
                continue
            report.prepared += 1
            record = self._parties.outbox.find(outcome.outbound_id or 0)
            if record and record.status == OutboundStatus.QUEUED:
                report.queued += 1
            else:
                report.pending_approval += 1
        return report

    def prepare(self, job: JobRecord) -> PrepareOutcome:
        reason = self._refusal(job)
        if reason:
            return PrepareOutcome(job_id=job.id, skipped_because=reason)
        try:
            record = self._draft(job)
        except (AiReplyError, AiUnavailableError, HuntOverError) as error:
            return PrepareOutcome(job_id=job.id, skipped_because=f"could not write it: {error}")
        return PrepareOutcome(job_id=job.id, outbound_id=record.id)

    def own_message_ids(self) -> frozenset[str]:
        records = self._parties.outbox.list_all()
        return frozenset(item.provider_message_id for item in records if item.provider_message_id)

    def prepare_follow_ups(
        self, applications: list[TrackedApplication], limit: int
    ) -> PrepareReport:
        report = PrepareReport()
        for application in applications:
            if report.prepared >= limit:
                break
            outcome = self.prepare_follow_up(application)
            if outcome.skipped_because:
                report.skipped.append(outcome)
                continue
            report.prepared += 1
            queued = self._parties.outbox.find(outcome.outbound_id or 0)
            if queued and queued.status == OutboundStatus.QUEUED:
                report.queued += 1
            else:
                report.pending_approval += 1
        return report

    def prepare_follow_up(self, application: TrackedApplication) -> PrepareOutcome:
        outbox = self._parties.outbox.list_all()
        context = FollowUpContext(self._config.now(), self._config.follow_up_days, outbox)
        problem = follow_up_problem(application, context)
        if problem:
            return PrepareOutcome(job_id=application.job_id, skipped_because=problem)
        try:
            record = self._draft_follow_up(application, outbox)
        except (AiReplyError, AiUnavailableError, HuntOverError) as error:
            reason = f"could not write it: {error}"
            return PrepareOutcome(job_id=application.job_id, skipped_because=reason)
        return PrepareOutcome(job_id=application.job_id, outbound_id=record.id)

    def approve(self, outbound_id: int) -> OutboundRecord:
        record = self._get(outbound_id)
        if record.status != OutboundStatus.PENDING_APPROVAL:
            raise HuntOverError(f"Email {outbound_id} is not waiting for approval.")
        self._parties.outbox.add_audit(outbound_id, "approved", "approved by the owner")
        return self._queue(record)

    def edit(self, outbound_id: int, body: str) -> OutboundRecord:
        record = self._get(outbound_id)
        if record.status not in (OutboundStatus.PENDING_APPROVAL, OutboundStatus.QUEUED):
            raise HuntOverError(f"Email {outbound_id} can no longer be edited.")
        self._parties.outbox.add_audit(outbound_id, "edited", "body edited by the owner")
        return self._parties.outbox.update(outbound_id, {"body": body.strip()})

    def cancel(self, outbound_id: int) -> OutboundRecord:
        record = self._get(outbound_id)
        if record.status in (OutboundStatus.SENT, OutboundStatus.BOUNCED):
            raise HuntOverError(f"Email {outbound_id} was already sent.")
        self._parties.outbox.add_audit(outbound_id, "cancelled", "cancelled by the owner")
        return self._parties.outbox.update(outbound_id, {"status": OutboundStatus.CANCELLED})

    def dispatch_due(self) -> OutboundRecord | None:
        now = self._config.now()
        if not self._rules.enabled or not self._tools.mail.can_send(PROVIDER):
            return None
        if not is_in_hours(now, self._rules) or self._count_on(now) >= self._rules.daily_cap:
            return None
        open_day = is_in_window(now, self._rules)
        due = [
            item
            for item in self._parties.outbox.list_all()
            if item.status == OutboundStatus.QUEUED
            and item.scheduled_for is not None
            and item.scheduled_for <= now
            and (open_day or self._is_urgent(item))
        ]
        due.sort(key=lambda item: item.scheduled_for)
        return self._send(due[0]) if due else None

    def mark_bounced(self, address: str, detail: str) -> int:
        sent = [
            item
            for item in self._parties.outbox.list_all()
            if item.to_address.lower() == address.lower() and item.status == OutboundStatus.SENT
        ]
        for item in sent:
            self._parties.outbox.update(
                item.id, {"status": OutboundStatus.BOUNCED, "error": detail}
            )
            self._parties.outbox.add_audit(item.id, "bounced", detail)
        return len(sent)

    def read_audit(self, outbound_id: int) -> list[AuditEntry]:
        self._get(outbound_id)
        return self._parties.outbox.list_audit(outbound_id)

    def list_outbox(self) -> list[OutboundRecord]:
        records = self._parties.outbox.list_all()
        return [self._with_attachment_names(record) for record in records]

    def _with_attachment_names(self, record: OutboundRecord) -> OutboundRecord:
        if record.status not in (OutboundStatus.PENDING_APPROVAL, OutboundStatus.QUEUED):
            return record
        if record.kind == EmailKind.FOLLOW_UP or record.job_id is None:
            return record
        job = self._parties.jobs.get_job(record.job_id)
        names = attachment_names(job, self._tools.profiles.get_profile())
        return record.model_copy(update={"attachments": list(names)})

    def summarize(self) -> OutboxSummary:
        items = self._parties.outbox.list_all()
        now = self._config.now()

        def count(status: OutboundStatus) -> int:
            return sum(1 for item in items if item.status == status)

        return OutboxSummary(
            enabled=self._rules.enabled,
            can_send=self._tools.mail.can_send(PROVIDER),
            pending_approval=count(OutboundStatus.PENDING_APPROVAL),
            queued=count(OutboundStatus.QUEUED),
            sent=count(OutboundStatus.SENT),
            bounced=count(OutboundStatus.BOUNCED),
            sent_today=self._count_on(now, (OutboundStatus.SENT,)),
            daily_cap=self._rules.daily_cap,
            preview=is_preview(self._first_email_at(items), now, self._rules),
        )

    def _refusal(self, job: JobRecord) -> str:
        outbox = self._parties.outbox.list_all()
        bad = {item.to_address.lower() for item in outbox if item.status == OutboundStatus.BOUNCED}
        problem = recipient_problem(job, bad)
        if not problem and not self._tools.profiles.get_profile().cv_file:
            problem = "no original CV file is stored on the profile; import the CV again"
        problem = problem or self._history_problem(job, outbox)
        if not problem and not self._parties.applied.recommendable([job]):
            problem = "already applied, or the company is in its cooldown"
        return problem

    def _history_problem(self, job: JobRecord, outbox: list[OutboundRecord]) -> str:
        key = company_key(job.company)
        speculative = job.apply_email_speculative
        days = (
            self._rules.speculative_company_days
            if speculative
            else self._rules.company_cooldown_days
        )
        since = self._config.now() - timedelta(days=days)
        for item in outbox:
            if item.status not in BLOCKING:
                continue
            if item.job_id == job.id:
                return "an email for this job already exists"
            if item.company_key == key and (item.sent_at or item.created_at) >= since:
                return f"this company was emailed in the last {days} days"
        over_weekly_cap = self._speculative_this_week(outbox) >= self._rules.speculative_weekly_cap
        return (
            "the weekly limit for speculative emails is used"
            if speculative and over_weekly_cap
            else ""
        )

    def _speculative_this_week(self, outbox: list[OutboundRecord]) -> int:
        week_ago = self._config.now() - timedelta(days=WEEK_DAYS)
        return sum(
            1
            for item in outbox
            if item.kind == EmailKind.SPECULATIVE
            and item.status in BLOCKING
            and (item.sent_at or item.created_at) >= week_ago
        )

    def _draft(self, job: JobRecord) -> OutboundRecord:
        profile = self._tools.profiles.get_profile()
        job_text = job.as_text()
        if not job.apply_email_speculative:
            self._letter_text(job)
        speculative = job.apply_email_speculative
        request = ApplicationEmailRequest(
            title=short_title(job.title),
            company=job.company,
            candidate_facts=describe_letter_facts(profile, "", "" if speculative else job_text),
            speculative=speculative,
        )
        drafted = self._tools.writer.write(request)
        needs_review = needs_approval(drafted.flags, job.fit_score, self._rules)
        in_preview = is_preview(
            self._first_email_at(self._parties.outbox.list_all()), self._config.now(), self._rules
        )
        new = NewOutbound(
            job_id=job.id,
            company_key=company_key(job.company),
            company=job.company,
            to_address=job.apply_email.strip().lower(),
            kind=EmailKind.SPECULATIVE if speculative else EmailKind.APPLICATION,
            subject=speculative_subject(profile)
            if speculative
            else application_subject(job, profile),
            body=drafted.body,
            flags=drafted.flags,
            fit_score=job.fit_score,
            status=OutboundStatus.PENDING_APPROVAL,
        )
        record = self._parties.outbox.add(new)
        self._parties.outbox.add_audit(record.id, "drafted", f"written by {drafted.provider}")
        if needs_review or in_preview:
            reason = "flagged by the fact-check" if drafted.flags else "waiting for approval"
            self._parties.outbox.add_audit(record.id, "held", reason)
            return record
        return self._queue(record)

    def _is_urgent(self, record: OutboundRecord) -> bool:
        if record.kind == EmailKind.FOLLOW_UP:
            return False
        job = self._parties.jobs.get_job(record.job_id or 0)
        today = self._config.now().astimezone(ZoneInfo(self._rules.timezone)).date()
        return is_urgent(find_closing_date(job.description, today), today)

    def _calendar_for(self, record: OutboundRecord) -> SendCalendar:
        if self._is_urgent(record):
            self._parties.outbox.add_audit(
                record.id, "urgent", "the ad closes before the next business day"
            )
            return urgent_calendar(self._rules, self._config.rng)
        return business_calendar(self._rules, self._config.rng)

    def _draft_follow_up(
        self, application: TrackedApplication, outbox: list[OutboundRecord]
    ) -> OutboundRecord:
        job = self._parties.jobs.get_job(application.job_id)
        profile = self._tools.profiles.get_profile()
        request = FollowUpRequest(
            title=short_title(application.title),
            company=application.company,
            applied_on=(application.applied_at or self._config.now()).date(),
            candidate_facts=describe_letter_facts(profile, "", job.as_text()),
            ad_excerpt=excerpt_for_scoring(job.as_text()),
        )
        drafted = self._tools.follow_up_writer.write(request)
        original = original_email(outbox, job.id, application.contact_email)
        record = self._parties.outbox.add(
            NewOutbound(
                job_id=job.id,
                company_key=company_key(job.company),
                company=job.company,
                kind=EmailKind.FOLLOW_UP,
                to_address=application.contact_email.strip().lower(),
                subject=reply_subject(original, f"Following up: {request.title}"),
                body=drafted.body,
                flags=drafted.flags,
                fit_score=job.fit_score,
                status=OutboundStatus.PENDING_APPROVAL,
            )
        )
        self._parties.outbox.add_audit(
            record.id, "drafted", "follow-up to send in the original thread"
        )
        in_preview = is_preview(self._first_follow_up_at(outbox), self._config.now(), self._rules)
        if drafted.flags or in_preview:
            reason = "flagged by the fact-check" if drafted.flags else "waiting for approval"
            self._parties.outbox.add_audit(record.id, "held", reason)
            return record
        return self._queue(record)

    @staticmethod
    def _first_follow_up_at(items: list[OutboundRecord]) -> datetime | None:
        moments = [item.created_at for item in items if item.kind == EmailKind.FOLLOW_UP]
        return min(moments) if moments else None

    def _queue(self, record: OutboundRecord) -> OutboundRecord:
        scheduled = self._find_slot(self._calendar_for(record))
        self._parties.outbox.add_audit(record.id, "queued", f"to send at {scheduled:%d %b %H:%M}")
        return self._parties.outbox.update(
            record.id, {"status": OutboundStatus.QUEUED, "scheduled_for": scheduled}
        )

    def _find_slot(self, calendar: SendCalendar) -> datetime:
        now = self._config.now()
        last = self._last_slot()
        earliest = now if last is None else max(now, last)
        scheduled = calendar.first_slot(earliest)
        for _ in range(SCHEDULE_DAYS_AHEAD):
            if self._count_on(scheduled) < self._rules.daily_cap:
                return scheduled
            tomorrow = scheduled + timedelta(days=1)
            scheduled = calendar.next_morning(tomorrow.replace(hour=0, minute=0))
        return scheduled

    def _last_slot(self) -> datetime | None:
        moments = [
            item.scheduled_for or item.sent_at
            for item in self._parties.outbox.list_all()
            if item.status in COUNTED and (item.scheduled_for or item.sent_at)
        ]
        return max(moments) if moments else None

    def _count_on(self, moment: datetime, statuses: tuple = COUNTED) -> int:
        zone = ZoneInfo(self._rules.timezone)
        day = moment.astimezone(zone).date()
        total = 0
        for item in self._parties.outbox.list_all():
            when = item.sent_at if item.status == OutboundStatus.SENT else item.scheduled_for
            if item.status in statuses and when and when.astimezone(zone).date() == day:
                total += 1
        return total

    def _send(self, record: OutboundRecord) -> OutboundRecord:
        problem = send_problem(record, self._parties.outbox.list_all())
        if problem:
            self._parties.outbox.add_audit(record.id, "blocked", problem)
            return self._parties.outbox.update(
                record.id, {"status": OutboundStatus.CANCELLED, "error": problem}
            )
        job = self._parties.jobs.get_job(record.job_id or 0)
        profile = self._tools.profiles.get_profile()
        mail = self._compose(record, job, profile)
        try:
            sent = self._tools.mail.send_message(PROVIDER, mail)
        except MailAccessError as error:
            self._parties.outbox.add_audit(record.id, "failed", str(error))
            return self._parties.outbox.update(
                record.id, {"status": OutboundStatus.FAILED, "error": str(error)}
            )
        moment = self._config.now()
        self._parties.outbox.add_audit(
            record.id, "sent", f"message {sent.message_id} to {record.to_address}"
        )
        if record.kind == EmailKind.FOLLOW_UP:
            self._note_follow_up(record, moment)
        else:
            self._record_application(job, record, moment)
        return self._parties.outbox.update(
            record.id,
            {
                "status": OutboundStatus.SENT,
                "sent_at": moment,
                "provider_message_id": sent.message_id,
                "thread_id": sent.thread_id,
                "rfc_message_id": sent.rfc_message_id,
            },
        )

    def _compose(
        self, record: OutboundRecord, job: JobRecord, profile: ProfileData
    ) -> OutgoingMail:
        base = OutgoingMail(
            to_address=record.to_address,
            subject=record.subject,
            body=compose_message(record.body, profile),
            from_name=display_name(profile.full_name),
        )
        if record.kind != EmailKind.FOLLOW_UP:
            return replace(base, attachments=self._attachments(job, profile))
        original = original_email(self._parties.outbox.list_all(), job.id, record.to_address)
        if original is None:
            return base
        return replace(
            base, thread_id=original.thread_id, reply_to_message_id=original.rfc_message_id
        )

    def _note_follow_up(self, record: OutboundRecord, moment: datetime) -> None:
        for application in self._parties.tracker.list_applications(None):
            if application.job_id == record.job_id:
                edit = ApplicationEdit(next_step=f"Followed up on {moment:%d %b}, awaiting reply")
                self._parties.tracker.edit_application(application.id, edit)

    def _attachments(self, job: JobRecord, profile: ProfileData) -> tuple[Attachment, ...]:
        cv_name, *letter_names = attachment_names(job, profile)
        cv_file = Attachment(cv_name, self._tools.cv_store.read(profile.cv_file))
        if not letter_names:
            return (cv_file,)
        letter = self._config.pdf.render("", self._letter_text(job).split("\n\n"))
        return (cv_file, Attachment(letter_names[0], letter))

    def _letter_text(self, job: JobRecord) -> str:
        documents = self._tools.documents
        written = [x for x in documents.list_letters(job.id) if x.text_deleted_at is None]
        if written:
            return written[-1].text
        if is_stub_ad(job.description):
            return documents.draft_title_based_letter(job.id).text
        return documents.draft_cover_letter(job.id).text

    def _record_application(self, job: JobRecord, record: OutboundRecord, moment: datetime) -> None:
        self._parties.tracker.record_application(
            NewApplication(
                job_id=job.id,
                title=SPECULATIVE_TITLE if job.apply_email_speculative else job.title,
                company=job.company,
                url=job.url,
                source=job.source,
                status=ApplicationStatus.APPLIED,
                next_step=f"Emailed {record.to_address}",
                contact_email=record.to_address,
                follow_up_on=(moment + timedelta(days=self._config.follow_up_days)).date(),
                applied_at=moment,
            )
        )

    def _get(self, outbound_id: int) -> OutboundRecord:
        record = self._parties.outbox.find(outbound_id)
        if record is None:
            raise HuntOverError(f"Email {outbound_id} was not found.")
        return record

    @staticmethod
    def _first_email_at(items: list[OutboundRecord]) -> datetime | None:
        moments = [item.created_at for item in items if item.kind == EmailKind.APPLICATION]
        return min(moments) if moments else None


def application_subject(job: JobRecord, profile: ProfileData) -> str:
    return f"Application: {short_title(job.title)} \u2013 {profile.full_name}"


def speculative_subject(profile: ProfileData) -> str:
    focus = describe_focus(profile.target_roles)
    return f"CV for future {focus} roles - {display_name(profile.full_name)}"


def describe_focus(target_roles: list[str]) -> str:
    areas: dict[str, None] = {}
    for role in target_roles:
        words = [word for word in role.split() if word.lower() not in ROLE_NOISE]
        if words:
            areas[" ".join(words)] = None
    ordered = sorted(areas, key=lambda area: not area.isupper())
    return " / ".join(area if area.isupper() else area.lower() for area in ordered) or "software"


def compose_message(body: str, profile: ProfileData) -> str:
    contact = [detail for detail in (profile.phone, profile.email, profile.linkedin) if detail]
    signature = "\n".join([profile.full_name, *contact])
    return f"Dear Hiring Team,\n\n{body}\n\nKind regards,\n{signature}"
