import re

from app.db.models import ProfileData
from app.modules.inbox import JobRecord

MINIMUM_TERM_LENGTH = 2
TITLE_WEIGHT = 3
GENERIC_WORDS = frozenset({"and", "the", "for", "with", "senior", "junior", "lead", "of", "in"})


def profile_terms(profile: ProfileData) -> frozenset[str]:
    texts = [*profile.target_roles, *profile.skills]
    words = (word for text in texts for word in re.findall(r"[a-z0-9+#.]+", text.lower()))
    return frozenset(
        word.strip(".")
        for word in words
        if len(word.strip(".")) >= MINIMUM_TERM_LENGTH and word not in GENERIC_WORDS
    )


def relevance(job: JobRecord, terms: frozenset[str]) -> int:
    """A cheap check that decides which jobs deserve a model call at all."""
    title_words = set(re.findall(r"[a-z0-9+#.]+", job.title.lower()))
    body_words = set(re.findall(r"[a-z0-9+#.]+", job.description.lower()))
    return TITLE_WEIGHT * len(terms & title_words) + len(terms & body_words)
