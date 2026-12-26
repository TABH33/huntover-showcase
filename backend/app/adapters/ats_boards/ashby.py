import httpx

from app.adapters.ats_boards.models import DESCRIPTION_LIMIT, BoardJob
from app.adapters.ats_boards.support import get_json, parse_moment

URL = "https://api.ashbyhq.com/posting-api/job-board/{slug}"


class AshbyReader:
    name = "ashby"

    def __init__(self, client: httpx.Client) -> None:
        self._client = client

    def fetch(self, slug: str) -> list[BoardJob]:
        data = get_json(self._client, URL.format(slug=slug), {"includeCompensation": "true"})
        postings = data.get("jobs", []) if isinstance(data, dict) else []
        return [self._to_job(posting) for posting in postings if posting.get("isListed", True)]

    @staticmethod
    def _to_job(posting: dict) -> BoardJob:
        address = (posting.get("address") or {}).get("postalAddress") or {}
        compensation = posting.get("compensation") or {}
        return BoardJob(
            title=posting["title"],
            url=posting["jobUrl"],
            location=posting.get("location", ""),
            country=address.get("addressCountry", ""),
            remote=bool(posting.get("isRemote")),
            description=(posting.get("descriptionPlain") or "")[:DESCRIPTION_LIMIT],
            salary=compensation.get("scrapeableCompensationSalarySummary") or "",
            posted_at=parse_moment(posting.get("publishedAt")),
        )
