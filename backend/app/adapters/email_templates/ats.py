import re
from collections.abc import Callable

from app.adapters.email_categories import EmailCategory, EmailClassification
from app.adapters.mail_text import clean_text
from app.adapters.mailbox import MailMessage

REJECTION_WORDS = re.compile(
    r"unfortunately|unsuccessful|not (?:be )?(?:progress|moving|proceed)|regret|"
    r"other candidates|not been successful|no longer",
    re.IGNORECASE,
)
RECEIPT_WORDS = re.compile(
    r"thank(?:s| you)[^.\n]{0,40}(?:appl|interest)|received your application", re.IGNORECASE
)
SUBJECT_COMPANY = re.compile(r"applying to (?P<company>[^!\n]+?)\s*!?\s*$", re.IGNORECASE)
JOBADDER_COMPANY = re.compile(r"considering (?P<company>.+?) as your", re.IGNORECASE)
JOBADDER_ROLE = re.compile(
    r"(?:application for (?:our|the)|applying for (?:the|our)|current)\s+(?P<role>.+?)\s+"
    r"(?:role|position|vacancy)",
    re.IGNORECASE,
)
JOBADDER_SUBJECT = re.compile(r"^(?P<company>.+?)\s+-\s+(?P<role>.+)$")
READ_LENGTH = 1500


def parse_applicant_tracking(message: MailMessage) -> EmailClassification | None:
    """Receipts from the applicant-tracking systems; anything else is left to a model."""
    reader = READERS.get(message.sender.rpartition("@")[2])
    if reader is None:
        return None
    text = clean_text(message.body, READ_LENGTH)
    if REJECTION_WORDS.search(text) or not RECEIPT_WORDS.search(f"{message.subject}. {text}"):
        return None
    company, role = reader(message.subject, text)
    return EmailClassification(category=EmailCategory.ACKNOWLEDGEMENT, company=company, role=role)


def read_company_from_subject(subject: str, _text: str) -> tuple[str, str]:
    found = SUBJECT_COMPANY.search(subject)
    return (found["company"].strip() if found else "", "")


def read_jobadder(subject: str, text: str) -> tuple[str, str]:
    company = JOBADDER_COMPANY.search(text)
    role = JOBADDER_ROLE.search(text)
    titled = JOBADDER_SUBJECT.match(subject)
    named_company = company["company"].strip() if company else ""
    named_role = role["role"].strip() if role else ""
    if titled and titled["role"].lower() in text.lower():
        named_company = named_company or titled["company"].strip()
        named_role = named_role or titled["role"].strip()
    return named_company, named_role


READERS: dict[str, Callable[[str, str], tuple[str, str]]] = {
    "jobadder.com": read_jobadder,
    "smartrecruiters.com": read_company_from_subject,
    "ashbyhq.com": read_company_from_subject,
}
