import httpx

from app.adapters.web_reader import HttpWebReader

HOME = (
    "<html><head><title>Example Studio</title></head><body><main>"
    "<p>We make racing games for everyone. Our team builds worlds, tools and friendly places "
    "for players to meet, race, trade and compete across many platforms every day.</p>"
    "</main></body></html>"
)


def build(routes: dict[str, httpx.Response]) -> HttpWebReader:
    def handler(request: httpx.Request) -> httpx.Response:
        return routes.get(str(request.url), httpx.Response(404))

    return HttpWebReader(httpx.Client(transport=httpx.MockTransport(handler)))


def test_the_site_is_found_by_trying_domains_built_from_the_company_name() -> None:
    reader = build({"https://examplestudio.io/": httpx.Response(200, text=HOME)})

    assert reader.find_site("Example Studio Pty Ltd") == "https://examplestudio.io"


def test_a_page_that_never_mentions_the_company_is_not_its_site() -> None:
    other = "<html><body><p>Domain for sale, nothing to see here at all today.</p></body></html>"
    reader = build({"https://examplestudio.com/": httpx.Response(200, text=other)})

    assert reader.find_site("Example Studio") == ""


def test_site_text_is_extracted_from_the_pages() -> None:
    reader = build({"https://examplestudio.io": httpx.Response(200, text=HOME)})

    assert "racing games" in reader.read_site("https://examplestudio.io")


def test_robots_rules_are_respected() -> None:
    reader = build(
        {
            "https://examplestudio.io/robots.txt": httpx.Response(
                200, text="User-agent: *\nDisallow: /"
            ),
            "https://examplestudio.io/": httpx.Response(200, text=HOME),
        }
    )

    assert reader.find_site("Example Studio") == ""
