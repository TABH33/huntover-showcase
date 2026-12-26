from datetime import timedelta

import httpx
import pytest
from fastapi.testclient import TestClient

from app.adapters.ats_boards import BoardJob, build_board_readers
from app.api.dependencies import provide_board_readers
from app.core.errors import AtsBoardError, AtsNotDetectedError, AtsRateLimitedError
from app.main import app
from app.modules.inbox import InboxService
from app.modules.watchlist import WatchedCompanyRecord, WatchlistService
from app.modules.watchlist.australia import is_australian
from app.modules.watchlist.detection import slug_candidates
from fakes import InMemoryJobRepository


class FakeBoard:
    def __init__(self, name: str, boards: dict[str, list[BoardJob]]) -> None:
        self.name = name
        self.boards = boards
        self.down = False
        self.limited = False
        self.fetches = 0

    def fetch(self, slug: str) -> list[BoardJob]:
        self.fetches += 1
        if self.limited:
            raise AtsRateLimitedError("https://x", 0)
        if self.down:
            raise AtsBoardError("https://x", "down")
        return self.boards.get(slug, [])


class InMemoryWatchlist:
    def __init__(self) -> None:
        self.rows = []

    def add(self, name, board):
        row = WatchedCompanyRecord(
            id=len(self.rows) + 1,
            name=name,
            ats=board.ats,
            slug=board.slug,
            last_fetched_at=None,
            last_job_count=0,
        )
        self.rows.append(row)
        return row

    def find_by_name(self, name):
        return next((row for row in self.rows if row.name.lower() == name.lower()), None)

    def list_all(self):
        return list(self.rows)

    def remove(self, company_id):
        before = len(self.rows)
        self.rows = [row for row in self.rows if row.id != company_id]
        return len(self.rows) < before

    def record_fetch(self, company_id, moment, job_count):
        row = next(row for row in self.rows if row.id == company_id)
        row.last_fetched_at, row.last_job_count = moment, job_count
        row.retry_after = None

    def defer_fetch(self, company_id, until):
        next(row for row in self.rows if row.id == company_id).retry_after = until


def posting(title: str, location: str = "Sydney, Australia", **fields) -> BoardJob:
    return BoardJob(title=title, url=f"https://jobs.example/{title}", location=location, **fields)


def build(boards: dict[str, list[BoardJob]]) -> tuple[WatchlistService, InboxService]:
    inbox = InboxService(InMemoryJobRepository())
    readers = [FakeBoard("lever", {}), FakeBoard("ashby", boards)]
    return WatchlistService(InMemoryWatchlist(), readers, inbox), inbox


def test_slugs_are_guessed_from_the_company_name() -> None:
    assert slug_candidates("Leonardo.ai")[0] == "leonardo"
    assert slug_candidates("Employment Hero")[:2] == ["employmenthero", "employment-hero"]


def test_a_company_is_kept_only_when_a_board_is_found() -> None:
    service, _ = build({"acme": [posting("Dev")]})

    report = service.seed(["Acme", "Nobody Inc"])

    assert (report.watching, report.dropped) == (["Acme"], ["Nobody Inc"])
    assert [(row.name, row.ats) for row in service.list_companies()] == [("Acme", "ashby")]


def test_watching_an_unknown_company_is_an_error() -> None:
    service, _ = build({})

    with pytest.raises(AtsNotDetectedError):
        service.watch("Nobody")


@pytest.mark.parametrize(
    ("location", "country", "expected"),
    [
        ("AU - Sydney", "", True),
        ("Remote - APAC", "", True),
        ("Remote - US", "", False),
        ("Paris, France", "", False),
        ("", "Australia", True),
        ("London", "", False),
    ],
)
def test_only_australian_or_asia_pacific_remote_jobs_are_kept(
    location: str, country: str, expected: bool
) -> None:
    assert is_australian(posting("Dev", location, country=country)) is expected


def test_fetching_adds_australian_jobs_with_their_details() -> None:
    board = [
        posting("Backend Dev", salary="$150K", description="Build APIs"),
        posting("US Dev", "New York, USA"),
    ]
    service, inbox = build({"acme": board})
    service.watch("Acme")

    report = service.fetch_all()

    assert (report.postings, report.australian, report.added) == (2, 1, 1)
    job = inbox.list_jobs()[0]
    assert (job.source, job.salary, job.company) == ("ashby:acme", "$150K", "Acme")


def test_fetching_twice_does_not_duplicate_jobs() -> None:
    service, inbox = build({"acme": [posting("Dev")]})
    service.watch("Acme")

    service.fetch_all()
    second = service.fetch_all()

    assert second.added == 0
    assert len(inbox.list_jobs()) == 1


def test_training_programs_on_a_board_are_skipped() -> None:
    service, inbox = build({"acme": [posting("Start your Tech Career - Junior")]})
    service.watch("Acme")

    report = service.fetch_all()

    assert (report.added, report.skipped_training_programs) == (0, 1)
    assert inbox.list_jobs(include_excluded=True) == []


def test_jobs_that_left_the_board_are_hidden_as_expired() -> None:
    boards = {"acme": [posting("Dev"), posting("Tester")]}
    service, inbox = build(boards)
    service.watch("Acme")
    service.fetch_all()

    boards["acme"] = [posting("Dev")]
    report = service.fetch_all()

    assert report.expired == 1
    assert [job.title for job in inbox.list_jobs()] == ["Dev"]


def test_an_unreachable_board_is_reported_and_others_continue() -> None:
    reachable, unreachable = FakeBoard("lever", {"acme": [posting("Dev")]}), FakeBoard("ashby", {})
    unreachable.boards = {"other": [posting("X")]}
    inbox = InboxService(InMemoryJobRepository())
    service = WatchlistService(InMemoryWatchlist(), [reachable, unreachable], inbox)
    service.watch("Acme")
    service.watch("Other")
    unreachable.down = True

    report = service.fetch_all()

    assert report.companies == 1
    assert len(report.problems) == 1


def test_the_watchlist_api_detects_lists_and_removes(client: TestClient) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if "job-board/acme" in str(request.url):
            return httpx.Response(200, json={"jobs": [{"title": "Dev", "jobUrl": "u"}]})
        return httpx.Response(404)

    readers = build_board_readers(httpx.Client(transport=httpx.MockTransport(handler)))
    app.dependency_overrides[provide_board_readers] = lambda: readers

    created = client.post("/watchlist", json={"name": "Acme"})
    missing = client.post("/watchlist", json={"name": "Nobody"})

    assert (created.status_code, created.json()["ats"]) == (201, "ashby")
    assert missing.status_code == 404
    assert client.delete(f"/watchlist/{created.json()['id']}").status_code == 204
    assert client.get("/watchlist").json() == []


def test_a_rate_limited_board_is_left_alone_until_its_back_off_has_passed() -> None:
    inbox = InboxService(InMemoryJobRepository())
    board = FakeBoard("workable", {"acme": [posting("Dev")]})
    service = WatchlistService(InMemoryWatchlist(), [board], inbox)
    service.watch("Acme")
    board.limited = True
    first = service.fetch_all()
    board.limited = False
    fetches_after_first_try = board.fetches

    second = service.fetch_all()

    assert (first.deferred, second.deferred) == (["Acme"], ["Acme"])
    assert board.fetches == fetches_after_first_try


def test_a_deferred_board_is_read_again_once_the_back_off_is_over() -> None:
    inbox = InboxService(InMemoryJobRepository())
    board = FakeBoard("workable", {"acme": [posting("Dev")]})
    watchlist = InMemoryWatchlist()
    service = WatchlistService(watchlist, [board], inbox)
    service.watch("Acme")
    board.limited = True
    service.fetch_all()
    board.limited = False
    watchlist.rows[0].retry_after -= timedelta(days=3)

    report = service.fetch_all()

    assert (report.deferred, report.added) == ([], 1)
