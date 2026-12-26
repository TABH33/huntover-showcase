"""Pure builders that turn each kind of waiting work into one Action Center item."""

from app.core.assisted_apply import assisted_apply_url
from app.db.models import ApplicationStatus
from app.modules.action_center.schemas import (
    ActionDownload,
    ActionItem,
    ActionKind,
    CopyBlock,
)
from app.modules.answers import AnswerBook
from app.modules.documents import LetterRecord
from app.modules.email_watcher import ReviewItem
from app.modules.followups import FollowUp
from app.modules.inbox import JobRecord
from app.modules.tracker import TrackedApplication

DEFAULT_REASON = "Needs your action."
ACTIVITY_REASON = "The employer has been in touch."
ASSESSMENT_REASON = "Complete the assessment before the deadline, then mark it done."
MILESTONE_STAGES = (ApplicationStatus.INTERVIEW, ApplicationStatus.OFFER)
QUICK_APPLY_REASON = (
    "Quick apply on {site}. The full ad could not be found, so the letter is title-based: "
    "written from the title, company research and your profile. Open the job, paste the letter, "
    "then mark it as applied."
)
PLATFORM_NAMES = {"seek": "SEEK", "linkedin": "LinkedIn", "indeed": "Indeed"}
NO_LETTER_REASON = "Qualified and the ad is complete. Write the cover letter, then apply."
READY_REASON = "Cover letter and answers are ready. Open the job, apply, then mark it as applied."


def activity_items(applications: list[TrackedApplication]) -> list[ActionItem]:
    return [
        ActionItem(
            key=f"activity:{application.id}",
            kind=ActionKind.EMPLOYER_ACTIVITY,
            title=application.title,
            company=application.company,
            reason=application.next_step or ACTIVITY_REASON,
            url=application.url,
            application_id=application.id,
            blocks=latest_message_blocks(application),
        )
        for application in applications
        if application.employer_activity_at is not None
    ]


def latest_message_blocks(application: TrackedApplication) -> list[CopyBlock]:
    if not application.activity_excerpt:
        return []
    received = application.employer_activity_at.strftime("%d %b")
    sender = application.activity_sender or "the employer"
    return [
        CopyBlock(
            label=f"Latest message from {sender}, {received}", text=application.activity_excerpt
        )
    ]


def stage_items(applications: list[TrackedApplication]) -> list[ActionItem]:
    return [stage_item(application) for application in applications if is_open_stage(application)]


def is_open_stage(application: TrackedApplication) -> bool:
    if application.status == ApplicationStatus.ASSESSMENT:
        return True
    return application.status in MILESTONE_STAGES and application.due_on is not None


def stage_item(application: TrackedApplication) -> ActionItem:
    is_assessment = application.status == ApplicationStatus.ASSESSMENT
    return ActionItem(
        key=f"stage:{application.id}",
        kind=ActionKind.ASSESSMENT if is_assessment else ActionKind.UPCOMING,
        title=application.title,
        company=application.company,
        reason=ASSESSMENT_REASON
        if is_assessment
        else f"{application.status.value.title()} coming up.",
        url=application.action_url or application.url,
        application_id=application.id,
        due_on=application.due_on,
    )


def waiting_items(applications: list[TrackedApplication]) -> list[ActionItem]:
    return [
        ActionItem(
            key=f"needs_action:{application.id}",
            kind=ActionKind.NEEDS_ACTION,
            title=application.title,
            company=application.company,
            reason=application.next_step or DEFAULT_REASON,
            url=application.url,
            application_id=application.id,
        )
        for application in applications
        if application.status == ApplicationStatus.NEEDS_ACTION
        and application.employer_activity_at is None
    ]


def quick_apply_item(job: JobRecord, letter: LetterRecord, answers: AnswerBook) -> ActionItem:
    return ActionItem(
        key=f"quick_apply:{job.id}",
        kind=ActionKind.QUICK_APPLY,
        title=job.title,
        company=job.company,
        reason=quick_apply_reason(job),
        url=job.url,
        job_id=job.id,
        score=job.fit_score,
        letter_ready=True,
        pinned=job.pinned,
        assist_url=assisted_apply_url(job.url, job.id),
        blocks=[*letter_blocks(letter), *answer_blocks(answers)],
        downloads=letter_downloads(job, letter),
    )


def quick_apply_reason(job: JobRecord) -> str:
    return QUICK_APPLY_REASON.format(site=platform_name(job.source))


def platform_name(source: str) -> str:
    for marker, name in PLATFORM_NAMES.items():
        if marker in source.lower():
            return name
    return "the job site"


def ready_item(job: JobRecord, letter: LetterRecord | None, answers: AnswerBook) -> ActionItem:
    blocks = [*letter_blocks(letter), *answer_blocks(answers)]
    return ActionItem(
        key=f"ready:{job.id}",
        kind=ActionKind.READY_TO_APPLY,
        title=job.title,
        company=job.company,
        reason=READY_REASON if letter else NO_LETTER_REASON,
        url=job.url,
        job_id=job.id,
        score=job.fit_score,
        letter_ready=letter is not None,
        pinned=job.pinned,
        assist_url=assisted_apply_url(job.url, job.id),
        blocks=blocks,
        downloads=letter_downloads(job, letter),
    )


def letter_blocks(letter: LetterRecord | None) -> list[CopyBlock]:
    if letter is None:
        return []
    return [CopyBlock(label=f"Cover letter (version {letter.version})", text=letter.text)]


def letter_downloads(job: JobRecord, letter: LetterRecord | None) -> list[ActionDownload]:
    if letter is None:
        return []
    return [ActionDownload(label="Cover letter (.docx)", url=f"/jobs/{job.id}/cover-letter/file")]


def answer_blocks(answers: AnswerBook) -> list[CopyBlock]:
    profile = [
        CopyBlock(label=item.question, text=item.answer)
        for item in answers.from_profile
        if item.answer
    ]
    saved = [CopyBlock(label=item.question, text=item.answer) for item in answers.saved]
    return [*profile, *saved]


def follow_up_item(follow_up: FollowUp, days_waiting: int) -> ActionItem:
    blocks = [CopyBlock(label="Subject", text=follow_up.subject)]
    if follow_up.contact_email:
        blocks.insert(0, CopyBlock(label="To", text=follow_up.contact_email))
    blocks.append(CopyBlock(label="Email", text=follow_up.text))
    flags = "; ".join(follow_up.flags)
    reason = f"No reply after {days_waiting} days. Read the draft, then send it yourself."
    return ActionItem(
        key=f"follow_up:{follow_up.id}",
        kind=ActionKind.FOLLOW_UP,
        title=follow_up.title,
        company=follow_up.company,
        reason=f"{reason} Check: {flags}" if flags else reason,
        application_id=follow_up.application_id,
        follow_up_id=follow_up.id,
        blocks=blocks,
    )


def review_item(item: ReviewItem) -> ActionItem:
    return ActionItem(
        key=f"review:{item.id}",
        kind=ActionKind.REVIEW,
        title=item.role_hint or item.subject,
        company=item.company_hint or item.sender,
        reason=f"An email could not be matched to an application ({item.category}).",
        review_id=item.id,
        blocks=[CopyBlock(label=item.subject, text=item.excerpt)],
    )
