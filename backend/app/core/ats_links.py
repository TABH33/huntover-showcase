"""Recognises links to the applicant-tracking boards the app can read."""

import re
from collections.abc import Iterable
from dataclasses import dataclass

ATS_PATTERNS = {
    "greenhouse": re.compile(
        r"https?://(?:boards|job-boards)(?:\.eu)?\.greenhouse\.io/(?:embed/job_board\?for=)?"
        r"(?P<slug>[\w-]+)",
        re.I,
    ),
    "lever": re.compile(r"https?://jobs(?:\.eu)?\.lever\.co/(?P<slug>[\w-]+)", re.I),
    "ashby": re.compile(r"https?://jobs\.ashbyhq\.com/(?P<slug>[\w.%-]+)", re.I),
    "smartrecruiters": re.compile(
        r"https?://(?:careers|jobs)\.smartrecruiters\.com/(?P<slug>[\w-]+)", re.I
    ),
    "workable": re.compile(r"https?://apply\.workable\.com/(?P<slug>[\w-]+)", re.I),
    "jobadder": re.compile(r"https?://[\w.-]*jobadder\.com/(?:[\w-]+/)*(?P<slug>[\w-]+)", re.I),
}
NOT_SLUGS = frozenset({"embed", "api", "v1", "jobs", "j", "o"})


@dataclass(frozen=True)
class AtsReference:
    kind: str
    slug: str


def find_ats_references(addresses: Iterable[str]) -> list[AtsReference]:
    found: dict[AtsReference, None] = {}
    for address in addresses:
        for kind, pattern in ATS_PATTERNS.items():
            match = pattern.match(address)
            if match and match["slug"].lower() not in NOT_SLUGS:
                found[AtsReference(kind, match["slug"])] = None
    return list(found)
