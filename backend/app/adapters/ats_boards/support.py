import time
from datetime import UTC, datetime

import httpx

from app.adapters.ats_boards.models import DESCRIPTION_LIMIT
from app.adapters.mail_text import clean_text, html_to_text
from app.core.errors import AtsBoardError, AtsRateLimitedError

NOT_FOUND = 404
TOO_MANY_REQUESTS = 429
RATE_LIMIT_ATTEMPTS = 3
DEFAULT_PAUSE = 5.0
MINIMUM_PAUSE = 2.0
MAXIMUM_PAUSE = 20.0


def get_json(client: httpx.Client, url: str, params: dict | None = None) -> dict | list | None:
    """None when the board does not exist; an error when the ATS cannot be reached."""
    response = fetch_with_patience(client, url, params)
    if response.status_code == NOT_FOUND:
        return None
    if response.status_code == TOO_MANY_REQUESTS:
        raise AtsRateLimitedError(url, requested_pause(response))
    if response.is_error:
        raise AtsBoardError(url, f"HTTP {response.status_code}")
    return response.json()


def fetch_with_patience(client: httpx.Client, url: str, params: dict | None) -> httpx.Response:
    for attempt in range(1, RATE_LIMIT_ATTEMPTS + 1):
        try:
            response = client.get(url, params=params)
        except httpx.HTTPError as error:
            raise AtsBoardError(url, str(error)) from error
        if response.status_code != TOO_MANY_REQUESTS or attempt == RATE_LIMIT_ATTEMPTS:
            return response
        time.sleep(rate_limit_pause(response))
    raise AssertionError("unreachable")


def requested_pause(response: httpx.Response) -> int:
    asked = response.headers.get("Retry-After", "")
    return int(asked) if asked.isdigit() else 0


def rate_limit_pause(response: httpx.Response) -> float:
    requested = requested_pause(response) or DEFAULT_PAUSE
    return min(max(requested, MINIMUM_PAUSE), MAXIMUM_PAUSE)


def plain_description(markup: str) -> str:
    return clean_text(html_to_text(markup), DESCRIPTION_LIMIT)


def parse_moment(value: str | int | float | None) -> datetime | None:
    if value in (None, ""):
        return None
    if isinstance(value, int | float):
        return datetime.fromtimestamp(value / 1000, UTC)
    try:
        moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)
