"""Pure readers for employer pages: careers links, applicant-tracking links, application emails."""

import re
from dataclasses import dataclass
from urllib.parse import urlparse

from app.adapters.employer_pages import FetchedPage
from app.adapters.web_search import SearchHit
from app.core.ats_links import AtsReference, find_ats_references
from app.core.job_text import is_same_role, squash
from app.core.platform_rules import is_openable

CAREERS_WORDS = re.compile(
    r"career|\bjobs?\b|work with us|work for us|join (us|our team)|opportunities|vacanc", re.I
)
PORTAL_ONLY = re.compile(
    r"(apply|applications?)\s+(only\s+)?(via|through|using|on)\s+(our\s+)?"
    r"(online\s+)?(portal|careers\s+(page|site|portal)|website)"
    r"|only\s+accept\s+applications\s+(via|through|submitted)"
    r"|applications?\s+(are\s+)?(accepted|received)\s+only\s+(via|through)"
    r"|(do\s+not|don't|does\s+not|doesn't|cannot|can't|unable\s+to)\s+accept\s+"
    r"(any\s+)?(unsolicited|speculative)"
    r"|no\s+unsolicited\s+(applications|resumes|cvs|agency)",
    re.I,
)
NO_OPEN_ROLES = re.compile(
    r"(nothing|no\s+(?:roles?|jobs?|positions?|vacancies|openings))\s+(?:is\s+|are\s+)?"
    r"(?:open|available|currently)|no\s+(?:current\s+|open\s+)?"
    r"(?:vacancies|openings|positions|roles)|not\s+(?:currently\s+)?(?:hiring|recruiting)"
    r"|no\s+open\s+(?:roles|positions)|nothing\s+open",
    re.I,
)
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
APPLY_CONTEXT = re.compile(
    r"(send|email|e-mail|submit|forward)\b[^.\n]{0,80}\b(cv|resume|résumé|application|applications)"
    r"[^.\n]{0,60}\bto\b[^.\n]{0,20}$",
    re.I,
)
GENERIC_APPLICATION_NAMES = frozenset(
    {
        "careers",
        "career",
        "jobs",
        "job",
        "recruitment",
        "recruit",
        "applications",
        "apply",
    }
)
NO_REPLY = re.compile(r"no[-_.]?reply|do[-_.]?not[-_.]?reply|mailer-daemon|postmaster", re.I)
CONTEXT_WINDOW = 140
CONTEXT_AFTER = 80
SITE_CANDIDATES = 3
HOST_NAME_PREFIX = 6
ROLE_PAGE_CANDIDATES = 3
JOB_PLATFORM_HOSTS = (
    "greenhouse.io",
    "lever.co",
    "ashbyhq.com",
    "smartrecruiters.com",
    "workable.com",
    "jobadder.com",
    "myworkdayjobs.com",
    "pageuppeople.com",
    "elmotalent.com.au",
)
DIRECTORY_HOSTS = (
    "facebook.com",
    "instagram.com",
    "x.com",
    "twitter.com",
    "youtube.com",
    "glassdoor.com",
    "glassdoor.com.au",
    "jora.com",
    "careerone.com.au",
    "gumtree.com.au",
    "wikipedia.org",
    "crunchbase.com",
    "zoominfo.com",
    "dnb.com",
    "abr.business.gov.au",
    "ziprecruiter.com",
    "jooble.org",
    "reddit.com",
    "medium.com",
)
MINIMUM_PARTS = 2
SECOND_LEVEL_LABELS = ("com", "net", "org", "gov", "edu", "co")


@dataclass(frozen=True)
class FoundEmail:
    address: str
    source_url: str
    context: str = ""
    speculative: bool = False


@dataclass(frozen=True)
class EmailCandidate:
    address: str
    is_explicit: bool
    context: str


def find_careers_links(page: FetchedPage) -> list[str]:
    host = hostname_root(page.url)
    seen: dict[str, None] = {}
    for link in page.links:
        same_site = hostname_root(link.address) == host
        if same_site and CAREERS_WORDS.search(f"{link.label} {urlparse(link.address).path}"):
            seen[link.address] = None
    return list(seen)


def find_role_links(pages: list[FetchedPage], wanted: str, limit: int) -> list[str]:
    """Links on the employer's own site whose text names the role, best candidates first."""
    found: dict[str, None] = {}
    for page in pages:
        root = hostname_root(page.url)
        for link in page.links:
            same_site = hostname_root(link.address) == root and link.address != page.url
            if same_site and link.label and is_same_role(wanted, link.label):
                found[link.address] = None
    return list(found)[:limit]


def official_site_candidates(hits: list[SearchHit], key: str) -> list[str]:
    """Home pages of search hits that are not directories or job boards and name the company."""
    found: dict[str, None] = {}
    for hit in hits:
        parts = urlparse(hit.url)
        host = (parts.hostname or "").removeprefix("www.")
        if not is_openable(hit.url) or is_directory_host(host):
            continue
        if key[:HOST_NAME_PREFIX] in squash(host):
            found[f"{parts.scheme}://{parts.netloc}/"] = None
    return list(found)[:SITE_CANDIDATES]


def role_page_candidates(hits: list[SearchHit], key: str, site_root: str) -> list[str]:
    """Hits on the company's own domain or a known job platform (never SEEK/LinkedIn/Indeed)."""
    found: dict[str, None] = {}
    for hit in hits:
        host = (urlparse(hit.url).hostname or "").removeprefix("www.")
        if not is_openable(hit.url):
            continue
        own_site = hostname_root(hit.url) == site_root if site_root else key in squash(host)
        if own_site or is_job_platform(host):
            found[hit.url] = None
    return list(found)[:ROLE_PAGE_CANDIDATES]


def is_job_platform(host: str) -> bool:
    return any(host == name or host.endswith(f".{name}") for name in JOB_PLATFORM_HOSTS)


def is_directory_host(host: str) -> bool:
    names = (*DIRECTORY_HOSTS, *JOB_PLATFORM_HOSTS)
    return any(host == name or host.endswith(f".{name}") for name in names)


def find_ats(pages: list[FetchedPage]) -> AtsReference | None:
    for page in pages:
        addresses = (
            *(link.address for link in page.links),
            *re.findall(r'https?://[^\s"\'<>]+', page.html),
        )
        found = find_ats_references(addresses)
        if found:
            return found[0]
    return None


def is_portal_only(pages: list[FetchedPage]) -> bool:
    return any(PORTAL_ONLY.search(" ".join(page.text.split())) for page in pages)


def says_no_open_roles(page_text: str) -> bool:
    return bool(NO_OPEN_ROLES.search(" ".join(page_text.split())))


def find_apply_email(pages: list[FetchedPage], site_url: str) -> FoundEmail | None:
    root = hostname_root(site_url)
    for page in pages:
        for candidate in candidate_emails(page):
            if is_acceptable_email(candidate.address, root, candidate.is_explicit):
                speculative = says_no_open_roles(page.text)
                return FoundEmail(candidate.address, page.url, candidate.context, speculative)
    return None


def candidate_emails(page: FetchedPage) -> list[EmailCandidate]:
    text = " ".join(page.text.split())
    found = [
        EmailCandidate(match.group(0).lower(), bool(APPLY_CONTEXT.search(before)), shown)
        for match in EMAIL.finditer(text)
        for before, shown in [read_context(text, match)]
    ]
    known = {item.address for item in found}
    for link in page.links:
        address = link.address.removeprefix("mailto:").split("?")[0].lower()
        if link.address.lower().startswith("mailto:") and address not in known:
            found.append(EmailCandidate(address, False, f"mailto link labelled '{link.label}'"))
    return found


def read_context(text: str, match: re.Match) -> tuple[str, str]:
    before = text[max(0, match.start() - CONTEXT_WINDOW) : match.start()]
    after = text[match.end() : match.end() + CONTEXT_AFTER]
    return before, f"{before}{match.group(0)}{after}".strip()


def is_acceptable_email(address: str, site_root: str, is_explicit: bool) -> bool:
    local, _, domain = address.partition("@")
    if NO_REPLY.search(address) or hostname_root(f"https://{domain}") != site_root:
        return False
    return is_explicit or local.split("+")[0] in GENERIC_APPLICATION_NAMES


def hostname_root(url: str) -> str:
    host = (urlparse(url).hostname or "").removeprefix("www.")
    parts = host.split(".")
    is_second_level = len(parts) > MINIMUM_PARTS and parts[-2] in SECOND_LEVEL_LABELS
    keep = MINIMUM_PARTS + 1 if is_second_level else MINIMUM_PARTS
    return ".".join(parts[-keep:])
