import re

from app.adapters.ats_boards import BoardJob

AUSTRALIAN_PLACE = re.compile(
    r"\b(?:australia|au|anz|apac|asia pacific|sydney|melbourne|brisbane|perth|adelaide|canberra"
    r"|hobart|darwin|gold coast|newcastle|nsw)\b",
    re.IGNORECASE,
)
HOME_COUNTRIES = frozenset({"australia", "au"})


def is_australian(job: BoardJob) -> bool:
    """On-site in Australia, or remote with an Australian or Asia-Pacific scope."""
    if job.country.lower() in HOME_COUNTRIES:
        return True
    return AUSTRALIAN_PLACE.search(job.location) is not None
