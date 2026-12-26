from typing import Protocol

from app.adapters.email_categories import EmailCategory, EmailClassification, JobListing
from app.adapters.email_templates import parse_template
from app.adapters.mail_text import clean_text
from app.adapters.mailbox import MailMessage
from app.core.ai import AiRequest, TaskAi, TaskType
from app.core.training_programs import is_training_program

__all__ = [
    "AiEmailClassifier",
    "EmailCategory",
    "EmailClassification",
    "EmailClassifier",
    "JobListing",
    "TemplateFirstClassifier",
]

INSTRUCTIONS = (
    "You classify one email a job seeker received about a job application. Reply with only a "
    'JSON object: {"category": <one of rejection, interview_invite, assessment, offer, '
    'acknowledgement, closed, employer_activity, other>, "company": <company the email is '
    'about, or "">, "role": <job title it is about, or "">}. '
    "rejection: they will not proceed with the application. interview_invite: they want to "
    "schedule or hold an interview or call with the applicant. assessment: a test, task or "
    "questionnaire to complete. offer: a job offer. acknowledgement: application received. "
    "closed: the job ad closed or expired, which is not a rejection. employer_activity: the "
    "employer viewed the application or sent the applicant a message. other: newsletters, "
    "suggestions of jobs to apply for, anything else."
)
BODY_LIMIT = 1500
STATUS_CHANGING = frozenset(
    {EmailCategory.REJECTION, EmailCategory.INTERVIEW_INVITE, EmailCategory.OFFER}
)
ALERT_DOMAINS = ("match.indeed.com", "jora.com", "gradconnection.com")
ALERT_ADDRESSES = frozenset({"jobmail@s.seek.com.au", "jobalerts-noreply@linkedin.com"})


class EmailClassifier(Protocol):
    def classify(self, message: MailMessage) -> EmailClassification: ...


class AiEmailClassifier:
    """Fast model first; whatever would change a status is re-read by the stronger model."""

    def __init__(self, ai: TaskAi) -> None:
        self._ai = ai

    def classify(self, message: MailMessage) -> EmailClassification:
        first = self._ask(TaskType.EMAIL_CLASSIFICATION, message)
        if first.category not in STATUS_CHANGING:
            return first
        second = self._ask(TaskType.EMAIL_CONFIRMATION, message)
        return second.model_copy(
            update={
                "company": second.company or first.company,
                "role": second.role or first.role,
            }
        )

    def _ask(self, task: TaskType, message: MailMessage) -> EmailClassification:
        text = clean_text(message.body, BODY_LIMIT) or message.excerpt
        prompt = f"FROM: {message.sender}\nSUBJECT: {message.subject}\nTEXT: {text}"
        return self._ai.complete_structured(
            AiRequest(task, INSTRUCTIONS, prompt), EmailClassification
        )


class TemplateFirstClassifier:
    """Known layouts are read by rules; a model only sees what no rule recognises."""

    def __init__(self, fallback: EmailClassifier) -> None:
        self._fallback = fallback

    def classify(self, message: MailMessage) -> EmailClassification:
        if is_training_program(sender=message.sender):
            return EmailClassification(category=EmailCategory.OTHER)
        parsed = parse_template(message)
        if parsed is not None:
            return parsed
        if is_alert_sender(message.sender):
            return EmailClassification(category=EmailCategory.JOB_ALERT)
        return self._fallback.classify(message)


def is_alert_sender(sender: str) -> bool:
    domain = sender.rpartition("@")[2]
    return sender in ALERT_ADDRESSES or any(
        domain == alert or domain.endswith("." + alert) for alert in ALERT_DOMAINS
    )
