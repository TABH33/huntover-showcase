import httpx

from app.adapters.ats_boards.models import BoardJob
from app.adapters.ats_boards.support import get_json, parse_moment, plain_description

URL = "https://api.smartrecruiters.com/v1/companies/{slug}/postings"
PAGE_SIZE = 100
MAXIMUM_PAGES = 20
HOME_COUNTRY = "au"


class SmartRecruitersReader:
    name = "smartrecruiters"

    def __init__(self, client: httpx.Client) -> None:
        self._client = client

    def fetch(self, slug: str) -> list[BoardJob]:
        jobs: list[BoardJob] = []
        for page in range(MAXIMUM_PAGES):
            data = get_json(
                self._client,
                URL.format(slug=slug),
                {"limit": PAGE_SIZE, "offset": page * PAGE_SIZE},
            )
            postings = data.get("content", []) if isinstance(data, dict) else []
            jobs.extend(self._to_job(slug, posting) for posting in postings)
            if len(postings) < PAGE_SIZE:
                break
        return jobs

    def _to_job(self, slug: str, posting: dict) -> BoardJob:
        place = posting.get("location") or {}
        country = place.get("country", "")
        return BoardJob(
            title=posting["name"],
            url=f"https://jobs.smartrecruiters.com/{slug}/{posting['id']}",
            location=place.get("fullLocation", ""),
            country="Australia" if country == HOME_COUNTRY else country,
            remote=bool(place.get("remote")),
            description=self._read_description(posting) if country == HOME_COUNTRY else "",
            posted_at=parse_moment(posting.get("releasedDate")),
        )

    def _read_description(self, posting: dict) -> str:
        # The list has no ad text; reading it costs one request, so only home-country ads get it.
        detail = get_json(self._client, posting["ref"])
        sections = ((detail or {}).get("jobAd") or {}).get("sections") or {}
        return plain_description(" ".join(part.get("text", "") for part in sections.values()))
