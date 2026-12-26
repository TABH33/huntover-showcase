from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import timedelta

from app.adapters.mailbox import MailMessage, MailQuery
from app.core.errors import AiReplyError, MailAccessError
from app.db.models import current_time
from app.modules.email_watcher.bounces import (
    BOUNCE_SENDERS,
    BounceHandler,
    NoBounceHandler,
    find_bounced_address,
    is_bounce,
)
from app.modules.email_watcher.connections import ConnectionService
from app.modules.email_watcher.filter import JobMailFilter
from app.modules.email_watcher.schemas import ProcessOutcome, SyncItem, SyncReport, TriageResult
from app.modules.email_watcher.triage import MailTriage

OVERLAP = timedelta(days=1)

ProgressListener = Callable[[SyncReport], None]


def ignore_progress(report: SyncReport) -> None:
    """Default listener for callers that do not track progress."""


@dataclass(frozen=True)
class SyncRules:
    job_sender_domains: list[str]
    lookback_days: int
    max_messages: int


class SyncService:
    def __init__(
        self, connections: ConnectionService, triage: MailTriage, rules: SyncRules
    ) -> None:
        self._connections = connections
        self._triage = triage
        self._rules = rules
        self._bounces: BounceHandler = NoBounceHandler()
        self._on_progress = ignore_progress

    def with_bounce_handler(self, handler: BounceHandler) -> "SyncService":
        service = SyncService(self._connections, self._triage, self._rules)
        service._bounces = handler
        return service

    def sync(self, on_progress: ProgressListener = ignore_progress) -> SyncReport:
        report = SyncReport()
        self._on_progress = on_progress
        job_filter = JobMailFilter(
            self._rules.job_sender_domains,
            self._triage.reply_addresses(),
            self._triage.applied_companies(),
        )
        for provider in self._connections.connected_providers():
            self._sync_provider(provider, job_filter, report)
        return report

    def _sync_provider(self, provider: str, job_filter: JobMailFilter, report: SyncReport) -> None:
        started_at = current_time()
        query = MailQuery(
            since=self._find_start(provider),
            sender_patterns=job_filter.sender_patterns,
            limit=self._rules.max_messages,
            skip_ids=self._triage.processed_ids(provider),
            keywords=job_filter.keywords,
        )
        try:
            messages = self._connections.read_messages(provider, query)
        except MailAccessError as error:
            report.problems.append(f"{provider}: {error}")
            return
        report.fetched += len(messages)
        related = [
            message
            for message in messages
            if job_filter.accepts(message) and self._triage.is_new(provider, message)
        ]
        report.job_related += len(related)
        self._on_progress(report)
        for message in related:
            self._handle(provider, message, report)
        self._record_replies(provider, query, report)
        self._record_bounces(provider, query, report)
        if not report.failed:
            self._connections.mark_synced(provider, started_at)

    def _record_replies(self, provider: str, received: MailQuery, report: SyncReport) -> None:
        query = replace(received, sent=True, sender_patterns=(), keywords=())
        try:
            sent = self._connections.read_messages(provider, query)
        except MailAccessError as error:
            report.problems.append(f"{provider}: could not read sent mail: {error}")
            return
        for message in sent:
            if self._triage.is_new(provider, message) and self._triage.process_sent(
                provider, message
            ):
                report.replies_found += 1

    def _record_bounces(self, provider: str, received: MailQuery, report: SyncReport) -> None:
        if isinstance(self._bounces, NoBounceHandler):
            return
        query = replace(received, sender_patterns=BOUNCE_SENDERS, keywords=(), skip_ids=frozenset())
        try:
            messages = self._connections.read_messages(provider, query)
        except MailAccessError as error:
            report.problems.append(f"{provider}: could not read bounces: {error}")
            return
        for message in messages:
            address = find_bounced_address(message) if is_bounce(message) else ""
            if address and self._bounces.mark_bounced(address, message.subject):
                report.bounces_found += 1

    def _handle(self, provider: str, message: MailMessage, report: SyncReport) -> None:
        try:
            result = self._triage.process(provider, message)
        except AiReplyError as error:
            report.failed += 1
            report.problems.append(f"{provider}: could not classify '{message.subject}': {error}")
            return
        match result.outcome:
            case ProcessOutcome.UPDATED:
                report.updated += 1
            case ProcessOutcome.REVIEW:
                report.sent_to_review += 1
            case ProcessOutcome.IGNORED:
                report.ignored += 1
            case ProcessOutcome.DISCOVERED:
                report.jobs_discovered += result.jobs_found
        report.items.append(describe_item(provider, message, result))
        self._on_progress(report)

    def _find_start(self, provider: str):
        last = self._connections.last_synced_at(provider)
        if last is None:
            return current_time() - timedelta(days=self._rules.lookback_days)
        return last - OVERLAP


def describe_item(provider: str, message: MailMessage, result: TriageResult) -> SyncItem:
    return SyncItem(
        provider=provider,
        sender=message.sender,
        subject=message.subject,
        received_at=message.received_at,
        category=result.classification.category,
        company=result.classification.company,
        role=result.classification.role,
        outcome=result.outcome,
        application_id=result.application_id,
    )
