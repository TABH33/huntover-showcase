import httpx

from app.adapters.employer_pages import USER_AGENT, FetchTiming, PoliteFetcher

PAGE = "<html><title>Acme</title><body><p>Hello there.</p></body></html>"


def build(routes: dict[str, str], budget: int = 50):
    requests: list[httpx.Request] = []
    pauses: list[float] = []

    def handle(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        body = routes.get(str(request.url))
        return httpx.Response(404) if body is None else httpx.Response(200, text=body)

    client = httpx.Client(transport=httpx.MockTransport(handle))
    timing = FetchTiming(pause=pauses.append, clock=lambda: 100.0)
    return PoliteFetcher(client, budget, timing), requests, pauses


def test_a_page_is_fetched_with_a_clear_user_agent() -> None:
    fetcher, requests, _ = build({"https://acme.example/": PAGE})

    page = fetcher.fetch("https://acme.example/")

    assert page is not None
    assert all(request.headers["user-agent"] == USER_AGENT for request in requests)
    assert "HuntOver" in USER_AGENT


def test_robots_txt_is_read_first_and_a_disallowed_path_is_not_fetched() -> None:
    robots = "User-agent: *\nDisallow: /careers"
    fetcher, requests, _ = build({"https://acme.example/robots.txt": robots})

    page = fetcher.fetch("https://acme.example/careers")

    assert page is None
    assert [request.url.path for request in requests] == ["/robots.txt"]


def test_requests_to_one_site_are_spaced_at_least_a_second_apart() -> None:
    fetcher, _, pauses = build({"https://acme.example/": PAGE, "https://acme.example/jobs": PAGE})

    fetcher.fetch("https://acme.example/")
    fetcher.fetch("https://acme.example/jobs")

    assert pauses and all(pause == 1.0 for pause in pauses)


def test_a_page_is_fetched_only_once() -> None:
    fetcher, requests, _ = build({"https://acme.example/": PAGE})

    fetcher.fetch("https://acme.example/")
    fetcher.fetch("https://acme.example/")

    assert len(requests) == 2  # robots.txt plus the page


def test_job_platforms_are_never_requested() -> None:
    fetcher, requests, _ = build({})

    for url in (
        "https://www.seek.com.au/job/1",
        "https://www.linkedin.com/jobs/view/1",
        "https://au.indeed.com/viewjob?jk=1",
    ):
        assert fetcher.fetch(url) is None

    assert requests == []


def test_the_request_budget_stops_further_fetching() -> None:
    fetcher, requests, _ = build({"https://acme.example/": PAGE, "https://acme.example/a": PAGE}, 2)

    fetcher.fetch("https://acme.example/")
    second = fetcher.fetch("https://acme.example/a")

    assert second is None
    assert fetcher.exhausted
    assert len(requests) == 2
