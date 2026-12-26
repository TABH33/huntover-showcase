import re
from dataclasses import dataclass, field
from typing import Protocol

from app.adapters.follow_up_writing import GREETING_OR_SIGN_OFF, PLACEHOLDER, STRAY_TAGS
from app.adapters.letter_fact_check import FactChecker
from app.core.ai import AiRequest, TaskAi, TaskType
from app.core.errors import AiReplyError
from app.core.spelling import to_australian

MINIMUM_SENTENCES = 4
MAXIMUM_SENTENCES = 6
MAXIMUM_ATTEMPTS = 3
EMAIL_TAGS = re.compile(r"<email>(.*?)</email>", re.S | re.I)
SENTENCE_END = re.compile(r"(?<=[.!?])\s+")
KNOWS_NOTHING_OPEN = re.compile(
    r"even though i know|i know (that )?(nothing|there (is|are) (no|nothing))|know nothing is open",
    re.I,
)
INSTRUCTIONS = (
    "Write the body of a short application email from a job applicant to an employer. The CV and "
    "a cover letter are attached, so do not repeat them. Between 4 and 6 sentences in one or two "
    "short paragraphs, plain text, warm and direct. Name the role and the company once, say why "
    "the candidate fits using only the candidate facts given, mention the attachments, and offer "
    "to talk. No greeting, no sign-off, no placeholders, no headings, no claims beyond the facts "
    "given. Use Australian English spelling (centre, organisation, licence). Put the email "
    "between <email> and </email> tags with nothing else."
)
SPECULATIVE_INSTRUCTIONS = (
    "Write the body of a short email that sends an unsolicited CV to an employer which has no "
    "open role and invites CVs on its careers page. The CV is attached, so do not repeat it. "
    "Between 4 and 6 sentences in one or two short paragraphs, plain text, warm and direct. "
    "Name the company once, say what kind of work the candidate is looking for and why they fit "
    "using only the candidate facts given, mention the attached CV, and offer to talk. Do not "
    "name or apply for any specific job title or vacancy, and do not say 'applying'. If you "
    "mention that no role is open, write 'although there are no open roles listed right now' "
    "or similar, and never say that the candidate knows or assumes nothing is open. No "
    "greeting, no sign-off, no placeholders, no headings, no claims beyond the facts given. Put "
    "the email between <email> and </email> tags with nothing else. Use Australian English "
    "spelling (centre, organisation, licence)."
)


@dataclass(frozen=True)
class ApplicationEmailRequest:
    title: str
    company: str
    candidate_facts: str
    job_notes: str = ""
    speculative: bool = False

    @property
    def context(self) -> str:
        if self.speculative:
            return f"Unsolicited CV to {self.company}; the careers page says no role is open."
        return f"Applying for {self.title} at {self.company}. {self.job_notes}".strip()

    @property
    def instructions(self) -> str:
        return SPECULATIVE_INSTRUCTIONS if self.speculative else INSTRUCTIONS


@dataclass(frozen=True)
class DraftedApplicationEmail:
    body: str
    provider: str
    flags: list[str] = field(default_factory=list)


class ApplicationEmailWriter(Protocol):
    def write(self, request: ApplicationEmailRequest) -> DraftedApplicationEmail: ...


class AiApplicationEmailWriter:
    def __init__(self, ai: TaskAi) -> None:
        self._ai = ai

    def write(self, request: ApplicationEmailRequest) -> DraftedApplicationEmail:
        prompt = f"APPLICATION\n{request.context}\n\nCANDIDATE\n{request.candidate_facts}"
        problem = ""
        for _ in range(MAXIMUM_ATTEMPTS):
            reply = self._ai.complete_attributed(
                AiRequest(TaskType.APPLICATION_EMAIL, request.instructions, prompt + problem)
            )
            body = tidy_body(reply.text)
            problem = describe_problem(body)
            if not problem:
                return DraftedApplicationEmail(body, reply.provider)
            problem = f"\n\nYour previous email was rejected: {problem}. Write it again."
        raise AiReplyError(f"The model's application email was unusable after retries{problem}")


def tidy_body(text: str) -> str:
    tagged = EMAIL_TAGS.findall(text)
    body = tagged[-1] if tagged else text
    blocks = [STRAY_TAGS.sub("", block).strip() for block in re.split(r"\n\s*\n", body)]
    kept = [block for block in blocks if block and not GREETING_OR_SIGN_OFF.match(block)]
    return to_australian("\n\n".join(kept))


def describe_problem(body: str) -> str:
    sentences = [part for part in SENTENCE_END.split(body.strip()) if part]
    if not MINIMUM_SENTENCES <= len(sentences) <= MAXIMUM_SENTENCES:
        return f"{len(sentences)} sentences (needs {MINIMUM_SENTENCES}-{MAXIMUM_SENTENCES})"
    if PLACEHOLDER.search(body):
        return "it contains a placeholder"
    if KNOWS_NOTHING_OPEN.search(body):
        return "it says the candidate knows nothing is open; say there are no open roles listed"
    return ""


class CheckedApplicationEmailWriter:
    """Flags claims the candidate facts do not support; flagged emails always need approval."""

    def __init__(self, writer: ApplicationEmailWriter, checker: FactChecker) -> None:
        self._writer = writer
        self._checker = checker

    def write(self, request: ApplicationEmailRequest) -> DraftedApplicationEmail:
        draft = self._writer.write(request)
        flags = self._checker.unsupported_claims(
            draft.body, request.candidate_facts, request.context
        )
        return DraftedApplicationEmail(draft.body, draft.provider, flags)
