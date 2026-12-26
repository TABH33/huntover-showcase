from urllib.parse import urlparse

# Platform rule: the app never opens these sites; alert jobs get their ad from the employer.
FORBIDDEN_HOSTS = ("seek.com", "seek.com.au", "indeed.com", "linkedin.com")


def is_forbidden_host(host: str) -> bool:
    return any(host == name or host.endswith(f".{name}") for name in FORBIDDEN_HOSTS)


def is_openable(url: str) -> bool:
    parts = urlparse(url)
    return parts.scheme in ("http", "https") and not is_forbidden_host(parts.hostname or "")
