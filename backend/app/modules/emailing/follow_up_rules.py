"""Pure rules for follow-up emails: who may be chased, and which thread the chase belongs to."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from app.db.models import ApplicationStatus
from app.modules.emailing.rules import is_no_reply, is_system_address
from app.modules.emailing.schemas import EmailKind, OutboundRecord, OutboundStatus
from app.modules.tracker import TrackedApplication

AWAITING_REPLY = (ApplicationStatus.APPLIED, ApplicationStatus.WAITING)
ORIGINAL_KINDS = (EmailKind.APPLICATION, EmailKind.SPECULATIVE)


@dataclass(frozen=True)
class FollowUpContext:
    now: datetime
    after_days: int
    outbox: list[OutboundRecord]


def follow_up_problem(application: TrackedApplication, context: FollowUpContext) -> str:
    address = application.contact_email.strip().lower()
    original = original_email(context.outbox, application.job_id, address)
    checks = (
        (application.status not in AWAITING_REPLY, "the application is not waiting for a reply"),
        (not address, "no contact email for this application"),
        (is_no_reply(address), "the contact address is a no-reply address"),
        (is_system_address(address), "the contact address is a shared or system mailbox"),
        (address in bounced_addresses(context.outbox), "the address bounced before"),
        (not has_thread(original), "there is no Gmail thread of ours to reply in"),
        (has_exchange(application), "the employer or you already wrote after the application"),
        (is_too_soon(application, context), "it is too soon to follow up"),
        (has_follow_up(context.outbox, application.job_id), "a follow-up was already prepared"),
    )
    return next((reason for failed, reason in checks if failed), "")


def send_problem(record: OutboundRecord, outbox: list[OutboundRecord]) -> str:
    """The same address and thread rules once more at send time, for emails queued earlier."""
    if record.kind != EmailKind.FOLLOW_UP:
        return ""
    address = record.to_address.strip().lower()
    if is_no_reply(address) or is_system_address(address):
        return "a follow-up never goes to a no-reply, shared or system mailbox"
    if not has_thread(original_email(outbox, record.job_id or 0, address)):
        return "a follow-up must reply in the original Gmail thread, and there is none"
    return ""


def has_thread(original: OutboundRecord | None) -> bool:
    return original is not None and bool(original.thread_id) and bool(original.rfc_message_id)


def is_too_soon(application: TrackedApplication, context: FollowUpContext) -> bool:
    return application.applied_at is None or application.applied_at > cutoff(context)


def has_exchange(application: TrackedApplication) -> bool:
    if application.employer_activity_at is not None:
        return True
    applied_at = application.applied_at
    exchanged = application.last_exchange_at
    return exchanged is not None and (applied_at is None or exchanged >= applied_at)


def cutoff(context: FollowUpContext) -> datetime:
    return context.now - timedelta(days=context.after_days)


def bounced_addresses(outbox: list[OutboundRecord]) -> set[str]:
    return {item.to_address.lower() for item in outbox if item.status == OutboundStatus.BOUNCED}


def has_follow_up(outbox: list[OutboundRecord], job_id: int) -> bool:
    return any(
        item.kind == EmailKind.FOLLOW_UP
        and item.job_id == job_id
        and item.status != OutboundStatus.CANCELLED
        for item in outbox
    )


def original_email(
    outbox: list[OutboundRecord], job_id: int, address: str
) -> OutboundRecord | None:
    """The application email already sent to this address, whose Gmail thread the chase joins."""
    sent = [
        item
        for item in outbox
        if item.job_id == job_id
        and item.kind in ORIGINAL_KINDS
        and item.status == OutboundStatus.SENT
        and item.to_address.lower() == address.lower()
    ]
    return min(sent, key=lambda item: item.sent_at or item.created_at) if sent else None


def reply_subject(original: OutboundRecord | None, fallback: str) -> str:
    if original is None:
        return fallback
    subject = original.subject
    return subject if subject.lower().startswith("re:") else f"Re: {subject}"
