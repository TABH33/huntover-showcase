from app.adapters.email_categories import EmailClassification
from app.adapters.email_templates.ats import parse_applicant_tracking
from app.adapters.email_templates.indeed import parse_indeed_match
from app.adapters.email_templates.linkedin import parse_linkedin
from app.adapters.email_templates.seek import parse_seek
from app.adapters.mailbox import MailMessage

INDEED_MATCH_DOMAIN = "match.indeed.com"
SEEK_DOMAIN = "seek.com.au"
LINKEDIN_DOMAIN = "linkedin.com"


def parse_template(message: MailMessage) -> EmailClassification | None:
    """Reads emails whose layout is known without asking a model."""
    domain = message.sender.rpartition("@")[2]
    if within(domain, INDEED_MATCH_DOMAIN):
        return parse_indeed_match(message)
    if within(domain, SEEK_DOMAIN):
        return parse_seek(message)
    if within(domain, LINKEDIN_DOMAIN):
        return parse_linkedin(message)
    return parse_applicant_tracking(message)


def within(domain: str, parent: str) -> bool:
    return domain == parent or domain.endswith("." + parent)
