import httpx

from app.adapters.ats_boards.models import BoardJob
from app.adapters.ats_boards.support import get_json, parse_moment, plain_description

URL = "https://apply.workable.com/api/v1/widget/accounts/{slug}"


class WorkableReader:
    name = "workable"

    def __init__(self, client: httpx.Client) -> None:
        self._client = client

    def fetch(self, slug: str) -> list[BoardJob]:
        data = get_json(self._client, URL.format(slug=slug), {"details": "true"})
        postings = data.get("jobs", []) if isinstance(data, dict) else []
        return [self._to_job(posting) for posting in postings]

    @staticmethod
    def _to_job(posting: dict) -> BoardJob:
        place = ", ".join(part for part in (posting.get("city"), posting.get("state")) if part)
        return BoardJob(
            title=posting["title"],
            url=posting["url"],
            location=place or posting.get("country", ""),
            country=posting.get("country", ""),
            remote=bool(posting.get("telecommuting")),
            description=plain_description(posting.get("description", "")),
            posted_at=parse_moment(posting.get("published_on")),
        )
