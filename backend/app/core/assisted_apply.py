"""Links to the application forms of the boards the browser extension can fill."""

from urllib.parse import urlsplit, urlunsplit

from app.core.ats_links import ATS_PATTERNS

FORM_SUFFIXES = {
    "lever": "/apply",
    "ashby": "/application",
    "workable": "/apply",
    "greenhouse": "",
    "smartrecruiters": "",
}
JOB_PATH_DEPTH = 2
FIRST_AND_LAST = 2


def assisted_apply_url(job_url: str, job_id: int) -> str:
    """The form address with a marker the extension reads; empty when the board is unsupported."""
    for kind, suffix in FORM_SUFFIXES.items():
        if ATS_PATTERNS[kind].match(job_url) and has_job_path(job_url):
            return f"{form_address(job_url, suffix)}#huntover={job_id}"
    return ""


def has_job_path(job_url: str) -> bool:
    return len([part for part in urlsplit(job_url).path.split("/") if part]) >= JOB_PATH_DEPTH


def form_address(job_url: str, suffix: str) -> str:
    parts = urlsplit(job_url)
    path = parts.path.rstrip("/")
    if suffix and not path.endswith(suffix):
        path += suffix
    return urlunsplit((parts.scheme, parts.netloc, path, parts.query, ""))


def split_name(full_name: str) -> tuple[str, str]:
    words = full_name.split()
    if len(words) < FIRST_AND_LAST:
        return full_name.strip(), ""
    return words[0], words[-1]
