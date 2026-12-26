from datetime import timedelta

import pytest

from app.adapters.company_research import BASIS, AiCompanyResearcher
from app.core.errors import AiReplyError, JobNotFoundError
from app.db.models import current_time
from app.modules.inbox import InboxService, NewJob
from app.modules.research import ResearchService, ResearchSources
from fakes import (
    FakeCompanyResearcher,
    FakeTaskAi,
    FakeWebReader,
    InMemoryJobRepository,
    InMemoryResearchCache,
)

REPLY = (
    '{"summary": "Indie studio", "product": "Racing game", "tech_stack": ["Unreal"], '
    '"recent_news": [], "hiring_manager": "unknown"}'
)


def build(web: FakeWebReader, cache: InMemoryResearchCache | None = None):
    inbox = InboxService(InMemoryJobRepository())
    researcher = FakeCompanyResearcher()
    sources = ResearchSources(web, cache or InMemoryResearchCache(), cache_days=30)
    return ResearchService(inbox, researcher, sources), inbox, researcher


def test_research_uses_the_company_of_the_job() -> None:
    service, inbox, _ = build(FakeWebReader())
    job = inbox.add_job(NewJob(title="Programmer", company="Example Studio"))

    assert service.research_company(job.id).summary == "Example Studio makes games"


def test_research_of_unknown_job_is_reported() -> None:
    service, _, _ = build(FakeWebReader())

    with pytest.raises(JobNotFoundError):
        service.research_company(99)


def test_website_text_grounds_the_summary_and_is_named_as_the_basis() -> None:
    web = FakeWebReader("https://example.studio", "We make racing games.")
    service, inbox, researcher = build(web)
    job = inbox.add_job(NewJob(title="Programmer", company="Example Studio"))

    research = service.research_company(job.id)

    assert researcher.site_texts == ["PAGE https://example.studio\nWe make racing games."]
    assert research.website == "https://example.studio"
    assert "company website" in research.basis


def test_a_second_request_within_30_days_uses_the_cache_without_visiting_the_site() -> None:
    web = FakeWebReader("https://example.studio", "We make racing games.")
    service, inbox, researcher = build(web)
    first = inbox.add_job(NewJob(title="Programmer", company="Example Studio Pty Ltd"))
    second = inbox.add_job(NewJob(title="Artist", company="EXAMPLE STUDIO"))

    service.research_company(first.id)
    service.research_company(second.id)

    assert web.lookups == ["Example Studio Pty Ltd"]
    assert len(researcher.site_texts) == 1


def test_research_older_than_30_days_is_fetched_again() -> None:
    web = FakeWebReader("https://example.studio", "We make racing games.")
    cache = InMemoryResearchCache()
    service, inbox, researcher = build(web, cache)
    job = inbox.add_job(NewJob(title="Programmer", company="Example Studio"))
    service.research_company(job.id)
    key, research, moment = cache.saved[0]
    cache.saved[0] = (key, research, moment - timedelta(days=31))

    service.research_company(job.id)

    assert len(researcher.site_texts) == 2
    assert cache.saved[-1][2] > current_time() - timedelta(minutes=1)


def test_without_a_website_nothing_is_cached_and_the_basis_is_model_knowledge() -> None:
    service, inbox, _ = build(FakeWebReader())
    cache = service._sources.cache  # noqa: SLF001 - inspecting the fake
    job = inbox.add_job(NewJob(title="Programmer", company="Example Studio"))

    service.research_company(job.id)

    assert cache.saved == []


def test_ai_researcher_reads_the_reply_and_states_its_basis() -> None:
    client = FakeTaskAi(REPLY)

    research = AiCompanyResearcher(client).research("Example Studio", "Title: Programmer")

    assert research.tech_stack == ["Unreal"]
    assert research.basis == BASIS
    assert "Example Studio" in client.prompts[0]


def test_website_text_is_put_in_the_prompt() -> None:
    client = FakeTaskAi(REPLY)

    AiCompanyResearcher(client).research("Example Studio", "Title: Programmer", "We make games")

    assert "We make games" in client.prompts[0]


def test_ai_researcher_rejects_an_unreadable_reply() -> None:
    researcher = AiCompanyResearcher(FakeTaskAi("Sorry, no idea."))

    with pytest.raises(AiReplyError):
        researcher.research("Example Studio", "Title: Programmer")
