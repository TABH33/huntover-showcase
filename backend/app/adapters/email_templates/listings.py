import re

from app.adapters.email_categories import JobListing
from app.core.job_text import extract_salary

JOB_LINK = re.compile(r"\[?<?https://au\.seek\.com/(?:job|expiredjob)/(?P<job_id>\d+)\S*")
ANY_LINK = re.compile(r"\[?<?https?://\S+")
BLANK_LINE = re.compile(r"\n\s*\n")
FILLER_LINES = frozenset({"logo"})


def split_listings(body: str) -> list[tuple[str, JobListing]]:
    """A SEEK alert lists title, company, location, then the job link, one block per job."""
    listings: dict[str, JobListing] = {}
    previous_end = 0
    for link in JOB_LINK.finditer(body):
        paragraphs = read_paragraphs(body[previous_end : link.start()])
        previous_end = link.end()
        listing = build_listing(paragraphs)
        if listing is not None:
            listings.setdefault(link["job_id"], listing)
    return list(listings.items())


def read_paragraphs(segment: str) -> list[list[str]]:
    paragraphs = []
    for block in BLANK_LINE.split(ANY_LINK.sub("", segment)):
        lines = [line.strip(" |") for line in block.splitlines()]
        kept = [line for line in lines if line and line.lower() not in FILLER_LINES]
        if kept:
            paragraphs.append(kept)
    return paragraphs


def build_listing(paragraphs: list[list[str]]) -> JobListing | None:
    if len(paragraphs) < 2 or len(paragraphs[-2]) < 2:  # noqa: PLR2004
        return None
    title, company = paragraphs[-2][:2]
    details = paragraphs[-1]
    return JobListing(
        title=title, company=company, location=details[0], salary=extract_salary(details[1:])
    )
