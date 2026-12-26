import re

MINIMUM_AD_CHARACTERS = 500
COMPANY_SUFFIXES = ("pty", "ltd", "limited", "inc", "llc", "gmbh", "corp", "group")
SALARY = re.compile(
    r"(?:\$|AUD\s?)\s?\d[\d,.]*\s?k?(?:\s*[\u2013-]\s*(?:\$|AUD\s?)?\s?\d[\d,.]*\s?k?)?"
    r"(?:\s*(?:per|a|/)\s*(?:year|annum|hour|day|month|week|yr|hr))?",
    re.IGNORECASE,
)
STATE_SUFFIX = re.compile(r",?\s*australia$", re.IGNORECASE)


def is_stub_ad(description: str) -> bool:
    return len(description) < MINIMUM_AD_CHARACTERS


def squash(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def company_key(name: str) -> str:
    words = [
        word for word in re.findall(r"[a-z0-9]+", name.lower()) if word not in COMPANY_SUFFIXES
    ]
    return "".join(words)


def job_key(title: str, company: str) -> str:
    """Same title at the same company is one job, whichever site announced it."""
    return f"{squash(title)}@{company_key(company)}"


def collapse_spaces(text: str) -> str:
    return " ".join(text.split())


def normalise_title(title: str) -> str:
    return collapse_spaces(title).strip(" |-")


def normalise_company(company: str) -> str:
    return collapse_spaces(company).strip(" .|")


def normalise_location(location: str) -> str:
    return STATE_SUFFIX.sub("", collapse_spaces(location)).strip(" ,|")


def extract_salary(lines: list[str]) -> str:
    for line in lines:
        found = SALARY.search(line)
        if found and re.search(r"\d", found.group()):
            return collapse_spaces(line)
    return ""


BRACKETED = re.compile(r"\s*[(\[][^)\]]*[)\]]")
INTAKE_TAIL = re.compile(r"\s+[-\u2013|]\s+[^-\u2013|]*(\b20\d\d\b|\bstart\b|\bintake\b).*$", re.I)


def short_title(title: str) -> str:
    """Drops bracketed notes and intake tails such as '(Example Foundation) - 2027 Start'."""
    without_notes = BRACKETED.sub("", title)
    return INTAKE_TAIL.sub("", without_notes).strip(" -\u2013|") or title


MINIMUM_SHARED_TITLE = 10


def is_same_role(wanted: str, posting_title: str) -> bool:
    found = squash(short_title(posting_title))
    shorter, longer = sorted((wanted, found), key=len)
    return shorter == longer or (len(shorter) >= MINIMUM_SHARED_TITLE and shorter in longer)
