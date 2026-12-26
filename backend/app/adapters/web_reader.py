import re
from typing import Protocol
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import httpx
import trafilatura

from app.core.company_facts import SitePage
from app.core.job_text import company_key, squash

USER_AGENT = "HuntOver/0.2 (personal job-search assistant)"
TOP_LEVEL_DOMAINS = (".com", ".com.au", ".io", ".ai", ".co", ".net")
ABOUT_PATHS = ("", "/about", "/about-us", "/company")
PAGE_LIMIT = 3000
TEXT_LIMIT = 7000
OK = 200
TITLE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)


class WebReader(Protocol):
    def find_site(self, company: str) -> str:
        """Home page address of the company, or an empty string when none is found."""
        ...

    def read_site(self, site: str) -> str: ...

    def read_pages(self, site: str) -> list[SitePage]:
        """The about-type pages of a site that could be read, each with its own address."""
        ...

    def read_page(self, url: str) -> str:
        """Main text of one page; empty when robots.txt or the server refuses."""
        ...


class HttpWebReader:
    def __init__(self, client: httpx.Client) -> None:
        self._client = client

    def find_site(self, company: str) -> str:
        key = company_key(company)
        for ending in TOP_LEVEL_DOMAINS if key else ():
            site = f"https://{key}{ending}"
            html = self._fetch_html(site + "/")
            if key in squash(f"{read_title(html)} {extract_text(html)}"):
                return site
        return ""

    def read_site(self, site: str) -> str:
        return "\n\n".join(page.text for page in self.read_pages(site))[:TEXT_LIMIT]

    def read_pages(self, site: str) -> list[SitePage]:
        pages = [
            SitePage(site + path, extract_text(self._fetch_html(site + path)))
            for path in ABOUT_PATHS
        ]
        return [page for page in pages if page.text]

    def read_page(self, url: str) -> str:
        return extract_text(self._fetch_html(url))

    def _fetch_html(self, url: str) -> str:
        if not self._allowed(url):
            return ""
        try:
            response = self._client.get(url, headers={"User-Agent": USER_AGENT})
        except httpx.HTTPError:
            return ""
        return response.text if response.status_code == OK else ""

    def _allowed(self, url: str) -> bool:
        parts = urlparse(url)
        rules = RobotFileParser()
        try:
            response = self._client.get(
                f"{parts.scheme}://{parts.netloc}/robots.txt", headers={"User-Agent": USER_AGENT}
            )
        except httpx.HTTPError:
            return False
        if response.status_code == OK:
            rules.parse(response.text.splitlines())
            return rules.can_fetch(USER_AGENT, url)
        return True


def extract_text(html: str) -> str:
    return (trafilatura.extract(html) or "")[:PAGE_LIMIT] if html else ""


def read_title(html: str) -> str:
    found = TITLE.search(html)
    return found.group(1) if found else ""
