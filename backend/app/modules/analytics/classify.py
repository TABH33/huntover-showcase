from datetime import datetime

from app.db.models import ApplicationStatus, ChangeSource
from app.modules.tracker import StatusEvent, TrackedApplication

REPLIED_STATUSES = (
    ApplicationStatus.ASSESSMENT,
    ApplicationStatus.INTERVIEW,
    ApplicationStatus.OFFER,
    ApplicationStatus.REJECTED,
)
LIVE_STAGES = (ApplicationStatus.ASSESSMENT, ApplicationStatus.INTERVIEW)
INTERVIEW_STATUSES = (ApplicationStatus.INTERVIEW, ApplicationStatus.OFFER)
ATS_PREFIXES = ("greenhouse", "ashby", "lever", "smartrecruiters", "workable", "jobadder")
CHANNELS = (
    ("direct_email", "Direct email"),
    ("ats", "ATS portals"),
    ("seek", "SEEK"),
    ("linkedin", "LinkedIn"),
    ("indeed", "Indeed"),
)
OTHER_CHANNEL = ("other", "Other")
SOURCE_GROUPS = (
    ("ats", "ATS boards"),
    ("seek", "SEEK alerts"),
    ("linkedin", "LinkedIn alerts"),
    ("indeed_other", "Indeed & other"),
)


def source_family(source: str) -> str:
    """The platform a job or application came from: its source before any ':' or '/'."""
    name = source.lower().split(":")[0].split("/")[0].strip()
    if name.startswith("seek"):
        return "seek"
    if name.startswith("linkedin"):
        return "linkedin"
    if name.startswith("indeed"):
        return "indeed"
    if name in ATS_PREFIXES:
        return "ats"
    return "other"


def channel_of(application: TrackedApplication, emailed_job_ids: frozenset[int]) -> str:
    if application.job_id in emailed_job_ids:
        return "direct_email"
    family = source_family(application.source)
    return family if family != "other" else OTHER_CHANNEL[0]


def source_group_of(source: str) -> str:
    family = source_family(source)
    return family if family in ("ats", "seek", "linkedin") else "indeed_other"


def has_replied(application: TrackedApplication) -> bool:
    return (
        application.status in REPLIED_STATUSES
        or application.employer_activity_at is not None
        or application.last_exchange_at is not None
    )


def reply_moment(application: TrackedApplication, events: list[StatusEvent]) -> datetime | None:
    """When the employer first answered: the earliest sign of it, never before applying."""
    from_email = [event.created_at for event in events if event.source == ChangeSource.EMAIL]
    moments = [
        moment
        for moment in (application.employer_activity_at, application.last_exchange_at, *from_email)
        if moment is not None
    ]
    applied_at = application.applied_at
    later = [m for m in moments if applied_at is None or m >= applied_at]
    return min(later) if later else None
