import html

import httpx

from app.adapters.ats_boards.models import BoardJob
from app.adapters.ats_boards.support import get_json, parse_moment, plain_description

URL = "https://boards-api.greenhouse.io/v1/boards/{slug}/jobs"


class GreenhouseReader:
    name = "greenhouse"

    def __init__(self, client: httpx.Client) -> None:
        self._client = client

    def fetch(self, slug: str) -> list[BoardJob]:
        data = get_json(self._client, URL.format(slug=slug), {"content": "true"})
        postings = data.get("jobs", []) if isinstance(data, dict) else []
        return [self._to_job(posting) for posting in postings]

    @staticmethod
    def _to_job(posting: dict) -> BoardJob:
        # Greenhouse sends the description as escaped HTML.
        content = html.unescape(posting.get("content", ""))
        return BoardJob(
            title=posting["title"],
            url=posting["absolute_url"],
            location=(posting.get("location") or {}).get("name", ""),
            description=plain_description(content),
            posted_at=parse_moment(posting.get("first_published") or posting.get("updated_at")),
        )
