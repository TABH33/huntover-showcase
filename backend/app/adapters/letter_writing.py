import logging
import re
from dataclasses import dataclass, field
from typing import Protocol

from app.core.ai import AiRequest, TaskAi, TaskType
from app.core.errors import AiReplyError
from app.core.spelling import to_australian

logger = logging.getLogger(__name__)

MINIMUM_WORDS = 250
MAXIMUM_WORDS = 350
MAXIMUM_ATTEMPTS = 3
SENTENCE_END = re.compile(r"(?<=[.!?])\s+")
LETTER_TAGS = re.compile(r"<letter>(.*?)</letter>", re.S | re.I)
STRAY_TAGS = re.compile(r"</?letter>", re.I)
GREETING_OR_SIGN_OFF = re.compile(
    r"^(dear\b|to whom|hello\b|hi\b|sincerely|yours|kind regards|best regards|regards|warm regards"
    r"|thank you for your time)",
    re.I,
)
REASONING_MARKERS = re.compile(
    r"^(the user|the candidate)\b|\b(the job ad|word count|hmm|let me)\b|^okay,", re.I | re.M
)
STOCK_OPENING = re.compile(
    r"^(i am|i'm|i would like to)\s+(excited\s+to\s+|writing\s+to\s+|delighted\s+to\s+)?"
    r"(apply|applying|application)",
    re.I,
)
VOLUNTEERED_GAP = re.compile(
    r"\b(have not|haven't|do not have|don't have|not yet|no experience|limited experience|"
    r"lack|yet to)\b",
    re.I,
)
LETTER_RULES = (
    "Write the body of a one-page cover letter: exactly 3 paragraphs of about 100 words each "
    "(300-340 words in total), separated by blank lines, plain text only. Rules: "
    "1) The first sentence is a specific hook about the company, taken from COMPANY NOTES "
    "(one concrete fact), and never begins with 'I am applying' or 'I am excited to apply'. "
    "Every company fact (size, counts, locations, products, history) must come from a line of "
    "COMPANY NOTES, which each end with their source; never state a company fact from memory "
    "or from the job ad, and do not print the source addresses. "
    "If COMPANY NOTES are missing or thin, open instead with a real connection between the "
    "candidate's CV and the company or its product (for example content the candidate made "
    "for that platform), never a generic claim. "
    "2) Pick only the 2-3 achievements from CANDIDATE most relevant to THIS ad (frontend: "
    "React, Vite, UX decisions, game UI; AI roles: RAG, local LLM, agents; security details only "
    "if the ad asks for them). Do not recite the CV. Use older experience (data analyst, "
    "video editor) only when it directly supports this role, otherwise leave it out. "
    "3) Use the title on the 'TITLE TO USE IN THE LETTER' line once, and reuse the ad's key "
    "terms naturally, but never repeat the ad's or the company's marketing wording back. "
    "4) Never mention a skill, tool or technology the candidate does not have, and never "
    "volunteer gaps or missing experience. No filler such as language fluency or 'backed by "
    "certifications'. "
    "5) Do not mention visas, work rights or citizenship; that is added separately. "
    "6) The last sentence of the letter must begin 'I would welcome the chance to discuss'. "
    "7) No greeting, sign-off, headings, bullet points or placeholders. "
    "8) Use Australian English spelling (centre, organisation, licence, analyse, colour). "
    "9) When JOB contains the ad's own requirements, work 1-2 of them into the letter in the "
    "ad's exact wording (a named technology, or a phrase such as 'backend services' or 'APIs') "
    "so the letter matches the ad's keywords. Use only requirements CANDIDATE genuinely has: "
    "prefer the terms listed on the 'AD TERMS THE CANDIDATE HAS' line, and never name a "
    "technology from the ad that CANDIDATE lacks. "
    "State only facts found in CANDIDATE or COMPANY NOTES; never claim a skill, tool, "
    "certificate, number or employer that is not there. Write in the first person in favour of "
    "the application. "
)
INSTRUCTIONS = (
    LETTER_RULES + "Put the letter between <letter> and </letter> tags with nothing else."
)
BATCH_INSTRUCTIONS = (
    "Under JOBS are several jobs, each starting with a line '=== JOB <id> ==='. For EACH job "
    "write its own cover letter. Rules for every letter: " + LETTER_RULES + "Each letter must be "
    "between 280 and 330 words in three paragraphs: count them, and never go under 270. Reply "
    "with one block per job, in the same order, each starting with its own line '=== JOB <id> ===' "
    "followed by the letter paragraphs separated by blank lines, and nothing else."
)
JOB_MARKER = re.compile(r"^=== JOB (\S+?) ===\s*$", re.M)
TOO_SHORT = (
    "\n\nYour previous letter had only {words} words, too short. Write 3 paragraphs of about "
    "105 words each (about 315 words in total), developing each chosen achievement with "
    "concrete detail."
)
TOO_LONG = (
    "\n\nYour previous letter had {words} words, too long. Write 3 paragraphs of about 100 "
    "words each, 300 words in total."
)
GAP_NOTICE = (
    "\n\nYour previous letter volunteered a gap or missing experience. Remove it and write "
    "only what the candidate has done."
)
STOCK_OPENING_NOTICE = (
    "\n\nYour previous letter opened with a stock 'I am applying' sentence. Open with one "
    "concrete fact about the company instead."
)
TAG_REMINDER = " Put only the letter, plain paragraphs, between <letter> and </letter> tags."


@dataclass(frozen=True)
class DraftedLetter:
    paragraphs: list[str]
    provider: str
    flags: list[str] = field(default_factory=list)

    @property
    def word_count(self) -> int:
        return sum(len(paragraph.split()) for paragraph in self.paragraphs)

    @property
    def leaks_reasoning(self) -> bool:
        return any(REASONING_MARKERS.search(paragraph) for paragraph in self.paragraphs)

    @property
    def has_stock_opening(self) -> bool:
        return bool(STOCK_OPENING.match(self.paragraphs[0].strip()))

    @property
    def volunteers_gap(self) -> bool:
        return any(VOLUNTEERED_GAP.search(paragraph) for paragraph in self.paragraphs)

    @property
    def is_acceptable(self) -> bool:
        in_range = MINIMUM_WORDS <= self.word_count <= MAXIMUM_WORDS
        clean = not (self.leaks_reasoning or self.has_stock_opening or self.volunteers_gap)
        return in_range and clean


@dataclass(frozen=True)
class BatchedJob:
    key: str
    job_text: str
    notes: str = ""


class LetterWriter(Protocol):
    def write_letter(self, profile_text: str, job_text: str) -> DraftedLetter: ...

    def write_letters(self, profile_text: str, jobs: list[BatchedJob]) -> dict[str, DraftedLetter]:
        """One letter per job from a single call; jobs whose letter broke the rules are missing."""
        ...


class AiLetterWriter:
    def __init__(self, ai: TaskAi) -> None:
        self._ai = ai

    def write_letter(self, profile_text: str, job_text: str) -> DraftedLetter:
        prompt = f"CANDIDATE\n{profile_text}\n\nJOB\n{job_text}"
        draft = self._draft(prompt)
        for _ in range(MAXIMUM_ATTEMPTS - 1):
            if draft.is_acceptable:
                return draft
            draft = self._draft(prompt + correction_for(draft))
        draft = trim_to_limit(draft)
        if draft.is_acceptable:
            return draft
        raise AiReplyError(
            f"The model's letter broke the letter rules: {describe_problems(draft)}."
        )

    def write_letters(self, profile_text: str, jobs: list[BatchedJob]) -> dict[str, DraftedLetter]:
        sections = [f"=== JOB {job.key} ===\n{job.job_text}\n{job.notes}".strip() for job in jobs]
        prompt = f"CANDIDATE\n{profile_text}\n\nJOBS\n" + "\n\n".join(sections)
        reply = self._ai.complete_attributed(
            AiRequest(TaskType.COVER_LETTER, BATCH_INSTRUCTIONS, prompt)
        )
        wanted = {job.key for job in jobs}
        drafts = {}
        for key, body in split_batch_reply(reply.text).items():
            draft = trim_to_limit(DraftedLetter(tidy_paragraphs(body), reply.provider))
            if key in wanted and draft.paragraphs and draft.is_acceptable:
                drafts[key] = draft
            else:
                logger.warning("Batched letter %r left out: %s", key, describe_problems(draft))
        missing = wanted - set(split_batch_reply(reply.text))
        if missing:
            logger.warning("Batch reply had no letter for %s", sorted(missing))
        return drafts

    def _draft(self, prompt: str) -> DraftedLetter:
        reply = self._ai.complete_attributed(AiRequest(TaskType.COVER_LETTER, INSTRUCTIONS, prompt))
        tagged = LETTER_TAGS.findall(reply.text)
        body = tagged[-1] if tagged else reply.text
        paragraphs = tidy_paragraphs(body)
        if not paragraphs:
            raise AiReplyError("The model returned an empty cover letter.")
        return DraftedLetter(paragraphs, reply.provider)


def split_batch_reply(text: str) -> dict[str, str]:
    parts = JOB_MARKER.split(text)
    return {key: body.strip() for key, body in zip(parts[1::2], parts[2::2], strict=True)}


def tidy_paragraphs(body: str) -> list[str]:
    blocks = [STRAY_TAGS.sub("", block).strip() for block in re.split(r"\n\s*\n", body)]
    kept = [block for block in blocks if block and not GREETING_OR_SIGN_OFF.match(block)]
    return [to_australian(block) for block in kept]


def describe_problems(draft: DraftedLetter) -> str:
    problems = {
        f"{draft.word_count} words (needs {MINIMUM_WORDS}-{MAXIMUM_WORDS})": not (
            MINIMUM_WORDS <= draft.word_count <= MAXIMUM_WORDS
        ),
        "it wrote its reasoning": draft.leaks_reasoning,
        "it opened with a stock application sentence": draft.has_stock_opening,
        "it volunteered a gap": draft.volunteers_gap,
    }
    return ", ".join(problem for problem, present in problems.items() if present)


def correction_for(draft: DraftedLetter) -> str:
    if draft.word_count in range(MINIMUM_WORDS, MAXIMUM_WORDS + 1):
        notice = GAP_NOTICE if draft.volunteers_gap else STOCK_OPENING_NOTICE
        return notice + TAG_REMINDER
    template = TOO_SHORT if draft.word_count < MINIMUM_WORDS else TOO_LONG
    return template.format(words=draft.word_count) + TAG_REMINDER


def trim_to_limit(draft: DraftedLetter) -> DraftedLetter:
    """Last resort for a model that ignores the length: drop closing sentences, last first."""
    paragraphs = list(draft.paragraphs)
    while sum(len(text.split()) for text in paragraphs) > MAXIMUM_WORDS:
        trimmable = [i for i, text in enumerate(paragraphs) if len(SENTENCE_END.split(text)) > 1]
        if not trimmable:
            break
        last = trimmable[-1]
        paragraphs[last] = " ".join(SENTENCE_END.split(paragraphs[last])[:-1])
    return DraftedLetter(paragraphs, draft.provider)
