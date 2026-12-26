from datetime import datetime

from app.adapters.ats_boards import BoardJob
from app.adapters.web_search import SearchHit
from app.core.ats_links import find_ats_references
from app.core.errors import AtsBoardError, WebSearchError
from app.modules.watchlist import BoardDiscovery, DiscoveryParts
from fakes import FakeWebSearch
from test_watchlist import InMemoryWatchlist


class StrictBoard:
    def __init__(self, name: str, boards: dict[str, list[BoardJob]]) -> None:
        self.name = name
        self._boards = boards

    def fetch(self, slug: str) -> list[BoardJob]:
        if slug not in self._boards:
            raise AtsBoardError(f"https://{self.name}/{slug}", "404")
        return self._boards[slug]


class InMemoryLog:
    def __init__(self) -> None:
        self.rows: dict[str, bool] = {}

    def was_checked_since(self, name_key: str, since: datetime) -> bool:
        return name_key in self.rows

    def record(self, name_key: str, found: bool, moment: datetime) -> None:
        self.rows[name_key] = found


JOB = BoardJob(title="Engineer", url="https://x/1", location="Sydney")


def discovery(boards: dict, search: FakeWebSearch, log: InMemoryLog | None = None):
    repository = InMemoryWatchlist()
    parts = DiscoveryParts(
        repository, [StrictBoard("greenhouse", boards)], search, log or InMemoryLog()
    )
    return BoardDiscovery(parts), repository


def test_a_board_at_the_guessed_slug_is_watched_without_searching() -> None:
    search = FakeWebSearch([])
    finder, repository = discovery({"acmerobotics": [JOB]}, search)

    report = finder.discover(["Acme Robotics"], 10)

    assert [row.slug for row in repository.rows] == ["acmerobotics"]
    assert search.queries == [] and len(report.found) == 1


def test_a_board_link_in_search_results_is_verified_before_it_is_watched() -> None:
    hits = [SearchHit("Careers", "https://boards.greenhouse.io/acme-robotics-au", "")]
    finder, repository = discovery({"acme-robotics-au": []}, FakeWebSearch(hits))

    finder.discover(["Acme Robotics"], 10)

    assert [row.slug for row in repository.rows] == ["acme-robotics-au"]


def test_a_board_that_does_not_respond_or_belongs_to_someone_else_is_not_watched() -> None:
    hits = [
        SearchHit("Jobs", "https://boards.greenhouse.io/acme-robotics-gone", ""),
        SearchHit("Jobs", "https://boards.greenhouse.io/startup-jobs-list", ""),
    ]
    finder, repository = discovery({"startup-jobs-list": [JOB]}, FakeWebSearch(hits))

    report = finder.discover(["Acme Robotics"], 10)

    assert repository.rows == [] and report.not_found == ["Acme Robotics"]


def test_an_employer_checked_before_is_not_checked_again() -> None:
    search = FakeWebSearch([])
    finder, _ = discovery({}, search)
    finder.discover(["Acme Robotics"], 10)
    searches_made = len(search.queries)

    finder.discover(["Acme Robotics"], 10)

    assert len(search.queries) == searches_made


def test_when_the_search_allowance_is_used_the_rest_wait_for_tomorrow() -> None:
    log = InMemoryLog()
    finder, _ = discovery({}, FakeWebSearch([], failure=WebSearchError("allowance")), log)

    report = finder.discover(["Acme Robotics", "Beta Works"], 10)

    assert report.deferred == ["Acme Robotics", "Beta Works"] and log.rows == {}


def test_only_the_requested_number_of_employers_is_checked_per_run() -> None:
    finder, _ = discovery({}, FakeWebSearch([]))

    report = finder.discover(["One Co", "Two Co", "Three Co"], 2)

    assert report.pending == 3 and len(report.not_found) == 2


def test_board_links_of_every_supported_platform_are_recognised() -> None:
    links = [
        "https://boards.greenhouse.io/acme",
        "https://jobs.lever.co/acme/123",
        "https://jobs.ashbyhq.com/acme",
        "https://careers.smartrecruiters.com/Acme",
        "https://apply.workable.com/acme/",
    ]

    assert [(ref.kind, ref.slug.lower()) for ref in find_ats_references(links)] == [
        ("greenhouse", "acme"),
        ("lever", "acme"),
        ("ashby", "acme"),
        ("smartrecruiters", "acme"),
        ("workable", "acme"),
    ]
