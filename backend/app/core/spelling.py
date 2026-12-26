"""Australian English for letters and emails: models drift to American spelling."""

import re

WORD = re.compile(r"[A-Za-z]+(?:'[a-z]+)?")
SIZE_WORDS = re.compile(
    r"(?:re|down|up|over|under|super)?size[sd]?|sizing|prize[sd]?|seiz\w*|maize|baize|capsiz\w*",
    re.I,
)
IZE_FAMILY = re.compile(r"([A-Za-z]{2,}?)iz(e|es|ed|ing|ation|ations|er|ers)", re.I)
ANALYSE_FAMILY = re.compile(r"(analy|paraly|catalyz?)z(e|es|ed|ing|er|ers)", re.I)
LICENCE_NOUN = re.compile(
    r"\b(a|the|my|your|their|our|valid|current|full|provisional|driver's)\s+licen(?:s)e\b", re.I
)
PLAIN_WORDS = {
    "center": "centre",
    "centers": "centres",
    "centered": "centred",
    "color": "colour",
    "colors": "colours",
    "colored": "coloured",
    "colorful": "colourful",
    "favor": "favour",
    "favors": "favours",
    "favorite": "favourite",
    "favorites": "favourites",
    "behavior": "behaviour",
    "behaviors": "behaviours",
    "behavioral": "behavioural",
    "neighbor": "neighbour",
    "neighbors": "neighbours",
    "honor": "honour",
    "honors": "honours",
    "honored": "honoured",
    "labor": "labour",
    "humor": "humour",
    "defense": "defence",
    "offense": "offence",
    "catalog": "catalogue",
    "catalogs": "catalogues",
    "fulfill": "fulfil",
    "fulfills": "fulfils",
    "enrollment": "enrolment",
    "skillful": "skilful",
    "gray": "grey",
    "aluminum": "aluminium",
    "traveling": "travelling",
    "traveled": "travelled",
    "modeling": "modelling",
    "modeled": "modelled",
    "labeled": "labelled",
    "labeling": "labelling",
    "canceled": "cancelled",
    "signaling": "signalling",
}


def to_australian(text: str) -> str:
    """Converts common American spellings; capitalised words inside a name are left alone."""
    words = list(WORD.finditer(text))
    pieces: list[str] = []
    position = 0
    for index, match in enumerate(words):
        word = match.group()
        replacement = word if is_part_of_name(text, words, index) else convert_word(word)
        pieces.append(text[position : match.start()] + replacement)
        position = match.end()
    converted = "".join(pieces) + text[position:]
    return LICENCE_NOUN.sub(lambda found: found.group().replace("license", "licence"), converted)


def us_spellings(text: str) -> list[str]:
    """The words to_australian would change, for tests and reports."""
    return [word for word in WORD.findall(text) if convert_word(word) != word]


def convert_word(word: str) -> str:
    lower = word.lower()
    if lower in PLAIN_WORDS:
        return match_case(word, PLAIN_WORDS[lower])
    if SIZE_WORDS.fullmatch(lower):
        return word
    analysed = ANALYSE_FAMILY.fullmatch(lower)
    if analysed:
        return match_case(word, f"{analysed.group(1)}s{analysed.group(2)}")
    ized = IZE_FAMILY.fullmatch(lower)
    if ized:
        return match_case(word, f"{ized.group(1)}is{ized.group(2)}")
    return word


def match_case(original: str, replacement: str) -> str:
    if original.isupper() and len(original) > 1:
        return replacement.upper()
    if original[0].isupper():
        return replacement.capitalize()
    return replacement


def is_part_of_name(text: str, words: list[re.Match[str]], index: int) -> bool:
    """A capitalised word beside another capitalised word, not at a sentence start, is a name."""
    current = words[index]
    if not is_title_case(current.group()) or starts_sentence(text, current):
        return False
    previous = words[index - 1] if index > 0 else None
    following = words[index + 1] if index + 1 < len(words) else None
    return any(
        neighbour is not None
        and is_title_case(neighbour.group())
        and text[min(current.end(), neighbour.end()) : max(current.start(), neighbour.start())]
        == " "
        for neighbour in (previous, following)
    )


def is_title_case(word: str) -> bool:
    return word[0].isupper() and not word.isupper()


def starts_sentence(text: str, word: re.Match[str]) -> bool:
    before = text[: word.start()].rstrip()
    return not before or before[-1] in ".!?\n:"
