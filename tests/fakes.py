from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel

from app.adapters.application_email_writing import (
    ApplicationEmailRequest,
    DraftedApplicationEmail,
)
from app.adapters.ats_boards import BoardJob
from app.adapters.company_research import CompanyResearch
from app.adapters.cover_letter_file import CoverLetter
from app.adapters.email_classification import EmailClassification
from app.adapters.employer_pages import FetchedPage, parse_page
from app.adapters.fit_scoring import FitScore
from app.adapters.follow_up_writing import DraftedFollowUp, FollowUpRequest
from app.adapters.letter_writing import DraftedLetter
from app.adapters.llm_provider import LLMReply, LLMRequest, TokenUsage
from app.adapters.mail_sender import OutgoingMail, SentMail
from app.adapters.mailbox import AuthorizationStart, MailFetch, MailMessage, MailQuery
from app.adapters.rendered_pages import RenderedResponse
from app.adapters.web_search import SearchHit
from app.core.ai import AiReply, AiRequest, ProviderTier
from app.core.company_brief import CompanyBrief
from app.core.company_facts import CompanyFact, SitePage
from app.core.errors import AiReplyError, AiUnavailableError
from app.core.job_text import job_key, normalise_company, normalise_title
from app.db.models import ApplicationStatus, ChangeSource, FollowUpStatus, ProfileData
from app.modules.ai.service import parse_json_reply
from app.modules.ai.usage import QueuedTask, UsageEntry, UsageRow, UsageTotals
from app.modules.answers.schemas import BankAnswer, NewBankAnswer
from app.modules.documents import LetterRecord
from app.modules.documents.schemas import NewLetter
from app.modules.email_watcher.schemas import PendingAuthorization, ReviewItem, StoredConnection
from app.modules.emailing.schemas import AuditEntry, NewOutbound, OutboundRecord
from app.modules.followups.schemas import NewFollowUp, StoredFollowUp
from app.modules.inbox import FitDetails, JobFacts, JobRecord, JobResolution, NewJob
from app.modules.inbox.repository import normalise_new
from app.modules.inbox.schemas import JobTidy
from app.modules.tracker import (
    ApplicationEdit,
    NewApplication,
    ReplyEvent,
    StatusEvent,
    StatusUpdate,
    TrackedApplication,
)


class FakeTaskAi:
    def __init__(self, reply: str | Sequence[str]) -> None:
        self._replies = [reply] if isinstance(reply, str) else list(reply)
        self.prompts: list[str] = []
        self.requests: list[AiRequest] = []
        self.provider = "fake-model"

    def complete(self, request: AiRequest) -> str:
        self.prompts.append(request.prompt)
        self.requests.append(request)
        return self._replies.pop(0) if len(self._replies) > 1 else self._replies[0]

    def complete_attributed(self, request: AiRequest) -> AiReply:
        return AiReply(self.complete(request), self.provider)

    def complete_structured[ModelT: BaseModel](
        self, request: AiRequest, schema: type[ModelT]
    ) -> ModelT:
        return parse_json_reply(self.complete(request), schema)


class FakeLLMProvider:
    def __init__(
        self,
        name: str = "fake-local",
        tier: ProviderTier = ProviderTier.LOCAL,
        outcomes: Sequence[str | Exception] = ("ok",),
    ) -> None:
        self.name = name
        self.tier = tier
        self.requests: list[LLMRequest] = []
        self._outcomes = list(outcomes)

    def complete(self, request: LLMRequest) -> LLMReply:
        self.requests.append(request)
        outcome = self._outcomes.pop(0) if len(self._outcomes) > 1 else self._outcomes[0]
        if isinstance(outcome, Exception):
            raise outcome
        return LLMReply(outcome, TokenUsage(input_tokens=100, output_tokens=50))


class InMemoryUsageRepository:
    def __init__(self, clock: Callable[[], datetime]) -> None:
        self._clock = clock
        self._entries: list[tuple[datetime, UsageEntry]] = []
        self._pause: datetime | None = None
        self._queued: list[QueuedTask] = []

    def add_entry(self, entry: UsageEntry) -> None:
        self._entries.append((self._clock(), entry))

    def totals_since(self, since: datetime) -> UsageTotals:
        recent = [entry for moment, entry in self._entries if moment >= since]
        return UsageTotals(
            calls=len(recent),
            tokens=sum(entry.usage.total for entry in recent),
            cost_aud=sum(entry.cost_aud for entry in recent),
            cache_read_tokens=sum(entry.usage.cache_read_tokens for entry in recent),
        )

    def list_rows_since(self, since: datetime) -> list[UsageRow]:
        return [
            UsageRow(moment, entry.usage.total, entry.cost_aud)
            for moment, entry in self._entries
            if moment >= since
        ]

    def find_pause(self) -> datetime | None:
        return self._pause

    def save_pause(self, resume_at: datetime) -> None:
        self._pause = resume_at

    def add_queued_task(self, task: QueuedTask) -> None:
        self._queued.append(task)

    def list_queued_tasks(self) -> list[QueuedTask]:
        return list(self._queued)


class FakeNotifier:
    def __init__(self) -> None:
        self.messages: list[str] = []

    def notify(self, message: str) -> None:
        self.messages.append(message)


class FakeCompanyResearcher:
    def __init__(self) -> None:
        self.site_texts: list[str] = []
        self.facts: list[CompanyFact] = []

    def research(self, company: str, job_text: str, site_text: str = "") -> CompanyResearch:
        self.site_texts.append(site_text)
        return CompanyResearch(
            summary=f"{company} makes games",
            product="Racing game",
            tech_stack=["Unreal"],
            recent_news=[],
            hiring_manager="unknown",
            facts=self.facts,
        )


class FakeWebReader:
    def __init__(self, site: str = "", text: str = "", pages: dict[str, str] | None = None) -> None:
        self.site, self.text, self.pages = site, text, pages or {}
        self.lookups: list[str] = []
        self.pages_read: list[str] = []

    def find_site(self, company: str) -> str:
        self.lookups.append(company)
        return self.site

    def read_site(self, site: str) -> str:
        return self.text

    def read_pages(self, site: str) -> list[SitePage]:
        return [SitePage(site, self.text)] if self.text else []

    def read_page(self, url: str) -> str:
        self.pages_read.append(url)
        return self.pages.get(url, "")


class FakeFullAdSource:
    def __init__(self, text: str = "") -> None:
        self.text = text
        self.asked: list[int] = []

    def find_full_ad(self, job: JobRecord) -> str:
        self.asked.append(job.id)
        return self.text


class InMemoryResearchCache:
    def __init__(self) -> None:
        self.saved: list[tuple[str, CompanyResearch, datetime]] = []

    def find_since(self, company_key: str, since: datetime) -> CompanyResearch | None:
        for key, research, moment in reversed(self.saved):
            if key == company_key and moment >= since:
                return research
        return None

    def save(self, company_key: str, research: CompanyResearch, moment: datetime) -> None:
        self.saved.append((company_key, research, moment))


class FakeLetterWriter:
    def __init__(self) -> None:
        self.batches: list[list[str]] = []
        self.singles = 0
        self._skip_in_batch: tuple[str, ...] = ()

    def write_letter(self, profile_text: str, job_text: str) -> DraftedLetter:
        self.singles += 1
        return DraftedLetter(["First paragraph.", "Second paragraph."], "fake-model")

    def write_letters(self, profile_text: str, jobs: list) -> dict[str, DraftedLetter]:
        self.batches.append([job.key for job in jobs])
        return {
            job.key: DraftedLetter(["Batched first.", "Batched second."], "fake-model")
            for job in jobs
            if job.key not in self._skip_in_batch
        }


class FakeCompanyBriefing:
    def __init__(self, brief: CompanyBrief | None = None) -> None:
        self.brief = brief or CompanyBrief()

    def brief_for(self, job_id: int) -> CompanyBrief:
        return self.brief


class InMemoryLetterRepository:
    def __init__(self) -> None:
        self.letters: list[LetterRecord] = []

    def add(self, job_id: int, new: NewLetter) -> LetterRecord:
        version = 1 + sum(1 for letter in self.letters if letter.job_id == job_id)
        letter = LetterRecord(
            id=len(self.letters) + 1,
            job_id=job_id,
            version=version,
            file_name="",
            text_deleted_at=None,
            created_at=datetime.now(UTC),
            **new.model_dump(),
        )
        self.letters.append(letter)
        return letter

    def list_for_job(self, job_id: int) -> list[LetterRecord]:
        return [letter for letter in self.letters if letter.job_id == job_id]

    def list_with_files(self) -> list[LetterRecord]:
        return [letter for letter in self.letters if letter.file_name]

    def set_file_name(self, letter_id: int, file_name: str) -> None:
        self.letters[letter_id - 1].file_name = file_name

    def clear_text(self, job_id: int, moment: datetime) -> int:
        live = [x for x in self.letters if x.job_id == job_id and x.text_deleted_at is None]
        for letter in live:
            letter.text, letter.text_deleted_at = "", moment
        return len(live)


class FakeCoverLetterFile:
    def __init__(self, directory: Path) -> None:
        self._directory = directory
        self.saved: list[tuple[CoverLetter, str]] = []

    def save(self, letter: CoverLetter, name: str) -> Path:
        self.saved.append((letter, name))
        self._directory.mkdir(parents=True, exist_ok=True)
        path = self._directory / name
        path.write_bytes(b"fake document")
        return path


class InMemoryProfileRepository:
    def __init__(self) -> None:
        self._profile: ProfileData | None = None

    def find(self) -> ProfileData | None:
        return self._profile

    def save(self, data: ProfileData) -> None:
        self._profile = data


class InMemoryJobRepository:
    def __init__(self) -> None:
        self._jobs: dict[int, JobRecord] = {}
        self._keys: dict[int, str] = {}
        self.tracked: frozenset[int] = frozenset()

    def create(self, new: NewJob) -> JobRecord:
        clean = normalise_new(new)
        job = JobRecord(id=len(self._jobs) + 1, fit_score=None, **clean.model_dump())
        self._jobs[job.id] = job
        self._keys[job.id] = job_key(clean.title, clean.company)
        return job

    def find(self, job_id: int) -> JobRecord | None:
        return self._jobs.get(job_id)

    def find_duplicate(self, new: NewJob) -> JobRecord | None:
        key = job_key(normalise_title(new.title), normalise_company(new.company))
        for job in self._jobs.values():
            if (new.url and job.url == new.url) or self._keys[job.id] == key:
                return job
        return None

    def list_all(self, include_excluded: bool) -> list[JobRecord]:
        return [job for job in self._jobs.values() if include_excluded or not job.excluded]

    def list_scored(self, minimum_score: int) -> list[JobRecord]:
        return [
            job
            for job in self._jobs.values()
            if not job.excluded and job.fit_score is not None and job.fit_score >= minimum_score
        ]

    def list_facts(self) -> list[JobFacts]:
        return [JobFacts.model_validate(job, from_attributes=True) for job in self._jobs.values()]

    def find_by_url(self, url: str) -> list[JobRecord]:
        return [job for job in self._jobs.values() if job.url == url]

    def tracked_job_ids(self) -> frozenset[int]:
        return self.tracked

    def mark_excluded(self, job_id: int, reason: str) -> None:
        self._jobs[job_id].excluded = True
        self._jobs[job_id].excluded_reason = reason

    def update_description(self, job_id: int, description: str) -> None:
        self._jobs[job_id].description = description

    def set_thin_ad(self, job_id: int, thin: bool) -> None:
        self._jobs[job_id].thin_ad = thin

    def set_pinned(self, job_id: int, pinned: bool) -> None:
        self._jobs[job_id].pinned = pinned

    def update_resolution(self, job_id: int, resolution: JobResolution) -> None:
        found = self._jobs[job_id]
        changes = {
            **resolution.model_dump(exclude={"status"}),
            "resolver_status": resolution.status,
            "resolver_checked_at": datetime.now(UTC),
        }
        self._jobs[job_id] = found.model_copy(update=changes)

    def tidy(self, job_id: int, tidy: JobTidy) -> None:
        self._jobs[job_id].location = tidy.location
        self._keys[job_id] = tidy.dedupe_key

    def update_fit(self, job_id: int, details: FitDetails) -> None:
        job = self._jobs[job_id]
        job.fit_score = details.score
        job.model_score = details.score if details.model_score is None else details.model_score
        job.fit_reasons = details.reasons
        job.missing_skills = details.missing_skills


class FakeFitScorer:
    def __init__(self) -> None:
        self.received: list[tuple[str, str]] = []

    def score(self, profile_text: str, job_text: str) -> FitScore:
        self.received.append((profile_text, job_text))
        return FitScore(score=82, reasons=["Matches Python"], missing_skills=["Unreal"])


class InMemoryApplicationRepository:
    def __init__(self) -> None:
        self._applications: dict[int, TrackedApplication] = {}
        self._events: dict[int, list[StatusEvent]] = {}

    def create(self, new: NewApplication) -> TrackedApplication:
        identifier = len(self._applications) + 1
        application = TrackedApplication(
            id=identifier, job_id=new.job_id or identifier, **new.model_dump(exclude={"job_id"})
        )
        self._applications[identifier] = application
        self._events[identifier] = []
        self._record_event(
            identifier,
            "",
            StatusUpdate(status=new.status, source=ChangeSource.MANUAL, note=new.note),
        )
        return application

    def find(self, application_id: int) -> TrackedApplication | None:
        return self._applications.get(application_id)

    def list_all(self) -> list[TrackedApplication]:
        return list(self._applications.values())

    def list_with_status(self, status: ApplicationStatus) -> list[TrackedApplication]:
        return [item for item in self._applications.values() if item.status == status]

    def update_status(self, application_id: int, update: StatusUpdate) -> None:
        application = self._applications[application_id]
        self._record_event(application_id, application.status, update)
        application.status = update.status

    def update_details(self, application_id: int, edit: ApplicationEdit) -> None:
        self._applications[application_id].sqlmodel_update(edit.model_dump(exclude_unset=True))

    def delete(self, application_id: int) -> None:
        self._applications.pop(application_id, None)
        self._events.pop(application_id, None)

    def list_events(self, application_id: int) -> list[StatusEvent]:
        return list(self._events[application_id])

    def list_replies_since(self, since: datetime) -> list[ReplyEvent]:
        return [
            ReplyEvent(
                application_id=application_id,
                title=self._applications[application_id].title,
                company=self._applications[application_id].company,
                status=event.to_status,
                note=event.note,
                received_at=event.created_at,
            )
            for application_id, events in self._events.items()
            for event in events
            if event.source == ChangeSource.EMAIL
            and event.to_status != ApplicationStatus.APPLIED
            and event.created_at >= since
        ]

    def _record_event(self, application_id: int, previous: str, update: StatusUpdate) -> None:
        self._events[application_id].append(
            StatusEvent(
                from_status=previous,
                to_status=update.status,
                source=update.source,
                note=update.note,
                created_at=datetime.now(UTC),
            )
        )


class FakeMailboxReader:
    def __init__(
        self,
        name: str = "gmail",
        messages: Sequence[MailMessage] = (),
        missing: Sequence[str] = (),
    ) -> None:
        self.name = name
        self._messages = list(messages)
        self._missing = list(missing)
        self.queries: list[MailQuery] = []
        self.failure: Exception | None = None

    def missing_setup(self) -> list[str]:
        return list(self._missing)

    def start_authorization(self, redirect_uri: str) -> AuthorizationStart:
        return AuthorizationStart(
            url=f"https://auth.example.test/?redirect={redirect_uri}",
            state="state-1",
            data={"redirect_uri": redirect_uri},
        )

    def finish_authorization(self, data: dict, params: Mapping[str, str]) -> str:
        return f"token-for-{params['code']}"

    def fetch_messages(self, token: str, query: MailQuery) -> MailFetch:
        self.queries.append(query)
        if self.failure is not None:
            raise self.failure
        wanted = [message for message in self._messages if bool(message.recipient) == query.sent]
        return MailFetch(messages=wanted, token=token.removesuffix("+refreshed") + "+refreshed")


class InMemoryConnectionStore:
    def __init__(self) -> None:
        self.connections: dict[str, StoredConnection] = {}

    def find(self, provider: str) -> StoredConnection | None:
        return self.connections.get(provider)

    def save(self, provider: str, encrypted_token: str) -> None:
        previous = self.connections.get(provider)
        synced = None if previous is None else previous.last_synced_at
        self.connections[provider] = StoredConnection(encrypted_token, synced)

    def mark_synced(self, provider: str, moment: datetime) -> None:
        stored = self.connections[provider]
        self.connections[provider] = StoredConnection(stored.encrypted_token, moment)


class InMemoryAuthorizationStore:
    def __init__(self) -> None:
        self.pending: dict[str, PendingAuthorization] = {}

    def save(self, state: str, pending: PendingAuthorization) -> None:
        self.pending[state] = pending

    def take(self, state: str) -> PendingAuthorization | None:
        return self.pending.pop(state, None)


class InMemoryMailLedger:
    def __init__(self) -> None:
        self.processed: set[tuple[str, str]] = set()
        self.review: list[ReviewItem] = []

    def is_processed(self, provider: str, message_id: str) -> bool:
        return (provider, message_id) in self.processed

    def mark_processed(self, provider: str, message_id: str) -> None:
        self.processed.add((provider, message_id))

    def processed_ids(self, provider: str) -> frozenset[str]:
        return frozenset(identifier for name, identifier in self.processed if name == provider)

    def add_review(
        self, provider: str, message: MailMessage, classification: EmailClassification
    ) -> None:
        self.review.append(
            ReviewItem(
                id=len(self.review) + 1,
                provider=provider,
                sender=message.sender,
                subject=message.subject,
                excerpt=message.excerpt,
                category=classification.category,
                company_hint=classification.company,
                role_hint=classification.role,
                job_url=classification.job_url,
                received_at=message.received_at,
            )
        )

    def list_review(self) -> list[ReviewItem]:
        return list(self.review)

    def remove_review(self, item_id: int) -> None:
        self.review = [item for item in self.review if item.id != item_id]


class FakeEmailClassifier:
    def __init__(self, by_subject: Mapping[str, EmailClassification]) -> None:
        self._by_subject = by_subject
        self.seen: list[str] = []

    def classify(self, message: MailMessage) -> EmailClassification:
        self.seen.append(message.subject)
        outcome = self._by_subject[message.subject]
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


class InMemoryAnswerRepository:
    def __init__(self) -> None:
        self._answers: dict[int, tuple[str, BankAnswer]] = {}

    def list_all(self) -> list[BankAnswer]:
        return [answer for _, answer in self._answers.values()]

    def find(self, answer_id: int) -> BankAnswer | None:
        found = self._answers.get(answer_id)
        return None if found is None else found[1]

    def find_by_key(self, question_key: str) -> BankAnswer | None:
        for key, answer in self._answers.values():
            if key == question_key:
                return answer
        return None

    def list_for_topic(self, topic: str) -> list[BankAnswer]:
        return [answer for _, answer in self._answers.values() if answer.topic == topic]

    def save(self, new: NewBankAnswer) -> BankAnswer:
        existing = self.find_by_key(new.question_key)
        identifier = existing.id if existing else len(self._answers) + 1
        answer = BankAnswer(
            id=identifier,
            topic=new.topic,
            question=new.question,
            answer=new.answer,
            updated_at=datetime.now(UTC),
        )
        self._answers[identifier] = (new.question_key, answer)
        return answer

    def update(self, answer_id: int, answer: str) -> BankAnswer:
        key, current = self._answers[answer_id]
        changed = current.model_copy(update={"answer": answer, "updated_at": datetime.now(UTC)})
        self._answers[answer_id] = (key, changed)
        return changed

    def mark_used(self, answer_id: int) -> None:
        key, current = self._answers[answer_id]
        used = current.model_copy(update={"last_used_at": datetime.now(UTC)})
        self._answers[answer_id] = (key, used)

    def remove(self, answer_id: int) -> None:
        self._answers.pop(answer_id, None)


class FakeEmbedder:
    """Maps known texts to chosen vectors; unknown texts get an unrelated one."""

    def __init__(
        self, vectors: dict[str, list[float]] | None = None, available: bool = True
    ) -> None:
        self._vectors = vectors or {}
        self._available = available
        self.calls = 0

    def embed(self, texts: list[str]) -> list[list[float]]:
        self.calls += 1
        if not self._available:
            raise AiUnavailableError("the embedding model is not available")
        return [self._vectors.get(text, [0.0, 0.0, 1.0]) for text in texts]


class FakeAnswerAdapter:
    def __init__(self, adapted: str = "") -> None:
        self._adapted = adapted
        self.received: list[tuple[str, list]] = []

    def adapt(self, question: str, examples: list) -> str:
        self.received.append((question, examples))
        return self._adapted


class InMemoryFollowUpRepository:
    def __init__(self) -> None:
        self._items: dict[int, StoredFollowUp] = {}

    def add(self, new: NewFollowUp) -> StoredFollowUp:
        stored = StoredFollowUp(
            id=len(self._items) + 1,
            status=FollowUpStatus.DRAFT,
            created_at=datetime.now(UTC),
            **new.model_dump(),
        )
        self._items[stored.id] = stored
        return stored

    def find(self, follow_up_id: int) -> StoredFollowUp | None:
        return self._items.get(follow_up_id)

    def list_with_status(self, status: FollowUpStatus) -> list[StoredFollowUp]:
        return [item for item in self._items.values() if item.status == status]

    def application_ids(self) -> frozenset[int]:
        return frozenset(item.application_id for item in self._items.values())

    def update_text(self, follow_up_id: int, text: str) -> None:
        self._items[follow_up_id].text = text

    def update_status(self, follow_up_id: int, status: FollowUpStatus) -> None:
        self._items[follow_up_id].status = status


class FakeFollowUpWriter:
    def __init__(self, failing: bool = False) -> None:
        self.requests: list[FollowUpRequest] = []
        self._failing = failing

    def write(self, request: FollowUpRequest) -> DraftedFollowUp:
        self.requests.append(request)
        if self._failing:
            raise AiReplyError("the model returned nothing")
        body = (
            "I applied for the role last week and remain keen on it. "
            "My Python and FastAPI work lines up with the stack in your ad. "
            "I would welcome a short conversation about the team. "
            "Thank you for your time."
        )
        return DraftedFollowUp(body, "fake-premium")


class FakePageFetcher:
    def __init__(self, pages: dict[str, str]) -> None:
        self._pages = pages
        self.asked: list[str] = []
        self.exhausted = False

    def fetch(self, url: str) -> FetchedPage | None:
        self.asked.append(url)
        html = self._pages.get(url)
        return None if html is None else parse_page(url, html)


class FakeAtsBoard:
    def __init__(self, name: str, postings: dict[str, list[BoardJob]]) -> None:
        self.name = name
        self._postings = postings

    def fetch(self, slug: str) -> list[BoardJob]:
        return self._postings.get(slug, [])


class InMemoryOutboxRepository:
    def __init__(self, clock: Callable[[], datetime] = lambda: datetime.now(UTC)) -> None:
        self._clock = clock
        self.records: dict[int, OutboundRecord] = {}
        self.audit: list[AuditEntry] = []

    def add(self, new: NewOutbound) -> OutboundRecord:
        record = OutboundRecord(
            id=len(self.records) + 1,
            sent_at=None,
            provider_message_id="",
            error="",
            created_at=self._clock(),
            **new.model_dump(),
        )
        self.records[record.id] = record
        return record

    def find(self, outbound_id: int) -> OutboundRecord | None:
        return self.records.get(outbound_id)

    def list_all(self) -> list[OutboundRecord]:
        return list(self.records.values())

    def update(self, outbound_id: int, changes: dict) -> OutboundRecord:
        changed = self.records[outbound_id].model_copy(update=changes)
        self.records[outbound_id] = changed
        return changed

    def add_audit(self, outbound_id: int, event: str, detail: str = "") -> None:
        self.audit.append(
            AuditEntry(
                outbound_id=outbound_id, event=event, detail=detail, created_at=datetime.now(UTC)
            )
        )

    def list_audit(self, outbound_id: int) -> list[AuditEntry]:
        return [entry for entry in self.audit if entry.outbound_id == outbound_id]


class FakeApplicationEmailWriter:
    def __init__(self, flags: list[str] | None = None) -> None:
        self._flags = flags or []
        self.requests: list[ApplicationEmailRequest] = []

    def write(self, request: ApplicationEmailRequest) -> DraftedApplicationEmail:
        self.requests.append(request)
        body = "I am applying. My CV is attached. I would love to talk. Thank you."
        return DraftedApplicationEmail(body, "fake-model", list(self._flags))


class FakeSendingPort:
    def __init__(self, allowed: bool = True) -> None:
        self.allowed = allowed
        self.sent: list[tuple[str, OutgoingMail]] = []
        self.failure: Exception | None = None

    def can_send(self, provider: str) -> bool:
        return self.allowed

    def send_message(self, provider: str, mail: OutgoingMail) -> SentMail:
        if self.failure is not None:
            raise self.failure
        self.sent.append((provider, mail))
        number = len(self.sent)
        return SentMail(f"message-{number}", f"thread-{number}", f"<id{number}@mail.example>")


class FakeCvStore:
    def save(self, user_id: int, filename: str, data: bytes) -> str:
        return f"{user_id}/{filename}"

    def read(self, stored_name: str) -> bytes:
        return b"%PDF-original CV bytes"


class FakePdfRenderer:
    def render(self, heading: str, paragraphs: list[str]) -> bytes:
        return b"%PDF-fake " + heading.encode() + b"|".join(p.encode() for p in paragraphs)


class FakeWebSearch:
    def __init__(self, hits: list[SearchHit], failure: Exception | None = None) -> None:
        self._hits = hits
        self._failure = failure
        self.queries: list[str] = []

    def search(self, query: str) -> list[SearchHit]:
        self.queries.append(query)
        if self._failure is not None:
            raise self._failure
        return self._hits


class InMemorySearchStore:
    def __init__(self) -> None:
        self.rows: list[tuple[str, list[SearchHit], datetime]] = []

    def find_since(self, query_key: str, since: datetime) -> list[SearchHit] | None:
        found = [hits for key, hits, at in self.rows if key == query_key and at >= since]
        return found[-1] if found else None

    def save(self, query_key: str, hits: list[SearchHit], moment: datetime) -> None:
        self.rows.append((query_key, hits, moment))

    def count_since(self, since: datetime) -> int:
        return sum(1 for _, _, at in self.rows if at >= since)


class FakePageRenderer:
    def __init__(self, pages: dict[str, str], status: int = 200) -> None:
        self._pages = pages
        self._status = status
        self.rendered: list[str] = []

    def render(self, url: str):
        self.rendered.append(url)
        html = self._pages.get(url)
        return None if html is None else RenderedResponse(self._status, url, html)
