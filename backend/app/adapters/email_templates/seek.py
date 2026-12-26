import re

from app.adapters.email_categories import EmailCategory, EmailClassification, JobListing
from app.adapters.email_templates.listings import JOB_LINK, split_listings
from app.adapters.mailbox import MailMessage

PREHEADER_END = "%%"
SUBMITTED = re.compile(
    r"application for (?P<role>.+) was successfully submitted to (?P<company>.+)"
)
NOT_PROGRESSING = re.compile(
    r"application for (?P<role>.+) advertised by (?P<company>.+) is unlikely to progress"
)
EXPIRED = re.compile(r"the (?P<role>.+) job you applied for at (?P<company>.+) has expired")
EMPLOYER_ACTIVITY_SUBJECT = re.compile(
    r"^(?P<company>.+?) has (?:responded to|viewed) your application for (?P<role>.+)$"
)
SENT_MESSAGE = re.compile(
    r"(?P<name>[^\n]+?) from (?P<company>[^\n]+?) has sent you a message\.\s*You can respond"
)
MESSAGE_START = "by replying to this email."
MESSAGE_END = "You're receiving this because"
MARKETING_ADDRESS_DOMAIN = "email.seek.com.au"
CATEGORY_BY_PATTERN = (
    (SUBMITTED, EmailCategory.ACKNOWLEDGEMENT),
    (NOT_PROGRESSING, EmailCategory.REJECTION),
    (EXPIRED, EmailCategory.CLOSED),
)
JOB_LINK_BY_ID = "https://www.seek.com.au/job/{job_id}"
ALERT_ADDRESS = "jobmail@s.seek.com.au"
PREHEADER_FALLBACK_LENGTH = 400


def parse_seek(message: MailMessage) -> EmailClassification | None:
    if message.sender == ALERT_ADDRESS:
        return EmailClassification(
            category=EmailCategory.JOB_ALERT, listings=find_alert_listings(message.body)
        )
    activity = EMPLOYER_ACTIVITY_SUBJECT.match(message.subject.strip())
    if activity:
        return EmailClassification(
            category=EmailCategory.EMPLOYER_ACTIVITY,
            company=activity["company"].strip(),
            role=activity["role"].strip(),
            employer_name=find_employer_name(message.body),
            employer_message=find_employer_message(message.body),
        )
    if message.sender.endswith("@" + MARKETING_ADDRESS_DOMAIN):
        return EmailClassification(category=EmailCategory.OTHER)
    preheader = read_preheader(message.body)
    for pattern, category in CATEGORY_BY_PATTERN:
        found = pattern.search(preheader)
        if found:
            return EmailClassification(
                category=category,
                company=found["company"].strip(" ."),
                role=found["role"].strip(),
                job_url=find_job_url(message.body),
            )
    return None


def find_employer_name(body: str) -> str:
    found = SENT_MESSAGE.search(body)
    return found["name"].strip() if found else ""


def find_employer_message(body: str) -> str:
    if MESSAGE_START not in body:
        return ""
    text = body.split(MESSAGE_START, 1)[1].split(MESSAGE_END, 1)[0]
    return "\n".join(line.strip() for line in text.strip().splitlines())


def read_reply_subject(subject: str) -> tuple[str, str] | None:
    original = re.sub(r"^(?:re|fw|fwd):\s*", "", subject.strip(), flags=re.IGNORECASE)
    activity = EMPLOYER_ACTIVITY_SUBJECT.match(original)
    return (activity["company"].strip(), activity["role"].strip()) if activity else None


def read_preheader(body: str) -> str:
    flat = " ".join(body.split())
    return (
        flat.split(PREHEADER_END)[0] if PREHEADER_END in flat else flat[:PREHEADER_FALLBACK_LENGTH]
    )


def find_job_url(body: str) -> str:
    found = JOB_LINK.search(body)
    return JOB_LINK_BY_ID.format(job_id=found["job_id"]) if found else ""


def find_alert_listings(body: str) -> list[JobListing]:
    return [
        listing.model_copy(update={"url": JOB_LINK_BY_ID.format(job_id=job_id)})
        for job_id, listing in split_listings(body)
    ]
