"""Cuts a job ad down to what a fit score needs: the role, the duties and the requirements."""

import re

SCORING_AD_WORDS = 1500
INTRODUCTION_WORDS = 150
MINIMUM_SECTION_WORDS = 80
HEADING_WORDS = 8
KEY_HEADING = re.compile(
    r"requirement|responsibilit|qualification|what you|you will|you['\u2019]ll|about the role"
    r"|the role|skills|experience|looking for|your day|essential|desirable|key duties|duties",
    re.I,
)
HEADER_LINE = re.compile(r"^(title|company|location|salary):", re.I)


def excerpt_for_scoring(job_text: str, max_words: int = SCORING_AD_WORDS) -> str:
    header, body = split_header(job_text)
    blocks = [block.strip() for block in re.split(r"\n\s*\n|\n(?=[A-Z][^\n]{0,60}:?\n)", body)]
    blocks = [block for block in blocks if block]
    chosen = select_sections(blocks)
    text = "\n\n".join(chosen) if chosen else body
    return "\n".join([*header, limit_words(text, max_words)]).strip()


def split_header(job_text: str) -> tuple[list[str], str]:
    lines = job_text.splitlines()
    header = [
        line for line in lines if HEADER_LINE.match(line) and not line.startswith("Description")
    ]
    body = "\n".join(line for line in lines if line not in header)
    return header, body.removeprefix("Description:").strip()


def select_sections(blocks: list[str]) -> list[str]:
    chosen: list[str] = []
    introduction = 0
    in_key_section = False
    in_introduction = True
    for block in blocks:
        if is_heading(block):
            in_introduction = False
            in_key_section = bool(KEY_HEADING.search(block))
            if in_key_section:
                chosen.append(block)
            continue
        if in_introduction and introduction < INTRODUCTION_WORDS:
            introduction += len(block.split())
            chosen.append(block)
        elif in_key_section:
            chosen.append(block)
    return chosen if words_in(chosen) >= MINIMUM_SECTION_WORDS else []


def is_heading(block: str) -> bool:
    return len(block.split()) <= HEADING_WORDS and not block.endswith(".")


def words_in(blocks: list[str]) -> int:
    return sum(len(block.split()) for block in blocks)


def limit_words(text: str, max_words: int) -> str:
    words = text.split()
    return text if len(words) <= max_words else " ".join(words[:max_words]) + " ..."
