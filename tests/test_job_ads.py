from app.adapters.ats_boards import BoardJob
from app.core.errors import AtsBoardError
from app.modules.documents.job_ads import JobAdFinder, is_openable
from app.modules.inbox import JobRecord
from fakes import FakeWebReader

LONG_AD = "Build things with our team. " * 30


class FakeBoard:
    name = "fake"

    def __init__(self, postings: dict[str, list[BoardJob]]) -> None:
        self._postings = postings
        self.asked: list[str] = []

    def fetch(self, slug: str) -> list[BoardJob]:
        self.asked.append(slug)
        return self._postings.get(slug, [])


class BrokenBoard:
    name = "broken"

    def fetch(self, slug: str) -> list[BoardJob]:
        raise AtsBoardError("fake", "down")


def build_job(url: str = "", title: str = "Graduate Engineer", company: str = "Example Co"):
    return JobRecord(
        id=1, title=title, company=company, url=url, source="alert", description="", fit_score=None
    )


def posting(title: str, description: str = LONG_AD) -> BoardJob:
    return BoardJob(title=title, url="https://boards.example/1", description=description)


def test_the_employers_own_link_is_read_for_the_full_ad() -> None:
    web = FakeWebReader(pages={"https://example.co/jobs/1": LONG_AD})
    finder = JobAdFinder(web, [])

    found = finder.find_full_ad(build_job("https://example.co/jobs/1"))

    assert found == LONG_AD


def test_seek_indeed_and_linkedin_links_are_never_opened() -> None:
    web = FakeWebReader()
    finder = JobAdFinder(web, [])
    links = [
        "https://cts.indeed.com/v3/abc",
        "https://www.seek.com.au/job/1",
        "https://www.linkedin.com/jobs/view/1",
    ]

    for link in links:
        finder.find_full_ad(build_job(link))

    assert web.pages_read == []


def test_an_alert_job_gets_its_ad_from_the_companys_ats_board() -> None:
    board = FakeBoard({"exampleco": [posting("Graduate Engineer (2027 Start)")]})
    finder = JobAdFinder(FakeWebReader(), [board])

    found = finder.find_full_ad(build_job("https://cts.indeed.com/v3/abc"))

    assert found == LONG_AD


def test_a_board_posting_for_a_different_role_is_not_used() -> None:
    board = FakeBoard({"exampleco": [posting("Head of Finance")]})
    finder = JobAdFinder(FakeWebReader(), [board])

    assert finder.find_full_ad(build_job()) == ""


def test_a_failing_board_is_skipped_not_fatal() -> None:
    finder = JobAdFinder(FakeWebReader(), [BrokenBoard()])

    assert finder.find_full_ad(build_job()) == ""


def test_only_web_links_are_openable() -> None:
    assert is_openable("https://example.co/jobs/1")
    assert not is_openable("")
    assert not is_openable("mailto:jobs@example.co")
