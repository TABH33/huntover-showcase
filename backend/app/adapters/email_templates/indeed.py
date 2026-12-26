import re

from app.adapters.email_categories import EmailCategory, EmailClassification, JobListing
from app.adapters.mailbox import MailMessage

JOB_LINE = re.compile(r"^.*?:\s*[<\[]?(?P<url>https://cts\.indeed\.com/[^\s>\]]+)")
MINIMUM_LISTING_LINES = 2


def parse_indeed_match(message: MailMessage) -> EmailClassification:
    listing = find_listing(message.body)
    listings = [] if listing is None else [listing]
    return EmailClassification(category=EmailCategory.JOB_ALERT, listings=listings)


def find_listing(body: str) -> JobListing | None:
    lines = body.splitlines()
    for position, line in enumerate(lines):
        link = JOB_LINE.match(line)
        if link:
            block = read_block_above(lines, position)
            if len(block) >= MINIMUM_LISTING_LINES:
                location = block[2] if len(block) > MINIMUM_LISTING_LINES else ""
                return JobListing(
                    title=block[0], company=block[1], location=location, url=link["url"]
                )
    return None


def read_block_above(lines: list[str], position: int) -> list[str]:
    block: list[str] = []
    above = lines[:position]
    while above and not above[-1].strip():
        above.pop()
    for line in reversed(above):
        if not line.strip():
            break
        block.insert(0, line.strip())
    return block
