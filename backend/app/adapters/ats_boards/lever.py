import httpx

from app.adapters.ats_boards.models import DESCRIPTION_LIMIT, BoardJob
from app.adapters.ats_boards.support import get_json, parse_moment

URL = "https://api.lever.co/v0/postings/{slug}"


class LeverReader:
    name = "lever"

    def __init__(self, client: httpx.Client) -> None:
        self._client = client

    def fetch(self, slug: str) -> list[BoardJob]:
        data = get_json(self._client, URL.format(slug=slug), {"mode": "json"})
        return [self._to_job(posting) for posting in data] if isinstance(data, list) else []

    @staticmethod
    def _to_job(posting: dict) -> BoardJob:
        categories = posting.get("categories") or {}
        salary = posting.get("salaryDescriptionPlain") or ""
        return BoardJob(
            title=posting["text"],
            url=posting["hostedUrl"],
            location=categories.get("location", ""),
            country=posting.get("country", ""),
            remote=posting.get("workplaceType") == "remote",
            description=(posting.get("descriptionPlain") or "")[:DESCRIPTION_LIMIT],
            salary=salary[:120],
            posted_at=parse_moment(posting.get("createdAt")),
        )
