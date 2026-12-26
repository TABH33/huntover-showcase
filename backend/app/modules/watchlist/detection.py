import re

from app.adapters.ats_boards import AtsBoardReader
from app.core.errors import AtsBoardError
from app.modules.watchlist.schemas import BoardMatch

DOMAIN_ENDING = re.compile(r"\.(?:com|ai|io|co|au)$", re.IGNORECASE)


def slug_candidates(name: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+", DOMAIN_ENDING.sub("", name.lower()))
    if not words:
        return []
    candidates = ["".join(words), "-".join(words), "".join(words) + "hq"]
    return list(dict.fromkeys(candidates))


def detect_board(
    readers: list[AtsBoardReader], name: str, problems: list[str]
) -> BoardMatch | None:
    for slug in slug_candidates(name):
        for reader in readers:
            try:
                if reader.fetch(slug):
                    return BoardMatch(ats=reader.name, slug=slug)
            except AtsBoardError as error:
                problems.append(str(error))
    return None
