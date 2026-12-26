import re
from dataclasses import dataclass
from datetime import UTC, date, datetime, time

from sqlmodel import SQLModel

from app.adapters.email_categories import EmailCategory
from app.core.job_text import company_key, squash
from app.db.models import ApplicationStatus
from app.modules.email_watcher.addresses import domain_of, is_within_domain, site_name
from app.modules.email_watcher.repository import MailLedger
from app.modules.email_watcher.schemas import ReviewItem
from app.modules.tracker import NewApplication, TrackedApplication, TrackerService

FINAL_STATUSES = (ApplicationStatus.REJECTED, ApplicationStatus.INTERVIEW, ApplicationStatus.OFFER)
STATUS_BY_CATEGORY = {
    EmailCategory.ACKNOWLEDGEMENT: ApplicationStatus.APPLIED,
    EmailCategory.REJECTION: ApplicationStatus.REJECTED,
    EmailCategory.CLOSED: ApplicationStatus.CLOSED,
    EmailCategory.INTERVIEW_INVITE: ApplicationStatus.INTERVIEW,
    EmailCategory.ASSESSMENT: ApplicationStatus.ASSESSMENT,
    EmailCategory.OFFER: ApplicationStatus.OFFER,
}


class ProposedApplication(SQLModel):
    company: str
    role: str
    status: ApplicationStatus
    source: str
    first_seen: date
    applied_on: date | None
    job_url: str
    contact_email: str
    review_ids: list[int]


@dataclass(frozen=True)
class ProposalRules:
    platform_domains: list[str]


def build_proposals(items: list[ReviewItem], rules: ProposalRules) -> list[ProposedApplication]:
    groups: dict[tuple[str, str], list[ReviewItem]] = {}
    for item in sorted(items, key=lambda entry: entry.received_at):
        if is_usable(item):
            key = (company_key(item.company_hint), squash(item.role_hint))
            groups.setdefault(key, []).append(item)
    return [propose(group, rules) for group in groups.values()]


STATUS_BY_CATEGORY_NAMES = {category.value for category in STATUS_BY_CATEGORY}
PLACEHOLDER_ROLES = frozenset({"job title", "job seeker", "job application", "position", "role"})
WEB_ADDRESS = re.compile(r"^\S+\.[a-z]{2,}$", re.IGNORECASE)


def is_usable(item: ReviewItem) -> bool:
    # A model sometimes answers with a template placeholder or a web address; a person checks those.
    role = item.role_hint.strip().lower()
    company = item.company_hint.strip()
    return (
        item.category in STATUS_BY_CATEGORY_NAMES
        and bool(role)
        and bool(company)
        and role not in PLACEHOLDER_ROLES
        and WEB_ADDRESS.match(company) is None
    )


def propose(group: list[ReviewItem], rules: ProposalRules) -> ProposedApplication:
    latest = group[-1]
    return ProposedApplication(
        company=latest.company_hint,
        role=latest.role_hint,
        status=fold_status([EmailCategory(item.category) for item in group]),
        source=site_name(group[0].sender),
        first_seen=group[0].received_at.date(),
        applied_on=find_applied_on(group),
        job_url=next((item.job_url for item in reversed(group) if item.job_url), ""),
        contact_email=find_contact_email(group, rules),
        review_ids=[item.id for item in group],
    )


def find_applied_on(group: list[ReviewItem]) -> date | None:
    receipts = [item for item in group if item.category == EmailCategory.ACKNOWLEDGEMENT]
    return receipts[0].received_at.date() if receipts else None


def fold_status(categories: list[EmailCategory]) -> ApplicationStatus:
    status = ApplicationStatus.APPLIED
    for category in categories:
        step = STATUS_BY_CATEGORY[category]
        if status in FINAL_STATUSES and step in (
            ApplicationStatus.CLOSED,
            ApplicationStatus.APPLIED,
        ):
            continue
        if status == ApplicationStatus.OFFER and step != ApplicationStatus.OFFER:
            continue
        if step != ApplicationStatus.APPLIED:
            status = step
    return status


def find_contact_email(group: list[ReviewItem], rules: ProposalRules) -> str:
    for item in group:
        domain = domain_of(item.sender)
        if not any(is_within_domain(domain, platform) for platform in rules.platform_domains):
            return item.sender
    return ""


class ProposalService:
    def __init__(self, tracker: TrackerService, ledger: MailLedger, rules: ProposalRules) -> None:
        self._tracker = tracker
        self._ledger = ledger
        self._rules = rules

    def propose(self) -> list[ProposedApplication]:
        return build_proposals(self._ledger.list_review(), self._rules)

    def accept_all(self) -> list[TrackedApplication]:
        created = []
        for proposal in self.propose():
            created.append(self._tracker.record_application(to_new_application(proposal)))
            for item_id in proposal.review_ids:
                self._ledger.remove_review(item_id)
        return created


def to_new_application(proposal: ProposedApplication) -> NewApplication:
    return NewApplication(
        title=proposal.role,
        company=proposal.company,
        url=proposal.job_url,
        source=proposal.source,
        status=proposal.status,
        contact_email=proposal.contact_email,
        applied_at=applied_at_start_of(proposal.applied_on),
    )


def applied_at_start_of(day: date | None) -> datetime | None:
    return None if day is None else datetime.combine(day, time.min, tzinfo=UTC)
