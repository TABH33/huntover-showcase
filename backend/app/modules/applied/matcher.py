import re
from difflib import SequenceMatcher
from urllib.parse import urlsplit

from app.core.job_text import company_key, short_title, squash
from app.modules.inbox import JobRecord
from app.modules.tracker import TrackedApplication

SIMILAR_TITLE_RATIO = 0.8
MINIMUM_CONTAINED_LENGTH = 10
MINIMUM_COMPANY_PREFIX = 4
SEEK_JOB_ID = re.compile(r"seek\.com\.au/job/(\d+)")


def is_same_role(job: JobRecord, application: TrackedApplication) -> bool:
    if application.job_id == job.id:
        return True
    if same_listing(job.url, application.url):
        return True
    return is_same_company(job.company, application.company) and has_similar_title(
        job.title, application.title
    )


def is_same_company(first: str, second: str) -> bool:
    first_key, second_key = company_key(first), company_key(second)
    shorter, longer = sorted((first_key, second_key), key=len)
    if len(shorter) < MINIMUM_COMPANY_PREFIX:
        return first_key == second_key and bool(first_key)
    return longer.startswith(shorter)


def has_similar_title(first: str, second: str) -> bool:
    first_title, second_title = squash(short_title(first)), squash(short_title(second))
    shorter, longer = sorted((first_title, second_title), key=len)
    if shorter == longer:
        return True
    if len(shorter) >= MINIMUM_CONTAINED_LENGTH and shorter in longer:
        return True
    return SequenceMatcher(None, first_title, second_title).ratio() >= SIMILAR_TITLE_RATIO


def same_listing(first_url: str, second_url: str) -> bool:
    first, second = listing_id(first_url), listing_id(second_url)
    return bool(first) and first == second


def listing_id(url: str) -> str:
    seek = SEEK_JOB_ID.search(url)
    if seek:
        return seek.group(1)
    parts = urlsplit(url)
    return f"{parts.netloc}{parts.path}".rstrip("/") if parts.path.strip("/") else ""
