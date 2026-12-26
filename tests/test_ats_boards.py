import httpx
import pytest

from app.adapters.ats_boards import build_board_readers
from app.core.errors import AtsBoardError, AtsRateLimitedError

GREENHOUSE = {
    "jobs": [
        {
            "title": "Backend Engineer",
            "absolute_url": "https://boards.example/acme/1",
            "location": {"name": "Sydney, Australia"},
            "content": "&lt;p&gt;Build &lt;b&gt;APIs&lt;/b&gt;&lt;/p&gt;",
            "first_published": "2026-12-01T10:00:00-05:00",
        }
    ]
}
LEVER = [
    {
        "text": "Game Programmer",
        "hostedUrl": "https://jobs.example/lever/9",
        "categories": {"location": "Melbourne"},
        "country": "AU",
        "workplaceType": "remote",
        "descriptionPlain": "Write C++",
        "createdAt": 1766000000000,
    }
]
ASHBY = {
    "jobs": [
        {
            "title": "Platform Engineer",
            "jobUrl": "https://jobs.example/ashby/3",
            "location": "AU - Sydney",
            "isRemote": True,
            "address": {"postalAddress": {"addressCountry": "Australia"}},
            "descriptionPlain": "Run platforms",
            "compensation": {"scrapeableCompensationSalarySummary": "$150K - $180K"},
            "publishedAt": "2026-12-21T09:30:18.693+00:00",
        },
        {"title": "Hidden", "jobUrl": "x", "isListed": False},
    ]
}
SMART_LIST = {
    "content": [
        {
            "id": "77",
            "name": "Designer",
            "ref": "https://api.example/postings/77",
            "location": {
                "fullLocation": "Sydney, NSW, Australia",
                "country": "au",
                "remote": False,
            },
            "releasedDate": "2026-12-18T13:26:33.569Z",
        },
        {
            "id": "78",
            "name": "Sales",
            "ref": "https://api.example/postings/78",
            "location": {"fullLocation": "Paris, France", "country": "fr"},
        },
    ]
}
SMART_DETAIL = {"jobAd": {"sections": {"jobDescription": {"text": "<p>Make <i>things</i></p>"}}}}
WORKABLE = {
    "jobs": [
        {
            "title": "Account Manager",
            "url": "https://apply.example/j/1",
            "city": "Sydney",
            "state": "NSW",
            "country": "Australia",
            "telecommuting": False,
            "description": "<p>Sell things</p>",
            "published_on": "2026-06-16",
        }
    ]
}


def handler(request: httpx.Request) -> httpx.Response:
    url = str(request.url)
    routes = {
        "boards-api.greenhouse.io/v1/boards/acme/jobs": GREENHOUSE,
        "api.lever.co/v0/postings/acme": LEVER,
        "api.ashbyhq.com/posting-api/job-board/acme": ASHBY,
        "api.smartrecruiters.com/v1/companies/acme/postings": SMART_LIST,
        "api.example/postings/77": SMART_DETAIL,
        "apply.workable.com/api/v1/widget/accounts/acme": WORKABLE,
    }
    for fragment, body in routes.items():
        if fragment in url:
            return httpx.Response(200, json=body)
    return httpx.Response(404)


@pytest.fixture
def readers() -> dict[str, object]:
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return {reader.name: reader for reader in build_board_readers(client)}


def test_greenhouse_reads_title_place_text_and_date(readers) -> None:
    job = readers["greenhouse"].fetch("acme")[0]

    assert (job.title, job.location, job.description) == (
        "Backend Engineer",
        "Sydney, Australia",
        "Build APIs",
    )
    assert job.posted_at.year == 2026


def test_lever_reads_remote_country_and_date(readers) -> None:
    job = readers["lever"].fetch("acme")[0]

    assert (job.country, job.remote, job.description) == ("AU", True, "Write C++")
    assert job.posted_at is not None


def test_ashby_skips_unlisted_postings_and_reads_pay(readers) -> None:
    jobs = readers["ashby"].fetch("acme")

    assert [job.title for job in jobs] == ["Platform Engineer"]
    assert (jobs[0].country, jobs[0].salary) == ("Australia", "$150K - $180K")


def test_smartrecruiters_reads_the_ad_text_only_for_home_country_postings(readers) -> None:
    designer, sales = readers["smartrecruiters"].fetch("acme")

    assert designer.description == "Make things"
    assert (designer.country, designer.url) == (
        "Australia",
        "https://jobs.smartrecruiters.com/acme/77",
    )
    assert sales.description == ""


def test_workable_joins_city_and_state(readers) -> None:
    assert readers["workable"].fetch("acme")[0].location == "Sydney, NSW"


def test_an_unknown_board_is_empty_not_an_error(readers) -> None:
    assert all(reader.fetch("nobody") == [] for reader in readers.values())


def test_an_unreachable_ats_is_an_error() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down")

    client = httpx.Client(transport=httpx.MockTransport(refuse))

    with pytest.raises(AtsBoardError):
        build_board_readers(client)[0].fetch("acme")


def test_a_rate_limited_board_is_retried_after_a_pause(monkeypatch) -> None:
    pauses: list[float] = []
    monkeypatch.setattr("app.adapters.ats_boards.support.time.sleep", pauses.append)
    attempts = {"count": 0}

    def limited_once(request: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        if attempts["count"] == 1:
            return httpx.Response(429, headers={"Retry-After": "3"})
        return httpx.Response(200, json=WORKABLE)

    client = httpx.Client(transport=httpx.MockTransport(limited_once))
    workable = next(r for r in build_board_readers(client) if r.name == "workable")

    assert len(workable.fetch("acme")) == 1
    assert pauses == [3.0]


def test_a_board_that_stays_rate_limited_reports_when_to_come_back(monkeypatch) -> None:
    monkeypatch.setattr("app.adapters.ats_boards.support.time.sleep", lambda _: None)
    client = httpx.Client(
        transport=httpx.MockTransport(lambda _: httpx.Response(429, headers={"Retry-After": "900"}))
    )
    workable = next(r for r in build_board_readers(client) if r.name == "workable")

    with pytest.raises(AtsRateLimitedError) as raised:
        workable.fetch("acme")

    assert raised.value.retry_after_seconds == 900
