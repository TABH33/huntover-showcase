import logging
import re
from typing import Protocol

from pydantic import BaseModel

from app.adapters.letter_writing import BatchedJob, DraftedLetter, LetterWriter
from app.core.ai import AiRequest, TaskAi, TaskType
from app.core.errors import AiReplyError

logger = logging.getLogger(__name__)

MAXIMUM_REWRITES = 1
MODEL_CHECK_INCOMPLETE = "The AI fact-check did not complete; check this letter by hand"
CALENDAR_WORDS = frozenset(
    [
        "january",
        "february",
        "march",
        "april",
        "may",
        "june",
        "july",
        "august",
        "september",
        "october",
        "november",
        "december",
        "monday",
        "tuesday",
        "wednesday",
        "thursday",
        "friday",
        "saturday",
        "sunday",
    ]
)
TERM = re.compile(r"\b(?:\d[\d,.]*\+?|[A-Z][A-Za-z0-9+#.\-]*)\b")
FIGURE = re.compile(r"\b\d[\d,.]*\+?")
TITLE_LINE = re.compile(r"^TITLE TO USE IN THE LETTER:.*$", re.M)
APPLICATION_LINE = re.compile(r"^Applied for .* on .*$", re.M)
SENTENCE_START = re.compile(r"(?:^|[.!?]\s+|\n)[A-Z][A-Za-z']*")
INSTRUCTIONS = (
    "You are a strict fact checker for a job application letter. Check only the text under "
    "LETTER, never the facts themselves. List the claims the LETTER makes about the candidate "
    "(at most 12, each quoted in at most 8 words): skills, tools, certificates, qualifications, "
    "years of "
    "experience, numbers, employers, projects, achievements and work rights. A claim is "
    "supported only if the CANDIDATE FACTS state it or it follows directly from them. Claims "
    "about the role may also be supported by the COMPANY AND ROLE text. A line there that starts "
    "'Applied for' is the candidate's own application record: its role, company and date are "
    "supported. Every claim about the "
    "company itself (size, counts, locations, products, history) is supported only by a line of "
    "COMPANY NOTES in the CANDIDATE FACTS, each of which ends with its source; a company claim "
    "with no such line is unsupported even if it sounds true or the job ad says it. Reply with "
    'only a JSON object: {"claims": [{"claim": <short quote>, "supported": <true or false>}]}.'
)


class ClaimVerdict(BaseModel):
    claim: str
    supported: bool


class ClaimReport(BaseModel):
    claims: list[ClaimVerdict]


class FactChecker(Protocol):
    def unsupported_claims(self, letter: str, facts: str, context: str) -> list[str]: ...


class AiFactChecker:
    def __init__(self, ai: TaskAi) -> None:
        self._ai = ai

    def unsupported_claims(self, letter: str, facts: str, context: str) -> list[str]:
        prompt = f"CANDIDATE FACTS\n{facts}\n\nCOMPANY AND ROLE\n{context}\n\nLETTER\n{letter}"
        from_model = self._claims_the_model_doubts(prompt)
        unseen = unseen_terms(letter, f"{facts}\n{context}", from_model)
        flagged = " ".join([*from_model, *unseen]).lower()
        unsourced = [
            f"figure with no source: {figure}"
            for figure in unsourced_figures(letter, facts, context)
            if figure.lower() not in flagged
        ]
        return [*from_model, *unseen, *unsourced]

    def _claims_the_model_doubts(self, prompt: str) -> list[str]:
        try:
            report = self._ai.complete_structured(
                AiRequest(TaskType.FACT_CHECK, INSTRUCTIONS, prompt), ClaimReport
            )
        except AiReplyError:
            return [MODEL_CHECK_INCOMPLETE]
        return [verdict.claim for verdict in report.claims if not verdict.supported]


def unseen_terms(letter: str, known_text: str, already_flagged: list[str]) -> list[str]:
    """Backstop for the model check: numbers and tool names the sources never mention."""
    known = known_text.lower()
    flagged = " ".join(already_flagged).lower()
    body = SENTENCE_START.sub(" ", letter)
    unseen = {
        term
        for term in TERM.findall(body)
        if term.lower().rstrip(".,") not in known and term.lower() not in CALENDAR_WORDS
    }
    return sorted(term for term in unseen if term.lower() not in flagged)


def unsourced_figures(letter: str, facts: str, context: str) -> list[str]:
    """A number may come only from the candidate facts or a sourced company note: a figure that
    only the job ad or the model's memory offers is a company fact with no source."""
    own_records = "\n".join([*TITLE_LINE.findall(context), *APPLICATION_LINE.findall(context)])
    known = f"{facts}\n{own_records}".lower()
    figures = {figure.rstrip(".,") for figure in FIGURE.findall(letter)}
    return sorted(figure for figure in figures if figure.lower() not in known)


class CheckedLetterWriter:
    """Drafts, fact-checks, rewrites once, and flags whatever is still unsupported."""

    def __init__(self, writer: LetterWriter, checker: FactChecker) -> None:
        self._writer = writer
        self._checker = checker

    def write_letter(self, profile_text: str, job_text: str) -> DraftedLetter:
        draft = self._writer.write_letter(profile_text, job_text)
        for _ in range(MAXIMUM_REWRITES):
            unsupported = self._unsupported(draft, profile_text, job_text)
            claims = [claim for claim in unsupported if claim != MODEL_CHECK_INCOMPLETE]
            if not claims:
                return DraftedLetter(draft.paragraphs, draft.provider, unsupported)
            logger.warning("Fact-check rejected a letter, rewriting it: %s", claims)
            draft = self._writer.write_letter(profile_text, job_text + rewrite_notice(claims))
        return DraftedLetter(
            draft.paragraphs, draft.provider, self._unsupported(draft, profile_text, job_text)
        )

    def write_letters(self, profile_text: str, jobs: list[BatchedJob]) -> dict[str, DraftedLetter]:
        drafts = self._writer.write_letters(profile_text, jobs)
        checked = {}
        for job in jobs:
            if job.key in drafts:
                checked[job.key] = self._check_batched(drafts[job.key], profile_text, job)
        return checked

    def _check_batched(
        self, draft: DraftedLetter, profile_text: str, job: BatchedJob
    ) -> DraftedLetter:
        facts = f"{profile_text}\n\nCOMPANY NOTES\n{job.notes}" if job.notes else profile_text
        unsupported = self._checker.unsupported_claims(
            "\n\n".join(draft.paragraphs), facts, job.job_text
        )
        claims = [claim for claim in unsupported if claim != MODEL_CHECK_INCOMPLETE]
        if not claims:
            return DraftedLetter(draft.paragraphs, draft.provider, unsupported)
        logger.warning("Fact-check rejected a batched letter, rewriting it alone: %s", claims)
        rewritten = self._writer.write_letter(facts, job.job_text + rewrite_notice(claims))
        return DraftedLetter(
            rewritten.paragraphs,
            rewritten.provider,
            self._checker.unsupported_claims(
                "\n\n".join(rewritten.paragraphs), facts, job.job_text
            ),
        )

    def _unsupported(self, draft: DraftedLetter, profile_text: str, job_text: str) -> list[str]:
        return self._checker.unsupported_claims(
            "\n\n".join(draft.paragraphs), profile_text, job_text
        )


def rewrite_notice(unsupported: list[str]) -> str:
    claims = "; ".join(unsupported)
    return (
        "\n\nREWRITE: the previous draft made claims the candidate facts do not support: "
        f"{claims}. Remove them or replace them with facts from the candidate facts only."
    )
