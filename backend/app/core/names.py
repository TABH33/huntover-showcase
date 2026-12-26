FIRST_AND_LAST = 2


def display_name(full_name: str) -> str:
    """First and last name only: the name shown on outgoing mail and in subjects."""
    names = full_name.split()
    if len(names) < FIRST_AND_LAST:
        return full_name.strip()
    return f"{names[0]} {names[-1]}"
