from dataclasses import dataclass

from app.adapters.email_classification import EmailCategory
from app.db.models import ApplicationStatus

PENDING_STATUSES = (ApplicationStatus.APPLIED, ApplicationStatus.NEEDS_ACTION)
OPEN_STATUSES = (*PENDING_STATUSES, ApplicationStatus.WAITING)


@dataclass(frozen=True)
class ProposedChange:
    status: ApplicationStatus
    next_step: str


CHANGE_BY_CATEGORY = {
    EmailCategory.REJECTION: ProposedChange(ApplicationStatus.REJECTED, ""),
    EmailCategory.INTERVIEW_INVITE: ProposedChange(
        ApplicationStatus.INTERVIEW, "Reply to the interview invitation"
    ),
    EmailCategory.ASSESSMENT: ProposedChange(
        ApplicationStatus.ASSESSMENT, "Complete the assessment"
    ),
    EmailCategory.OFFER: ProposedChange(ApplicationStatus.OFFER, "Review the offer"),
    EmailCategory.ACKNOWLEDGEMENT: ProposedChange(ApplicationStatus.WAITING, ""),
    EmailCategory.CLOSED: ProposedChange(ApplicationStatus.CLOSED, ""),
}


def decide_change(category: EmailCategory, current: ApplicationStatus) -> ProposedChange | None:
    change = CHANGE_BY_CATEGORY.get(category)
    if change is None or change.status == current:
        return None
    if category == EmailCategory.ACKNOWLEDGEMENT and current not in PENDING_STATUSES:
        return None
    if category == EmailCategory.CLOSED and current not in OPEN_STATUSES:
        return None
    return change
