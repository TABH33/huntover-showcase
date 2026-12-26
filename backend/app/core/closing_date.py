"""Find the closing date an ad states, so a closing job is not held back by a holiday."""

import re
from datetime import date

MONTH_NAMES = (
    "january february march april may june july august september october november december"
)
MONTHS = {name: number for number, name in enumerate(MONTH_NAMES.split(), start=1)}
MONTH_WORD = (
    r"(?:"
    + "|".join(sorted(MONTHS, key=len, reverse=True))
    + r"|sept|jan|feb|mar|apr|jun|jul|aug|sep|oct|nov|dec)"
)
DAY = r"(?P<day>\d{1,2})(?:st|nd|rd|th)?"
YEAR = r"(?:,?\s*(?P<year>\d{4}))?"

DAY_FIRST = re.compile(rf"{DAY}\s+(?:of\s+)?(?P<month>{MONTH_WORD})\b\.?{YEAR}", re.I)
MONTH_FIRST = re.compile(rf"(?P<month>{MONTH_WORD})\b\.?\s+{DAY}\b{YEAR}", re.I)
NUMERIC = re.compile(r"(?P<day>\d{1,2})/(?P<number>\d{1,2})/(?P<year>\d{2,4})")
CLOSING_WORDS = re.compile(
    r"applications?\s+clos\w*|clos(?:es|ing)(?:\s+date)?|apply\s+(?:by|before)"
    r"|deadline|due\s+(?:date|by)",
    re.I,
)
LEAD_IN = re.compile(
    r"\W*(?:(?:on|by|is|are|at|midnight)\W+)*(?:(?:mon|tue|wed|thu|fri|sat|sun)[a-z]*\W+)?", re.I
)
LOOKAHEAD = 40
TWO_DIGIT_YEAR_BASE = 2000
SHORT_MONTH_LENGTH = 3


def find_closing_date(text: str, today: date) -> date | None:
    for match in CLOSING_WORDS.finditer(text):
        snippet = text[match.end() : match.end() + LOOKAHEAD]
        found = date_in(snippet, today)
        if found is not None:
            return found
    return None


def date_in(snippet: str, today: date) -> date | None:
    start = LEAD_IN.match(snippet).end()
    for pattern in (DAY_FIRST, MONTH_FIRST):
        found = pattern.match(snippet, start)
        if found:
            return named_month_date(found, today)
    numeric = NUMERIC.match(snippet, start)
    return numeric_date(numeric) if numeric else None


def named_month_date(found: re.Match, today: date) -> date | None:
    month = MONTHS_BY_PREFIX.get(found.group("month").lower()[:SHORT_MONTH_LENGTH])
    day = int(found.group("day"))
    year = found.group("year")
    try:
        if year:
            return date(int(year), month, day)
        this_year = date(today.year, month, day)
        return this_year if this_year >= today else date(today.year + 1, month, day)
    except (ValueError, TypeError):
        return None


def numeric_date(found: re.Match) -> date | None:
    year = int(found.group("year"))
    year = year + TWO_DIGIT_YEAR_BASE if year < TWO_DIGIT_YEAR_BASE else year
    try:
        return date(year, int(found.group("number")), int(found.group("day")))
    except ValueError:
        return None


MONTHS_BY_PREFIX = {name[:SHORT_MONTH_LENGTH]: number for name, number in MONTHS.items()}
