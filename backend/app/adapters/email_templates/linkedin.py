import re

from app.adapters.email_categories import EmailCategory, EmailClassification, JobListing
from app.adapters.mailbox import MailMessage

JOB_LINK = re.compile(r"\[?<?https://www\.linkedin\.com/comm/jobs/view/(?P<job_id>\d+)\S*")
ANY_LINK = re.compile(r"\[?<?https?://\S+")
BLANK_LINE = re.compile(r"\n\s*\n")
ALERT_PREFIX = "jobalerts"
SOCIAL_ADDRESSES = frozenset(
    {
        "messages-noreply@linkedin.com",
        "invitations@linkedin.com",
        "notifications-noreply@linkedin.com",
    }
)
MINIMUM_LISTING_LINES = 2


def parse_linkedin(message: MailMessage) -> EmailClassification | None:
    if message.sender.startswith(ALERT_PREFIX):
        return EmailClassification(
            category=EmailCategory.JOB_ALERT, listings=find_listings(message.body)
        )
    if message.sender in SOCIAL_ADDRESSES:
        return EmailClassification(category=EmailCategory.OTHER)
    return None


def find_listings(body: str) -> list[JobListing]:
    listings = []
    previous_end = 0
    for link in JOB_LINK.finditer(body):
        block = body[previous_end : link.start()]
        previous_end = link.end()
        paragraphs = [part for part in BLANK_LINE.split(ANY_LINK.sub("", block)) if part.strip()]
        lines = [line.strip() for line in paragraphs[-1].splitlines()] if paragraphs else []
        lines = [line for line in lines if line]
        if len(lines) >= MINIMUM_LISTING_LINES:
            url = f"https://www.linkedin.com/jobs/view/{link['job_id']}"
            location = lines[2] if len(lines) > MINIMUM_LISTING_LINES else ""
            listings.append(
                JobListing(title=lines[0], company=lines[1], location=location, url=url)
            )
    return listings
