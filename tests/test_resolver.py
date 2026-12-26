from datetime import UTC, datetime, timedelta

import pytest

from app.adapters.ats_boards import BoardJob
from app.adapters.employer_pages import parse_page
from app.adapters.rendered_pages import NoPageFetcher
from app.adapters.web_search import NoWebSearch, SearchHit
from app.core.errors import WebSearchError
from app.modules.inbox import InboxService, NewJob
from app.modules.resolver import ResolverRules, ResolverService, ResolverSources
from app.modules.resolver.pages import (
    find_apply_email,
    find_ats,
    find_careers_links,
    is_portal_only,
)
from fakes import FakeAtsBoard, FakePageFetcher, FakeWebSearch, InMemoryJobRepository

LONG_AD = "Build reliable software with a friendly team. " * 20
HOME = (
    "<html><title>Acme Robotics</title><body><p>Acme Robotics builds robots.</p>"
    '<a href="/careers">Careers</a></body></html>'
)


def page(body: str, url: str = "https://acmerobotics.com.au/careers"):
    return parse_page(url, f"<html><title>Acme Robotics</title><body>{body}</body></html>")


def test_careers_links_are_found_on_the_same_site_only() -> None:
    home = parse_page(
        "https://acmerobotics.com.au/",
        '<a href="/careers">Careers</a><a href="https://other.example/jobs">Jobs</a>',
    )

    assert find_careers_links(home) == ["https://acmerobotics.com.au/careers"]


@pytest.mark.parametrize(
    ("link", "kind", "slug"),
    [
        ("https://boards.greenhouse.io/acme", "greenhouse", "acme"),
        ("https://job-boards.greenhouse.io/acme", "greenhouse", "acme"),
        ("https://jobs.lever.co/acme-robotics", "lever", "acme-robotics"),
        ("https://jobs.ashbyhq.com/acme", "ashby", "acme"),
        ("https://careers.smartrecruiters.com/AcmeRobotics", "smartrecruiters", "AcmeRobotics"),
        ("https://apply.workable.com/acme", "workable", "acme"),
    ],
)
def test_an_applicant_tracking_link_is_recognised(link: str, kind: str, slug: str) -> None:
    careers = page(f'<a href="{link}">Open roles</a>')

    found = find_ats([careers])

    assert (found.kind, found.slug) == (kind, slug)


def test_a_generic_careers_address_on_the_company_domain_is_accepted() -> None:
    careers = page('<a href="mailto:careers@acmerobotics.com.au">Email us</a>')

    found = find_apply_email([careers], "https://acmerobotics.com.au/")

    assert (found.address, found.source_url) == (
        "careers@acmerobotics.com.au",
        "https://acmerobotics.com.au/careers",
    )


def test_an_address_given_for_applications_is_accepted() -> None:
    careers = page(
        "<p>Please send your CV and cover letter to sam.lee@acmerobotics.com.au today.</p>"
    )

    found = find_apply_email([careers], "https://acmerobotics.com.au/")

    assert found.address == "sam.lee@acmerobotics.com.au"


def test_a_staff_address_without_application_wording_is_never_taken() -> None:
    team = page("<p>Our founder is reachable at sam.lee@acmerobotics.com.au for press.</p>")

    assert find_apply_email([team], "https://acmerobotics.com.au/") is None


def test_a_general_hr_inbox_for_enquiries_is_not_an_application_address() -> None:
    about = page(
        "<p>For more information, feel free to reach out to our People team by emailing "
        'hr@acmerobotics.com.au.</p><a href="mailto:hr@acmerobotics.com.au">email</a>'
    )

    assert find_apply_email([about], "https://acmerobotics.com.au/") is None


def test_the_sentence_around_an_accepted_address_is_kept_as_evidence() -> None:
    careers = page("<p>Interested? Email your resume to talent@acmerobotics.com.au by Friday.</p>")

    found = find_apply_email([careers], "https://acmerobotics.com.au/")

    assert "Email your resume to talent@acmerobotics.com.au by Friday" in found.context


def test_a_page_that_says_no_role_is_open_marks_the_address_as_speculative() -> None:
    careers = page(
        "<p>We hire in bursts, and nothing is open today. If you think you should be working "
        "here anyway, send a CV and a few lines to careers@acmerobotics.com.au.</p>"
    )

    found = find_apply_email([careers], "https://acmerobotics.com.au/")

    assert found.speculative


def test_a_page_with_open_roles_is_not_speculative() -> None:
    careers = page("<p>See our open roles. Send your CV to careers@acmerobotics.com.au.</p>")

    assert not find_apply_email([careers], "https://acmerobotics.com.au/").speculative


def test_no_reply_and_foreign_domain_addresses_are_never_taken() -> None:
    careers = page(
        '<a href="mailto:noreply@acmerobotics.com.au">a</a>'
        '<a href="mailto:jobs@other.example">b</a>'
        '<a href="mailto:careers@gmail.com">c</a>'
    )

    assert find_apply_email([careers], "https://acmerobotics.com.au/") is None


@pytest.mark.parametrize(
    "sentence",
    [
        "Applications are accepted only via our online portal.",
        "Please apply through our careers page.",
        "We do not accept unsolicited applications.",
        "No unsolicited agency CVs please.",
    ],
)
def test_portal_only_wording_is_detected(sentence: str) -> None:
    assert is_portal_only([page(f"<p>{sentence}</p>")])


def build_resolver(
    pages: dict[str, str],
    boards: list[FakeAtsBoard] | None = None,
    **extras,
):
    inbox = InboxService(InMemoryJobRepository())
    fetcher = FakePageFetcher(pages)
    sources = ResolverSources(
        fetcher=fetcher,
        boards=boards or [],
        inbox=inbox,
        search=extras.get("search", NoWebSearch()),
        rendered=extras.get("rendered", NoPageFetcher()),
    )
    return ResolverService(sources, ResolverRules()), inbox, fetcher


def add_stub(inbox: InboxService, title: str = "Graduate Engineer", company: str = "Acme Robotics"):
    return inbox.add_job(NewJob(title=title, company=company, description="Short"))


def test_a_full_ad_from_the_employers_ats_replaces_the_stub_ad() -> None:
    careers = '<a href="https://boards.greenhouse.io/acmerobotics">Open roles</a>'
    board = FakeAtsBoard(
        "greenhouse",
        {
            "acmerobotics": [
                BoardJob(title="Graduate Engineer", url="https://x.example/1", description=LONG_AD)
            ]
        },
    )
    resolver, inbox, _ = build_resolver(
        {
            "https://acmerobotics.com/": HOME,
            "https://acmerobotics.com/careers": f"<html><body>{careers}</body></html>",
            "https://acmerobotics.com/robots.txt": "",
        },
        [board],
    )
    job = add_stub(inbox)

    resolution = resolver.resolve(job)

    saved = inbox.get_job(job.id)
    assert resolution.status == "full_ad"
    assert saved.description == LONG_AD
    assert not saved.thin_ad


def test_a_published_application_email_is_stored_with_its_source() -> None:
    careers = (
        '<html><body><a href="mailto:careers@acmerobotics.com">Apply by email</a></body></html>'
    )
    resolver, inbox, _ = build_resolver(
        {"https://acmerobotics.com/": HOME, "https://acmerobotics.com/careers": careers}
    )
    job = add_stub(inbox)

    resolver.resolve(job)

    saved = inbox.get_job(job.id)
    assert saved.apply_email == "careers@acmerobotics.com"
    assert saved.apply_email_source == "https://acmerobotics.com/careers"
    assert saved.resolver_status == "apply_email"


def test_a_job_page_linked_from_the_careers_page_gives_the_full_ad() -> None:
    careers = (
        '<html><body><a href="/careers/junior-developer">Junior Developer</a>'
        '<a href="https://other.example/junior-developer">Junior Developer</a></body></html>'
    )
    job_page = (
        "<html><title>Junior Developer</title><body><p>Junior Developer. "
        f"{LONG_AD}</p></body></html>"
    )
    resolver, inbox, fetcher = build_resolver(
        {
            "https://acmerobotics.com/": HOME,
            "https://acmerobotics.com/careers": careers,
            "https://acmerobotics.com/careers/junior-developer": job_page,
        }
    )
    job = add_stub(inbox, title="Junior Developer")

    resolution = resolver.resolve(job)

    assert resolution.status == "full_ad"
    assert "Build reliable software" in inbox.get_job(job.id).description
    assert "https://other.example/junior-developer" not in fetcher.asked


ACME_DOTIO_HOME = (
    "<html><title>Acme Robotics</title><body>Acme Robotics builds robots.</body></html>"
)


def test_the_official_site_comes_from_search_when_the_domain_is_not_the_company_name() -> None:
    search = FakeWebSearch(
        [
            SearchHit("Acme Robotics jobs", "https://www.glassdoor.com/acme", ""),
            SearchHit("Acme Robotics - Home", "https://www.acme-robotics.io/about", ""),
        ]
    )
    resolver, inbox, fetcher = build_resolver(
        {"https://www.acme-robotics.io/": ACME_DOTIO_HOME}, search=search
    )
    job = add_stub(inbox)

    resolution = resolver.resolve(job)

    assert resolution.status != "no_site"
    assert not any("glassdoor" in asked for asked in fetcher.asked)


def test_a_search_hit_that_does_not_name_the_company_on_its_page_is_rejected() -> None:
    search = FakeWebSearch([SearchHit("Acme Robotics", "https://unrelated.example/", "")])
    resolver, inbox, _ = build_resolver(
        {"https://unrelated.example/": "<html><title>Shoes</title><body>Shoes.</body></html>"},
        search=search,
    )

    assert resolver.resolve(add_stub(inbox)).status == "no_site"


def test_an_aggregator_that_only_mentions_the_company_is_not_its_site() -> None:
    url = "https://aitraining.jobs/countries/australia/acme-robotics"
    search = FakeWebSearch([SearchHit("Acme Robotics Jobs Australia | AITraining.jobs", url, "")])
    page_text = "<html><title>Acme Robotics jobs</title><body>Acme Robotics roles.</body></html>"
    resolver, inbox, fetcher = build_resolver(
        {"https://aitraining.jobs/": page_text}, search=search
    )

    assert resolver.resolve(add_stub(inbox)).status == "no_site"
    assert "https://aitraining.jobs/" not in fetcher.asked


def test_a_failing_search_falls_back_to_guessing_the_domain() -> None:
    search = FakeWebSearch([], failure=WebSearchError("quota used"))
    resolver, inbox, _ = build_resolver({"https://acmerobotics.com/": HOME}, search=search)

    assert resolver.resolve(add_stub(inbox)).status != "no_site"


ROLE_AD = (
    f"<html><title>Junior Developer - Acme Robotics</title><body><p>{LONG_AD}</p></body></html>"
)


def test_a_job_page_found_by_searching_role_and_company_gives_the_full_ad() -> None:
    search = FakeWebSearch(
        [
            SearchHit("Junior Developer", "https://www.seek.com.au/job/1", ""),
            SearchHit("Junior Developer", "https://acmerobotics.com/jobs/junior-dev", ""),
        ]
    )
    resolver, inbox, fetcher = build_resolver(
        {
            "https://acmerobotics.com/": HOME,
            "https://acmerobotics.com/jobs/junior-dev": ROLE_AD,
        },
        search=search,
    )
    job = add_stub(inbox, title="Junior Developer")

    resolution = resolver.resolve(job)

    assert resolution.status == "full_ad"
    assert not any("seek" in asked for asked in fetcher.asked)


def test_a_job_page_on_a_known_ats_is_accepted_when_the_company_has_no_site() -> None:
    url = "https://acmerobotics.wd3.myworkdayjobs.com/en/job/junior-developer"
    search = FakeWebSearch([SearchHit("Junior Developer", url, "")])
    resolver, inbox, _ = build_resolver({url: ROLE_AD}, search=search)
    job = add_stub(inbox, title="Junior Developer")

    assert resolver.resolve(job).status == "full_ad"


def test_a_hit_on_an_unrelated_domain_is_not_used() -> None:
    url = "https://random-board.example/junior-developer"
    search = FakeWebSearch([SearchHit("Junior Developer", url, "")])
    resolver, inbox, fetcher = build_resolver({url: ROLE_AD}, search=search)

    assert resolver.resolve(add_stub(inbox, title="Junior Developer")).status == "no_site"
    assert url not in fetcher.asked


def test_a_javascript_careers_page_is_read_in_the_browser_when_no_listings_show() -> None:
    static_careers = "<html><body><div id='root'></div></body></html>"
    rendered_careers = (
        '<html><body><a href="/careers/junior-developer">Junior Developer</a></body></html>'
    )
    job_url = "https://acmerobotics.com/careers/junior-developer"
    resolver, inbox, _ = build_resolver(
        {"https://acmerobotics.com/": HOME, "https://acmerobotics.com/careers": static_careers},
        rendered=RenderedStub(
            {"https://acmerobotics.com/careers": rendered_careers, job_url: ROLE_AD}
        ),
    )
    job = add_stub(inbox, title="Junior Developer")

    assert resolver.resolve(job).status == "full_ad"


def test_the_browser_is_not_used_when_the_static_page_already_lists_the_role() -> None:
    careers = '<html><body><a href="/careers/junior-developer">Junior Developer</a></body></html>'
    rendered = RenderedStub({})
    resolver, inbox, _ = build_resolver(
        {"https://acmerobotics.com/": HOME, "https://acmerobotics.com/careers": careers},
        rendered=rendered,
    )

    resolver.resolve(add_stub(inbox, title="Junior Developer"))

    assert rendered.asked == []


def test_portal_only_companies_never_get_an_email_address() -> None:
    careers = (
        "<html><body><p>Apply via our online portal only. No unsolicited applications.</p>"
        '<a href="mailto:careers@acmerobotics.com">Email</a></body></html>'
    )
    resolver, inbox, _ = build_resolver(
        {"https://acmerobotics.com/": HOME, "https://acmerobotics.com/careers": careers}
    )
    job = add_stub(inbox)

    resolver.resolve(job)

    saved = inbox.get_job(job.id)
    assert (saved.portal_only, saved.apply_email, saved.resolver_status) == (
        True,
        "",
        "portal_only",
    )


def test_a_site_that_does_not_name_the_company_is_not_accepted() -> None:
    other = "<html><title>Totally Different</title><body>Gardening supplies.</body></html>"
    resolver, inbox, _ = build_resolver({"https://acmerobotics.com/": other})
    job = add_stub(inbox)

    resolution = resolver.resolve(job)

    assert resolution.status == "no_site"


def test_seek_and_other_boards_are_never_asked_for() -> None:
    resolver, inbox, fetcher = build_resolver({})
    job = add_stub(inbox)

    resolver.resolve(job)

    assert not any("seek" in address or "linkedin" in address for address in fetcher.asked)


def test_jobs_are_picked_highest_score_first_and_only_stub_ads_not_recently_checked() -> None:
    resolver, inbox, _ = build_resolver({})
    low = add_stub(inbox, "Analyst", "Low Co")
    high = add_stub(inbox, "Engineer", "High Co")
    full = inbox.add_job(NewJob(title="Dev", company="Full Co", description=LONG_AD))
    inbox_repo = inbox._repository  # noqa: SLF001
    inbox_repo._jobs[low.id] = low.model_copy(update={"fit_score": 60})
    inbox_repo._jobs[high.id] = high.model_copy(update={"fit_score": 80})
    jobs = inbox.list_jobs()

    chosen = resolver.select_jobs(jobs, datetime.now(UTC))

    assert [job.id for job in chosen] == [high.id, low.id]
    assert full.id not in [job.id for job in chosen]


def test_a_job_checked_inside_the_recheck_window_is_skipped() -> None:
    resolver, inbox, _ = build_resolver({})
    job = add_stub(inbox)
    now = datetime.now(UTC)
    checked = job.model_copy(update={"resolver_checked_at": now - timedelta(days=2)})

    assert resolver.select_jobs([checked], now) == []


class RenderedStub(FakePageFetcher):
    """A page fetcher standing in for the browser."""
