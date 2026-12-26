from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Protocol

from app.adapters.cover_letter_file import CoverLetter, CoverLetterFile, build_file_name
from app.adapters.letter_writing import SENTENCE_END, BatchedJob, DraftedLetter, LetterWriter
from app.core.ad_terms import ad_terms_candidate_has
from app.core.company_brief import CompanyBrief
from app.core.descriptions import JOB_AD_BUDGET, describe_letter_facts
from app.core.errors import (
    AiReplyError,
    AiUnavailableError,
    JobAdTooThinError,
    LetterNotFoundError,
    LetterTextDeletedError,
)
from app.core.job_text import is_stub_ad, short_title
from app.core.relevance import trim_to_budget
from app.db.models import ProfileData
from app.modules.documents.job_ads import MINIMUM_AD_CHARACTERS, FullAdSource
from app.modules.documents.repository import LetterRepository
from app.modules.documents.run_log import (
    LetterRunLog,
    NoLetterRunLog,
    NoPremiumMeter,
    PremiumMeter,
)
from app.modules.documents.schemas import (
    LetterRecord,
    LetterRunRecord,
    NewLetter,
    TitleLetterReport,
)
from app.modules.inbox import InboxService, JobRecord
from app.modules.profile import ProfileService

PARAGRAPH_BREAK = "\n\n"
WORK_RIGHTS_CLAUSE = "I have full working rights in Australia"
WELCOME_OPENING = "I would welcome"
TITLE_ONLY_NOTICE = (
    "The full ad is not available. Write only from the title, the company and the candidate's "
    "facts. Do not state or imply any duty, requirement or technology that the title does not "
    "contain."
)


class CompanyBriefing(Protocol):
    def brief_for(self, job_id: int) -> CompanyBrief: ...


@dataclass(frozen=True)
class DocumentTools:
    writer: LetterWriter
    files: CoverLetterFile
    letters: LetterRepository
    briefing: CompanyBriefing
    ads: FullAdSource
    batch_size: int = 1
    meter: PremiumMeter = field(default_factory=NoPremiumMeter)
    run_log: LetterRunLog = field(default_factory=NoLetterRunLog)


class DocumentService:
    def __init__(self, profiles: ProfileService, inbox: InboxService, tools: DocumentTools) -> None:
        self._profiles = profiles
        self._inbox = inbox
        self._tools = tools

    def draft_cover_letter(self, job_id: int) -> LetterRecord:
        job = self._with_full_ad(self._inbox.get_job(job_id))
        profile = self._profiles.get_profile()
        brief = self._tools.briefing.brief_for(job_id)
        job_text = trim_to_budget(job.as_text(), JOB_AD_BUDGET)
        drafted = self._tools.writer.write_letter(
            describe_letter_facts(profile, brief.notes, job_text),
            f"{job_text}\n{describe_ad_terms(job_text, profile)}"
            f"TITLE TO USE IN THE LETTER: {short_title(job.title)}",
        )
        new = NewLetter(
            provider=drafted.provider,
            text=PARAGRAPH_BREAK.join(with_work_rights(drafted.paragraphs, profile)),
            word_count=drafted.word_count,
            flags=drafted.flags,
        )
        return self._tools.letters.add(job_id, new)

    def draft_title_based_letter(self, job_id: int) -> LetterRecord:
        """For a stub ad the employer site could not complete: title, company and profile only."""
        job = self._inbox.get_job(job_id)
        profile = self._profiles.get_profile()
        brief = self._tools.briefing.brief_for(job_id)
        drafted = self._tools.writer.write_letter(
            describe_letter_facts(profile, brief.notes, describe_title_only(job)),
            f"{describe_title_only(job)}\nTITLE TO USE IN THE LETTER: {short_title(job.title)}",
        )
        return self._store_title_letter(job.id, profile, drafted)

    def write_title_based_letters(self, jobs: list[JobRecord], limit: int) -> TitleLetterReport:
        report = TitleLetterReport()
        waiting = [
            job
            for job in sorted(jobs, key=lambda job: job.fit_score or 0, reverse=True)
            if needs_title_based_letter(job) and not self._tools.letters.list_for_job(job.id)
        ][:limit]
        if not waiting:
            return report
        started_at, before = datetime.now(UTC), self._tools.meter.totals()
        size = max(self._tools.batch_size, 1)
        for start in range(0, len(waiting), size):
            if not self._write_chunk(waiting[start : start + size], report):
                break
        after = self._tools.meter.totals()
        self._tools.run_log.record(
            LetterRunRecord(
                started_at=started_at,
                batch_size=size,
                calls=after.calls - before.calls,
                tokens=after.tokens - before.tokens,
                letters=report.written,
            )
        )
        return report

    def _write_chunk(self, jobs: list[JobRecord], report: TitleLetterReport) -> bool:
        if len(jobs) == 1 and self._tools.batch_size <= 1:
            return self._write_alone(jobs[0], report)
        return self._write_batch(jobs, report)

    def _write_batch(self, jobs: list[JobRecord], report: TitleLetterReport) -> bool:
        """One premium call for the whole batch; a letter that broke the rules is retried alone."""
        profile = self._profiles.get_profile()
        shared_facts = describe_letter_facts(profile, "", " ".join(job.title for job in jobs))
        try:
            drafts = self._tools.writer.write_letters(shared_facts, self._batched(jobs))
        except AiUnavailableError as error:
            report.problems.append(f"letters for jobs {[job.id for job in jobs]}: {error}")
            return False
        except AiReplyError:
            drafts = {}
        for job in jobs:
            drafted = drafts.get(str(job.id))
            if drafted is not None:
                self._store_title_letter(job.id, profile, drafted)
                report.written += 1
            elif not self._write_alone(job, report):
                return False
        return True

    def _write_alone(self, job: JobRecord, report: TitleLetterReport) -> bool:
        """Whether the run should go on: a letter that failed on the rules does not stop it."""
        try:
            self.draft_title_based_letter(job.id)
        except AiUnavailableError as error:
            report.problems.append(f"letter for job {job.id}: {error}")
            return False
        except AiReplyError as error:
            report.problems.append(f"letter for job {job.id}: {error}")
            return True
        report.written += 1
        return True

    def _batched(self, jobs: list[JobRecord]) -> list[BatchedJob]:
        return [
            BatchedJob(
                str(job.id),
                f"{describe_title_only(job)}\nTITLE TO USE IN THE LETTER: {short_title(job.title)}",
                self._tools.briefing.brief_for(job.id).notes,
            )
            for job in jobs
        ]

    def _store_title_letter(
        self, job_id: int, profile: ProfileData, drafted: DraftedLetter
    ) -> LetterRecord:
        new = NewLetter(
            provider=drafted.provider,
            text=PARAGRAPH_BREAK.join(with_work_rights(drafted.paragraphs, profile)),
            word_count=drafted.word_count,
            flags=drafted.flags,
            title_based=True,
        )
        return self._tools.letters.add(job_id, new)

    def list_letters(self, job_id: int) -> list[LetterRecord]:
        self._inbox.get_job(job_id)
        return self._tools.letters.list_for_job(job_id)

    def create_cover_letter_file(self, job_id: int, version: int | None = None) -> Path:
        """Builds the Word file from the stored text; the database stays the record."""
        job = self._inbox.get_job(job_id)
        letter = self._pick_letter(job_id, version)
        if letter.text_deleted_at is not None:
            raise LetterTextDeletedError(job_id, letter.version)
        profile = self._profiles.get_profile()
        contact = self._tools.briefing.brief_for(job_id).contact_name
        document = CoverLetter(
            greeting=f"Dear {contact}," if contact else "Dear Hiring Team,",
            signature_line=describe_signature(profile),
            company=job.company,
            job_title=job.title,
            written_on=date.today(),
            paragraphs=letter.text.split(PARAGRAPH_BREAK),
        )
        name = build_file_name(profile.full_name, job.company)
        path = self._tools.files.save(document, name)
        self._tools.letters.set_file_name(letter.id, name)
        return path

    def _with_full_ad(self, job: JobRecord) -> JobRecord:
        """A stub ad makes a generic, invention-prone letter: fetch the full ad or flag the job."""
        if len(job.description) >= MINIMUM_AD_CHARACTERS:
            return job
        found = self._tools.ads.find_full_ad(job)
        if len(found) < MINIMUM_AD_CHARACTERS:
            self._inbox.flag_thin_ad(job.id)
            raise JobAdTooThinError(job.id, len(job.description))
        self._inbox.record_full_description(job.id, found)
        return self._inbox.get_job(job.id)

    def _pick_letter(self, job_id: int, version: int | None) -> LetterRecord:
        letters = self._tools.letters.list_for_job(job_id)
        wanted = [letter for letter in letters if version in (None, letter.version)]
        if not wanted:
            raise LetterNotFoundError(job_id, version)
        return wanted[-1]


def describe_signature(profile: ProfileData) -> str:
    details = [profile.full_name, profile.phone, profile.email, profile.linkedin]
    return " | ".join(detail for detail in details if detail)


def with_work_rights(paragraphs: list[str], profile: ProfileData) -> list[str]:
    """The sentence is fixed text from a profile fact, so the model cannot improvise visa claims."""
    if not profile.has_full_work_rights:
        return paragraphs
    *earlier, last = paragraphs
    *sentences, closing = SENTENCE_END.split(last)
    if closing.startswith(WELCOME_OPENING):
        closing = f"{WORK_RIGHTS_CLAUSE} and would welcome{closing[len(WELCOME_OPENING) :]}"
    else:
        sentences, closing = [*sentences, closing], f"{WORK_RIGHTS_CLAUSE}."
    return [*earlier, " ".join([*sentences, closing])]


def needs_title_based_letter(job: JobRecord) -> bool:
    return is_stub_ad(job.description) and job.resolver_checked_at is not None and not job.excluded


def describe_title_only(job: JobRecord) -> str:
    lines = [f"Title: {job.title}", f"Company: {job.company}"]
    if job.location:
        lines.append(f"Location: {job.location}")
    lines.append(TITLE_ONLY_NOTICE)
    return "\n".join(lines)


class NoLetters:
    def write_title_based_letters(self, jobs: list[JobRecord], limit: int) -> TitleLetterReport:
        return TitleLetterReport()


def describe_ad_terms(job_text: str, profile: ProfileData) -> str:
    terms = ad_terms_candidate_has(job_text, profile.skills)
    return f"AD TERMS THE CANDIDATE HAS: {', '.join(terms)}\n" if terms else ""
