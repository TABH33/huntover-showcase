from dataclasses import replace
from datetime import datetime

from app.adapters.email_classification import EmailCategory, EmailClassification, EmailClassifier
from app.adapters.email_templates.seek import read_reply_subject
from app.adapters.mailbox import MailMessage
from app.db.models import ApplicationStatus, ChangeSource
from app.modules.email_watcher.addresses import (
    FREE_MAIL_DOMAINS,
    domain_of,
    is_within_domain,
    site_name,
)
from app.modules.email_watcher.discovery import JobDiscovery, NoJobDiscovery
from app.modules.email_watcher.matcher import build_evidence, match_application
from app.modules.email_watcher.repository import MailLedger
from app.modules.email_watcher.schemas import ProcessOutcome, TriageResult
from app.modules.email_watcher.status_rules import decide_change
from app.modules.tracker import ApplicationEdit, StatusUpdate, TrackedApplication, TrackerService

AUTOMATIC_CATEGORIES = (
    EmailCategory.ACKNOWLEDGEMENT,
    EmailCategory.CLOSED,
    EmailCategory.OTHER,
    EmailCategory.JOB_ALERT,
)


class MailTriage:
    def __init__(
        self, classifier: EmailClassifier, tracker: TrackerService, ledger: MailLedger
    ) -> None:
        self._classifier = classifier
        self._tracker = tracker
        self._ledger = ledger
        self._discovery: JobDiscovery = NoJobDiscovery()
        self._platform_domains: tuple[str, ...] = ()

    def with_discovery(self, discovery: JobDiscovery) -> "MailTriage":
        triage = MailTriage(self._classifier, self._tracker, self._ledger)
        triage._discovery = discovery
        triage._platform_domains = self._platform_domains
        return triage

    def with_platform_domains(self, domains: list[str]) -> "MailTriage":
        triage = MailTriage(self._classifier, self._tracker, self._ledger)
        triage._discovery = self._discovery
        triage._platform_domains = tuple(domains)
        return triage

    def reply_addresses(self) -> list[str]:
        applications = self._tracker.list_applications(None)
        return [item.contact_email for item in applications if item.contact_email]

    def applied_companies(self) -> list[str]:
        applications = self._tracker.list_applications(None)
        return [item.company for item in applications]

    def processed_ids(self, provider: str) -> frozenset[str]:
        return self._ledger.processed_ids(provider)

    def is_new(self, provider: str, message: MailMessage) -> bool:
        return not self._ledger.is_processed(provider, message.message_id)

    def process(self, provider: str, message: MailMessage) -> TriageResult:
        classification = self._classifier.classify(message)
        if classification.category == EmailCategory.JOB_ALERT:
            return self._record_alert(provider, message, classification)
        if classification.category == EmailCategory.CLOSED and classification.job_url:
            self._discovery.expire(classification.job_url)
        matched = self._find_match(classification, message)
        if matched is not None:
            self._learn_contact(matched, message)
            self._note_exchange(matched, classification, message)
            outcome = self._update_application(matched, classification, message)
            result = TriageResult(outcome, classification, matched.id)
        else:
            outcome = self._queue_for_review(provider, message, classification)
            result = TriageResult(outcome, classification)
        self._ledger.mark_processed(provider, message.message_id)
        return result

    def process_sent(self, provider: str, message: MailMessage) -> bool:
        target = read_reply_subject(message.subject)
        matched = None
        if target is not None:
            company, role = target
            classification = EmailClassification(
                category=EmailCategory.EMPLOYER_ACTIVITY, company=company, role=role
            )
            sent_to = replace(message, sender=message.recipient)
            matched = self._find_match(classification, sent_to)
        if matched is not None:
            self._mark_replied(matched, message)
        self._ledger.mark_processed(provider, message.message_id)
        return matched is not None

    def _note_exchange(
        self,
        application: TrackedApplication,
        classification: EmailClassification,
        message: MailMessage,
    ) -> None:
        if classification.category in AUTOMATIC_CATEGORIES:
            return
        self._record_exchange(application, message.received_at)

    def _record_exchange(self, application: TrackedApplication, moment: datetime) -> None:
        latest = application.last_exchange_at
        if latest is None or moment > latest:
            edit = ApplicationEdit(last_exchange_at=moment)
            self._tracker.edit_application(application.id, edit)

    def _mark_replied(self, application: TrackedApplication, message: MailMessage) -> None:
        self._record_exchange(application, message.received_at)
        activity_at = application.employer_activity_at
        if activity_at is not None and message.received_at < activity_at:
            return
        sent_on = message.received_at.strftime("%d %b")
        edit = ApplicationEdit(
            next_step=f"Replied to the employer on {sent_on}, awaiting response",
            employer_activity_at=None,
        )
        self._tracker.edit_application(application.id, edit)

    def _record_alert(
        self, provider: str, message: MailMessage, classification: EmailClassification
    ) -> TriageResult:
        source = f"{site_name(message.sender)}_alert"
        found = self._discovery.discover(classification.listings, source)
        self._ledger.mark_processed(provider, message.message_id)
        return TriageResult(ProcessOutcome.DISCOVERED, classification, jobs_found=found)

    def rematch_review(self) -> int:
        resolved = 0
        for item in self._ledger.list_review():
            classification = EmailClassification(
                category=EmailCategory(item.category),
                company=item.company_hint,
                role=item.role_hint,
            )
            message = MailMessage(
                str(item.id), item.sender, item.subject, item.excerpt, item.received_at
            )
            matched = self._find_match(classification, message)
            if matched is not None:
                self._update_application(matched, classification, message)
                self._ledger.remove_review(item.id)
                resolved += 1
        return resolved

    def _find_match(
        self, classification: EmailClassification, message: MailMessage
    ) -> TrackedApplication | None:
        applications = self._tracker.list_applications(None)
        return match_application(build_evidence(classification, message), applications)

    def _update_application(
        self,
        application: TrackedApplication,
        classification: EmailClassification,
        message: MailMessage,
    ) -> ProcessOutcome:
        if classification.category == EmailCategory.EMPLOYER_ACTIVITY:
            return self._flag_employer_activity(application, classification, message)
        change = decide_change(classification.category, application.status)
        if change is None:
            return ProcessOutcome.IGNORED
        note = f"Email from {message.sender}: {message.subject}"
        update = StatusUpdate(status=change.status, source=ChangeSource.EMAIL, note=note)
        self._tracker.change_status(application.id, update)
        if change.next_step:
            edit = ApplicationEdit(next_step=change.next_step)
            self._tracker.edit_application(application.id, edit)
        return ProcessOutcome.UPDATED

    def _flag_employer_activity(
        self,
        application: TrackedApplication,
        classification: EmailClassification,
        message: MailMessage,
    ) -> ProcessOutcome:
        if application.status in (ApplicationStatus.REJECTED, ApplicationStatus.CLOSED):
            return ProcessOutcome.IGNORED
        edit = ApplicationEdit(
            next_step=f"Employer activity: {message.subject}",
            employer_activity_at=message.received_at,
            activity_sender=classification.employer_name or message.sender,
            activity_excerpt=classification.employer_message or first_lines(message.excerpt),
        )
        self._tracker.edit_application(application.id, edit)
        return ProcessOutcome.UPDATED

    def _learn_contact(self, application: TrackedApplication, message: MailMessage) -> None:
        domain = domain_of(message.sender)
        is_shared = domain in FREE_MAIL_DOMAINS or any(
            is_within_domain(domain, platform) for platform in self._platform_domains
        )
        if application.contact_email or is_shared:
            return
        self._tracker.edit_application(
            application.id, ApplicationEdit(contact_email=message.sender)
        )

    def _queue_for_review(
        self, provider: str, message: MailMessage, classification: EmailClassification
    ) -> ProcessOutcome:
        if classification.category == EmailCategory.OTHER:
            return ProcessOutcome.IGNORED
        self._ledger.add_review(provider, message, classification)
        return ProcessOutcome.REVIEW


def first_lines(text: str, count: int = 2, limit: int = 280) -> str:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return "\n".join(lines[:count])[:limit]
