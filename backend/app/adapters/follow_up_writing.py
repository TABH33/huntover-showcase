import re
from dataclasses import dataclass, field
from datetime import date
from typing import Protocol

from app.adapters.letter_fact_check import FactChecker
from app.core.ai import AiRequest, TaskAi, TaskType
from app.core.errors import AiReplyError
from app.core.spelling import to_australian

MINIMUM_WORDS = 40
MAXIMUM_WORDS = 110
MAXIMUM_ATTEMPTS = 3
EMAIL_TAGS = re.compile(r"<email>(.*?)</email>", re.S | re.I)
STRAY_TAGS = re.compile(r"</?email>", re.I)
GREETING_OR_SIGN_OFF = re.compile(
    r"^(dear\b|hello\b|hi\b|sincerely|yours|kind regards|best regards|regards|thank you,?$)", re.I
)
PLACEHOLDER = re.compile(r"[\[\]{}<>]")
INSTRUCTIONS = (
    "Write the body of a short, polite follow-up email from a job applicant who applied some "
    "days ago and has had no reply. Exactly 3 or 4 sentences in one paragraph, plain text. "
    "Mention the role title and company once. Include one specific, relevant point taken from "
    "the candidate facts or the job ad that shows why the candidate suits this role, using the "
    "ad's own wording. Close by saying you would welcome the chance to discuss the role. Never "
    "ask for or mention 'updates' (no 'provide any updates', no 'an update on'). No greeting, no "
    "sign-off, no placeholders, no headings. Do not add claims about skills, experience or dates "
    "beyond those given. Use Australian English spelling (centre, organisation, licence). Put "
    "the email between <email> and </email> tags with nothing else."
)
MINIMUM_SENTENCES = 3
MAXIMUM_SENTENCES = 4
UPDATE_WORD = re.compile(r"\bupdates?\b", re.I)
SENTENCE_END = re.compile(r"[.!?]+(?:\s|$)")


@dataclass(frozen=True)
class FollowUpRequest:
    title: str
    company: str
    applied_on: date
    candidate_facts: str
    ad_excerpt: str = ""

    @property
    def context(self) -> str:
        return f"Applied for {self.title} at {self.company} on {self.applied_on:%d %B %Y}."


@dataclass(frozen=True)
class DraftedFollowUp:
    body: str
    provider: str
    flags: list[str] = field(default_factory=list)


class FollowUpWriter(Protocol):
    def write(self, request: FollowUpRequest) -> DraftedFollowUp: ...


class AiFollowUpWriter:
    def __init__(self, ai: TaskAi) -> None:
        self._ai = ai

    def write(self, request: FollowUpRequest) -> DraftedFollowUp:
        prompt = f"APPLICATION\n{request.context}\n\nCANDIDATE\n{request.candidate_facts}"
        if request.ad_excerpt:
            prompt += f"\n\nJOB AD (excerpt)\n{request.ad_excerpt}"
        problem = ""
        for _ in range(MAXIMUM_ATTEMPTS):
            reply = self._ai.complete_attributed(
                AiRequest(TaskType.FOLLOW_UP_EMAIL, INSTRUCTIONS, prompt + problem)
            )
            body = tidy_body(reply.text)
            problem = describe_problem(body)
            if not problem:
                return DraftedFollowUp(body, reply.provider)
            problem = f"\n\nYour previous email was rejected: {problem}. Write it again."
        raise AiReplyError(f"The model's follow-up email was unusable after retries{problem}")


def tidy_body(text: str) -> str:
    tagged = EMAIL_TAGS.findall(text)
    body = tagged[-1] if tagged else text
    blocks = [STRAY_TAGS.sub("", block).strip() for block in re.split(r"\n\s*\n", body)]
    kept = [block for block in blocks if block and not GREETING_OR_SIGN_OFF.match(block)]
    return to_australian("\n\n".join(kept))


def describe_problem(body: str) -> str:
    words = len(body.split())
    if not MINIMUM_WORDS <= words <= MAXIMUM_WORDS:
        return f"{words} words (needs {MINIMUM_WORDS}-{MAXIMUM_WORDS})"
    if PLACEHOLDER.search(body):
        return "it contains a placeholder"
    sentences = len(SENTENCE_END.findall(body))
    if not MINIMUM_SENTENCES <= sentences <= MAXIMUM_SENTENCES:
        return f"{sentences} sentences (needs {MINIMUM_SENTENCES}-{MAXIMUM_SENTENCES})"
    if UPDATE_WORD.search(body):
        return "it asks for or mentions updates"
    return ""


class CheckedFollowUpWriter:
    """Flags claims the candidate facts do not support; the owner reads every draft anyway."""

    def __init__(self, writer: FollowUpWriter, checker: FactChecker) -> None:
        self._writer = writer
        self._checker = checker

    def write(self, request: FollowUpRequest) -> DraftedFollowUp:
        draft = self._writer.write(request)
        flags = self._checker.unsupported_claims(
            draft.body, request.candidate_facts, request.context
        )
        return DraftedFollowUp(draft.body, draft.provider, flags)
