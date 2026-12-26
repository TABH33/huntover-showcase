import re
from dataclasses import dataclass
from enum import IntEnum

# The candidate is graduate/junior level; roles above that cannot be a strong fit.
MID_SCORE_CEILING = 60
SENIOR_SCORE_CEILING = 30
NO_CEILING = 100


class Seniority(IntEnum):
    UNSPECIFIED = 0
    GRADUATE = 1
    JUNIOR = 2
    MID = 3
    SENIOR = 4
    LEAD = 5
    MANAGER = 6
    PRINCIPAL = 7
    HEAD = 8


@dataclass(frozen=True)
class SeniorityVerdict:
    level: Seniority
    ceiling: int

    @property
    def is_capped(self) -> bool:
        return self.ceiling < NO_CEILING

    def explanation(self) -> str:
        name = self.level.name.lower()
        return f"seniority: {name} role, capped at {self.ceiling} (graduate/junior level)"


TITLE_MARKERS: tuple[tuple[Seniority, str], ...] = (
    (Seniority.GRADUATE, r"graduate|\bgrad\b|entry[- ]level|\bintern\b|internship|trainee|cadet"),
    (Seniority.JUNIOR, r"junior|\bjr\b|\blevel\s*1\b|\bl1\b|\btier\s*1\b"),
    (Seniority.HEAD, r"head of|\bdirector\b|vice president|\bvp\b|\bchief\b"),
    (Seniority.PRINCIPAL, r"principal|\bstaff\b"),
    (Seniority.MANAGER, r"manager"),
    (Seniority.LEAD, r"\blead\b|team lead"),
    (Seniority.SENIOR, r"senior|\bsr\b|\bsnr\b"),
    (
        Seniority.MID,
        r"mid[- ]level|\bmid\b|intermediate|\blevel\s*[23]\b|\bl[23]\b|\btier\s*[23]\b",
    ),
)

JUNIOR_WELCOME = re.compile(
    r"(graduates?|juniors?|entry[- ]level)\b[^.\n]{0,40}\b(welcome|encouraged|considered)"
    r"|(welcome|encourage|open to|suitable for)\b[^.\n]{0,40}"
    r"\b(graduates?|juniors?|entry[- ]level)",
    re.IGNORECASE,
)
REQUIRED_YEARS = re.compile(
    r"(\d{1,2})\s*\+?\s*(?:or more\s+)?years[’']?\s+(?:of\s+)?(?:\w+\s+){0,2}?experience",
    re.IGNORECASE,
)
SENIOR_YEARS = 5
MID_YEARS = 3


def judge_seniority(title: str, description: str) -> SeniorityVerdict:
    level = _level_from_title(title)
    if level is Seniority.UNSPECIFIED:
        level = _level_from_required_years(description)
    return SeniorityVerdict(level, _ceiling_for(level, description))


def _level_from_title(title: str) -> Seniority:
    found = [level for level, pattern in TITLE_MARKERS if re.search(pattern, title, re.IGNORECASE)]
    junior_marks = [level for level in found if level <= Seniority.JUNIOR]
    if junior_marks:
        return min(junior_marks)
    return max(found, default=Seniority.UNSPECIFIED)


def _level_from_required_years(description: str) -> Seniority:
    match = REQUIRED_YEARS.search(description)
    if match is None:
        return Seniority.UNSPECIFIED
    years = int(match.group(1))
    if years >= SENIOR_YEARS:
        return Seniority.SENIOR
    return Seniority.MID if years >= MID_YEARS else Seniority.UNSPECIFIED


def _ceiling_for(level: Seniority, description: str) -> int:
    if level <= Seniority.JUNIOR or JUNIOR_WELCOME.search(description):
        return NO_CEILING
    return MID_SCORE_CEILING if level is Seniority.MID else SENIOR_SCORE_CEILING
