"""Pure send rules: who may be emailed, when, and how many."""

import random
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.core.config import DEFAULT_JOB_SENDER_DOMAINS
from app.modules.emailing.business_days import is_business_day, next_business_day
from app.modules.inbox import JobRecord

NO_REPLY = re.compile(r"no[-_.]?reply|do[-_.]?not[-_.]?reply|mailer-daemon|postmaster", re.I)
SYSTEM_MAILBOXES = frozenset(
    {
        "support",
        "info",
        "help",
        "helpdesk",
        "admin",
        "enquiries",
        "enquiry",
        "contact",
        "hello",
        "notifications",
        "notification",
        "alerts",
        "system",
        "automated",
        "mailer",
        "service",
        "services",
        "customercare",
        "customerservice",
        "customersupport",
        "reception",
        "general",
        "office",
        "sales",
        "accounts",
        "billing",
        "feedback",
        "webmaster",
    }
)


@dataclass(frozen=True)
class EmailRules:
    enabled: bool
    daily_cap: int
    company_cooldown_days: int
    spacing_minutes: tuple[int, int]
    window_hours: tuple[int, int]
    timezone: str
    preview_days: int
    autopilot_min_fit_score: int
    speculative_weekly_cap: int = 3
    speculative_company_days: int = 90


def is_no_reply(address: str) -> bool:
    return bool(NO_REPLY.search(address))


def is_system_address(address: str) -> bool:
    """Shared inboxes and applicant-tracking mailers: nobody there reads a personal follow-up."""
    mailbox, _, domain = address.strip().lower().rpartition("@")
    on_ats_domain = any(
        domain == system or domain.endswith(f".{system}") for system in DEFAULT_JOB_SENDER_DOMAINS
    )
    return mailbox in SYSTEM_MAILBOXES or on_ats_domain


def recipient_problem(job: JobRecord, bad_addresses: set[str]) -> str:
    address = job.apply_email.strip().lower()
    if job.portal_only:
        return "the employer takes applications through its portal only"
    if not address or not job.apply_email_source:
        return "no published application email"
    if is_no_reply(address):
        return "the address is a no-reply address"
    if address in bad_addresses:
        return "the address bounced before"
    return ""


@dataclass(frozen=True)
class SendCalendar:
    """Where an email may be placed: the next spaced slot, and the next open morning."""

    first_slot: Callable[[datetime], datetime]
    next_morning: Callable[[datetime], datetime]


def is_in_hours(moment: datetime, rules: EmailRules) -> bool:
    local = moment.astimezone(ZoneInfo(rules.timezone))
    start, end = rules.window_hours
    return start <= local.hour < end


def is_in_window(moment: datetime, rules: EmailRules) -> bool:
    local = moment.astimezone(ZoneInfo(rules.timezone))
    return is_business_day(local.date()) and is_in_hours(moment, rules)


def is_urgent(closing_on: date | None, today: date) -> bool:
    """The ad closes before the next business day, so a holiday hold would lose the chance."""
    return closing_on is not None and today <= closing_on < next_business_day(today)


def business_calendar(rules: EmailRules, rng: random.Random) -> SendCalendar:
    return SendCalendar(
        first_slot=lambda earliest: next_send_time(earliest, rules, rng),
        next_morning=lambda moment: move_into_window(moment, rules, rng),
    )


def urgent_calendar(rules: EmailRules, rng: random.Random) -> SendCalendar:
    return SendCalendar(
        first_slot=lambda earliest: move_into_hours(spaced(earliest, rules, rng), rules, rng),
        next_morning=lambda moment: move_into_hours(moment, rules, rng),
    )


def spaced(earliest: datetime, rules: EmailRules, rng: random.Random) -> datetime:
    low, high = rules.spacing_minutes
    return earliest + timedelta(minutes=rng.randint(low, high))


def next_send_time(earliest: datetime, rules: EmailRules, rng: random.Random) -> datetime:
    return move_into_window(spaced(earliest, rules, rng), rules, rng)


def move_into_hours(moment: datetime, rules: EmailRules, rng: random.Random) -> datetime:
    start, end = rules.window_hours
    local = moment.astimezone(ZoneInfo(rules.timezone))
    if local.hour >= end:
        local = opening_time(local + timedelta(days=1), rules, rng)
    elif local.hour < start:
        local = opening_time(local, rules, rng)
    return local.astimezone(moment.tzinfo)


def move_into_window(moment: datetime, rules: EmailRules, rng: random.Random) -> datetime:
    start, end = rules.window_hours
    local = moment.astimezone(ZoneInfo(rules.timezone))
    while not is_business_day(local.date()) or local.hour >= end:
        local = opening_time(local + timedelta(days=1), rules, rng)
    if local.hour < start:
        local = opening_time(local, rules, rng)
    return local.astimezone(moment.tzinfo)


def opening_time(day: datetime, rules: EmailRules, rng: random.Random) -> datetime:
    opened = day.replace(hour=rules.window_hours[0], minute=0, second=0, microsecond=0)
    return opened + timedelta(minutes=rng.randint(0, rules.spacing_minutes[0]))


def is_preview(first_email_at: datetime | None, now: datetime, rules: EmailRules) -> bool:
    if first_email_at is None:
        return True
    return now - first_email_at < timedelta(days=rules.preview_days)


def needs_approval(flags: list[str], fit_score: int | None, rules: EmailRules) -> bool:
    return bool(flags) or (fit_score or 0) < rules.autopilot_min_fit_score
