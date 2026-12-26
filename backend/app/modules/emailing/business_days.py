"""Days when application emails may go out: NSW business days outside the year-end shutdown."""

from datetime import date, timedelta
from functools import cache

WEEKDAYS = range(5)
SHUTDOWN_FIRST_DAY = (12, 26)
SHUTDOWN_LAST_DAY = (1, 2)
SATURDAY = 5
SUNDAY = 6
MONDAY = 0
EASTER_DAYS = (-2, -1, 0, 1)
KINGS_BIRTHDAY_MONDAY = 2
LABOUR_DAY_MONDAY = 1


def is_business_day(day: date) -> bool:
    if day.weekday() not in WEEKDAYS or is_year_end_shutdown(day):
        return False
    return day not in nsw_public_holidays(day.year)


def next_business_day(day: date) -> date:
    following = day + timedelta(days=1)
    while not is_business_day(following):
        following += timedelta(days=1)
    return following


def is_year_end_shutdown(day: date) -> bool:
    return (day.month, day.day) >= SHUTDOWN_FIRST_DAY or (day.month, day.day) <= SHUTDOWN_LAST_DAY


@cache
def nsw_public_holidays(year: int) -> frozenset[date]:
    """Public holidays with Monday substitutes; a Sunday Anzac Day also gives the Monday off."""
    easter = easter_sunday(year)
    holidays = {
        observed(date(year, 1, 1)),
        observed(date(year, 1, 26)),
        *(easter + timedelta(days=offset) for offset in EASTER_DAYS),
        date(year, 4, 25),
        nth_monday(year, 6, KINGS_BIRTHDAY_MONDAY),
        nth_monday(year, 10, LABOUR_DAY_MONDAY),
        observed(date(year, 12, 25)),
        observed(date(year, 12, 26)),
    }
    if date(year, 4, 25).weekday() == SUNDAY:
        holidays.add(date(year, 4, 26))
    return frozenset(holidays)


def observed(day: date) -> date:
    if day.weekday() == SATURDAY:
        return day + timedelta(days=2)
    if day.weekday() == SUNDAY:
        return day + timedelta(days=1)
    return day


def nth_monday(year: int, month: int, number: int) -> date:
    first = date(year, month, 1)
    first_monday = first + timedelta(days=(MONDAY - first.weekday()) % 7)
    return first_monday + timedelta(weeks=number - 1)


def easter_sunday(year: int) -> date:
    """Anonymous Gregorian algorithm."""
    cycle, offset = year % 19, year // 100
    shift = (offset - offset // 4 - (offset - (offset + 8) // 25 + 1) // 3 + 19 * cycle + 15) % 30
    leap = (32 + 2 * (offset % 4) + 2 * ((year % 100) // 4) - shift - (year % 100) % 4) % 7
    correction = (cycle + 11 * shift + 22 * leap) // 451
    month, day = divmod(shift + leap - 7 * correction + 114, 31)
    return date(year, month, day + 1)
