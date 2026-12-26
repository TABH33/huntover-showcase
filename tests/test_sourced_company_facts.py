from app.adapters.letter_fact_check import unsourced_figures
from app.core.company_facts import (
    CompanyFact,
    SitePage,
    describe_sourced_facts,
    format_pages,
    verify_facts,
)
from app.modules.inbox import InboxService, NewJob
from app.modules.research import CompanyBriefing, ResearchService, ResearchSources
from fakes import (
    FakeCompanyResearcher,
    FakeWebReader,
    InMemoryJobRepository,
    InMemoryResearchCache,
)

HOME = SitePage("https://example.studio", "We run 1,200+ servers in 31 countries.")
ABOUT = SitePage("https://example.studio/about", "Founded in 2013 by five engineers.")


def test_a_fact_is_kept_when_its_page_was_read_and_shows_its_figures() -> None:
    fact = CompanyFact(
        statement="Runs more than 1,200 servers in 31 countries.", source_url=HOME.url
    )

    assert verify_facts([fact], [HOME, ABOUT]) == [fact]


def test_a_figure_that_is_not_on_the_cited_page_drops_the_fact() -> None:
    wrong = CompanyFact(statement="Runs 1,100 servers in 31 countries.", source_url=HOME.url)
    elsewhere = CompanyFact(statement="Runs 1,200 servers.", source_url=ABOUT.url)

    assert verify_facts([wrong, elsewhere], [HOME, ABOUT]) == []


def test_a_fact_citing_a_page_that_was_never_read_is_dropped() -> None:
    invented = CompanyFact(statement="Has offices abroad.", source_url="https://example.studio/x")

    assert verify_facts([invented], [HOME]) == []


def test_a_fact_is_dropped_when_the_page_gives_another_number_for_the_same_thing() -> None:
    page = SitePage(
        "https://example.studio/about",
        "1,200+ Enabled Data Centers. Our footprint of more than 1,100 data centres across "
        "31 countries.",
    )
    conflicted = CompanyFact(statement="Has 1,200+ enabled data centers", source_url=page.url)
    steady = CompanyFact(statement="Operates in more than 31 countries", source_url=page.url)

    assert verify_facts([conflicted, steady], [page]) == [steady]


def test_pages_are_labelled_with_their_address_for_the_researcher() -> None:
    assert format_pages([HOME]).startswith("PAGE https://example.studio\nWe run")


def test_each_note_line_ends_with_its_source() -> None:
    fact = CompanyFact(statement="Founded in 2013.", source_url=ABOUT.url)

    assert describe_sourced_facts([fact]) == (
        "- Founded in 2013. (source: https://example.studio/about)"
    )


def build_briefing(facts: list[CompanyFact], text: str) -> tuple[CompanyBriefing, int]:
    inbox = InboxService(InMemoryJobRepository())
    web = FakeWebReader("https://example.studio", text)
    sources = ResearchSources(web, InMemoryResearchCache(), cache_days=30)
    researcher = FakeCompanyResearcher()
    researcher.facts = facts
    research = ResearchService(inbox, researcher, sources)
    job = inbox.add_job(NewJob(title="Programmer", company="Example Studio"))
    return CompanyBriefing(research), job.id


def test_letter_notes_hold_only_verified_facts_with_their_sources() -> None:
    good = CompanyFact(
        statement="Runs more than 1,200 servers.", source_url="https://example.studio"
    )
    bad = CompanyFact(statement="Has 9,000 staff.", source_url="https://example.studio")
    briefing, job_id = build_briefing([good, bad], "We run 1,200+ servers.")

    notes = briefing.brief_for(job_id).notes

    assert notes == "- Runs more than 1,200 servers. (source: https://example.studio)"


def test_without_a_verified_fact_the_letter_gets_no_company_notes() -> None:
    briefing, job_id = build_briefing([], "We make racing games.")

    assert briefing.brief_for(job_id).notes == ""


def test_old_cached_research_without_evidence_is_read_again() -> None:
    briefing, job_id = build_briefing([], "We make racing games.")
    service = briefing._research  # noqa: SLF001 - inspecting the fake
    service.research_company(job_id)
    key, research, moment = service._sources.cache.saved[0]  # noqa: SLF001
    service._sources.cache.saved[0] = (  # noqa: SLF001
        key,
        research.model_copy(update={"evidence_version": 0}),
        moment,
    )

    service.research_company(job_id)

    assert len(service._researcher.site_texts) == 2  # noqa: SLF001


NOTES = "COMPANY NOTES\n- Runs more than 1,200 servers. (source: https://example.studio)"
TITLE = "TITLE TO USE IN THE LETTER: Backend Engineer"


def test_a_figure_from_the_sourced_notes_or_the_cv_is_allowed() -> None:
    letter = "Your 1,200 servers matter, and I led a team of 5."

    assert unsourced_figures(letter, f"{NOTES}\nTeam of 5", TITLE) == []


def test_a_figure_only_the_job_ad_offers_is_flagged_as_unsourced() -> None:
    letter = "I like that you serve 4,000 customers."
    context = f"We serve 4,000 customers.\n{TITLE}"

    assert unsourced_figures(letter, NOTES, context) == ["4,000"]


def test_the_date_in_the_owners_own_application_record_is_not_flagged() -> None:
    letter = "I applied for this role on 14 December and remain keen."
    context = "Applied for Backend Engineer at Acme on 14 December 2026."

    assert unsourced_figures(letter, NOTES, context) == []


def test_a_figure_in_the_title_is_not_flagged() -> None:
    letter = "I would be glad to work as a Java 17 specialist."

    title = "TITLE TO USE IN THE LETTER: Java 17 Engineer"

    assert unsourced_figures(letter, NOTES, title) == []
