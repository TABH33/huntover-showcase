FREE_MAIL_DOMAINS = frozenset(
    {"gmail.com", "googlemail.com", "outlook.com", "hotmail.com", "live.com", "yahoo.com",
     "icloud.com", "proton.me", "protonmail.com"}
)  # fmt: skip


def domain_of(address: str) -> str:
    return address.rpartition("@")[2].lower()


TOP_LEVEL_LABELS = frozenset({"com", "au", "co", "uk", "io", "net", "org", "nz"})


def site_name(address: str) -> str:
    labels = [label for label in domain_of(address).split(".") if label]
    names = [label for label in labels if label not in TOP_LEVEL_LABELS]
    return names[-1] if names else "email"


def is_within_domain(domain: str, parent: str) -> bool:
    return domain == parent or domain.endswith("." + parent)
