import re
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta

from app.adapters.mailbox import MailMessage, MailQuery
from app.core.errors import MailAccessError
from app.db.models import ApplicationStatus, ChangeSource
from app.modules.email_watcher.connections import ConnectionService
from app.modules.tracker import ApplicationEdit, StatusUpdate, TrackedApplication, TrackerService

AWAITING_REPLY = (ApplicationStatus.APPLIED, ApplicationStatus.WAITING)
SCAN_LIMIT = 300
SLACK = timedelta(days=1)
REPLIED_NOTE = "Replied, awaiting response"
THREAD_NOTE = "Found a reply in the mail thread"
AUTOMATIC_SUBJECT = re.compile(
    r"application (received|submitted|confirmation)|thank you for (your )?appl|"
    r"(we have|we've) received|received your application|thanks for applying",
    re.IGNORECASE,
)
EXCERPT_LINES = 2
EXCERPT_LENGTH = 280


@dataclass
class ScanReport:
    checked: int = 0
    already_replied: int = 0
    employer_wrote: int = 0
    problems: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class ScanInput:
    provider: str
    waiting: list[TrackedApplication]
    own_message_ids: frozenset[str]


@dataclass(frozen=True)
class Exchange:
    employer: MailMessage | None
    owner_at: datetime | None

    @property
    def last_at(self) -> datetime:
        moments = [item for item in (self.employer_at, self.owner_at) if item is not None]
        return max(moments)

    @property
    def employer_at(self) -> datetime | None:
        return self.employer.received_at if self.employer else None

    @property
    def owner_spoke_last(self) -> bool:
        return self.owner_at is not None and (
            self.employer_at is None or self.owner_at >= self.employer_at
        )


class ReplyScan:
    """Finds mail either way after an application, whatever its subject line."""

    def __init__(self, connections: ConnectionService, tracker: TrackerService) -> None:
        self._connections = connections
        self._tracker = tracker

    def scan(self, own_message_ids: frozenset[str]) -> ScanReport:
        report = ScanReport()
        waiting = [item for item in self._tracker.list_applications(None) if is_scannable(item)]
        report.checked = len(waiting)
        if not waiting:
            return report
        for provider in self._connections.connected_providers():
            try:
                self._scan_provider(ScanInput(provider, waiting, own_message_ids), report)
            except MailAccessError as error:
                report.problems.append(f"{provider}: {error}")
        return report

    def _scan_provider(self, scan: ScanInput, report: ScanReport) -> None:
        addresses = tuple(dict.fromkeys(item.contact_email.lower() for item in scan.waiting))
        since = min(item.applied_at for item in scan.waiting) - SLACK
        inbound = MailQuery(since, addresses, SCAN_LIMIT)
        outbound = replace(inbound, sent=True, sender_patterns=(), recipients=addresses)
        received = self._connections.read_messages(scan.provider, inbound)
        sent = [
            message
            for message in self._connections.read_messages(scan.provider, outbound)
            if message.message_id not in scan.own_message_ids
        ]
        for application in scan.waiting:
            exchange = find_exchange(application, received, sent)
            if exchange is not None:
                self._record(application, exchange, report)

    def _record(
        self, application: TrackedApplication, exchange: Exchange, report: ScanReport
    ) -> None:
        latest = application.last_exchange_at
        if latest is not None and exchange.last_at <= latest:
            return
        self._tracker.edit_application(
            application.id, ApplicationEdit(last_exchange_at=exchange.last_at)
        )
        if exchange.owner_spoke_last:
            self._mark_awaiting_response(application)
            report.already_replied += 1
        elif exchange.employer is not None:
            self._flag_employer(application, exchange.employer)
            report.employer_wrote += 1

    def _mark_awaiting_response(self, application: TrackedApplication) -> None:
        if application.status == ApplicationStatus.APPLIED:
            update = StatusUpdate(
                status=ApplicationStatus.WAITING, source=ChangeSource.EMAIL, note=THREAD_NOTE
            )
            self._tracker.change_status(application.id, update)
        edit = ApplicationEdit(next_step=REPLIED_NOTE, employer_activity_at=None)
        self._tracker.edit_application(application.id, edit)

    def _flag_employer(self, application: TrackedApplication, message: MailMessage) -> None:
        seen = application.employer_activity_at
        if seen is not None and seen >= message.received_at:
            return
        lines = [line.strip() for line in message.excerpt.splitlines() if line.strip()]
        edit = ApplicationEdit(
            next_step=f"Employer activity: {message.subject}",
            employer_activity_at=message.received_at,
            activity_sender=message.sender,
            activity_excerpt="\n".join(lines[:EXCERPT_LINES])[:EXCERPT_LENGTH],
        )
        self._tracker.edit_application(application.id, edit)


def is_scannable(application: TrackedApplication) -> bool:
    return (
        application.status in AWAITING_REPLY
        and bool(application.contact_email)
        and application.applied_at is not None
    )


def find_exchange(
    application: TrackedApplication, received: list[MailMessage], sent: list[MailMessage]
) -> Exchange | None:
    address = application.contact_email.lower()
    start = application.applied_at - SLACK
    theirs = [
        message
        for message in received
        if message.sender.lower() == address
        and message.received_at >= start
        and not AUTOMATIC_SUBJECT.search(message.subject)
    ]
    mine = [m for m in sent if m.recipient.lower() == address and m.received_at >= start]
    if not theirs and not mine:
        return None
    return Exchange(
        employer=max(theirs, key=lambda item: item.received_at) if theirs else None,
        owner_at=max(item.received_at for item in mine) if mine else None,
    )
