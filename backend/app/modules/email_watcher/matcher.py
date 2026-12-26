import re
from dataclasses import dataclass

from app.adapters.email_classification import EmailClassification
from app.adapters.mailbox import MailMessage
from app.core.job_text import company_key, squash
from app.modules.email_watcher.addresses import FREE_MAIL_DOMAINS, domain_of
from app.modules.tracker import TrackedApplication

MINIMUM_KEY_LENGTH = 3
MINIMUM_SCORE = 2
MINIMUM_WORD_LENGTH = 3
STOP_WORDS = frozenset({"the", "and", "of", "for", "a", "an", "in", "at", "to", "senior", "junior"})


@dataclass(frozen=True)
class Evidence:
    company_key: str
    role_words: frozenset[str]
    sender_domain: str
    searchable_text: str


def build_evidence(classification: EmailClassification, message: MailMessage) -> Evidence:
    text = f"{message.sender} {message.subject} {message.excerpt} {classification.company}"
    return Evidence(
        company_key=company_key(classification.company),
        role_words=role_words(f"{classification.role} {message.subject}"),
        sender_domain=domain_of(message.sender),
        searchable_text=squash(text),
    )


def match_application(
    evidence: Evidence, applications: list[TrackedApplication]
) -> TrackedApplication | None:
    scored = sorted(
        ((score_application(application, evidence), application) for application in applications),
        key=lambda pair: pair[0],
        reverse=True,
    )
    if not scored or scored[0][0] < MINIMUM_SCORE:
        return None
    if len(scored) > 1 and scored[1][0] == scored[0][0]:
        return None
    return scored[0][1]


def score_application(application: TrackedApplication, evidence: Evidence) -> int:
    key = company_key(application.company)
    score = 0
    if len(key) >= MINIMUM_KEY_LENGTH:
        score += 3 if key == evidence.company_key else 0
        score += 2 if key in evidence.searchable_text else 0
    contact_domain = domain_of(application.contact_email)
    if contact_domain and contact_domain not in FREE_MAIL_DOMAINS:
        score += 3 if contact_domain == evidence.sender_domain else 0
    overlap = role_words(application.title) & evidence.role_words
    return score + (1 if overlap else 0)


def role_words(text: str) -> frozenset[str]:
    words = re.findall(r"[a-z0-9+#]+", text.lower())
    return frozenset(
        word for word in words if len(word) >= MINIMUM_WORD_LENGTH and word not in STOP_WORDS
    )
