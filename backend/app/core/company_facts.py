"""Company facts that letters may use: each one names the page it came from and is checked
against that page's text."""

import re
from dataclasses import dataclass

from pydantic import BaseModel

from app.core.spelling import to_australian

NUMBER = re.compile(r"\d[\d,.]*\d|\d")
SITE_TEXT_LIMIT = 7000
FIGURE_AND_NOUNS = re.compile(r"(\d[\d,.]*\d|\d)\+?M?\s+([A-Za-z]+(?:\s+[A-Za-z]+){0,2})")
FILLER_WORDS = frozenset({"across", "in", "of", "and", "the", "a", "at", "more", "than", "per"})
SHARED_NOUNS_FOR_CONFLICT = 2


@dataclass(frozen=True)
class SitePage:
    url: str
    text: str


class CompanyFact(BaseModel):
    statement: str
    source_url: str


def format_pages(pages: list[SitePage]) -> str:
    blocks = [f"PAGE {page.url}\n{page.text}" for page in pages if page.text]
    return "\n\n".join(blocks)[:SITE_TEXT_LIMIT]


def verify_facts(facts: list[CompanyFact], pages: list[SitePage]) -> list[CompanyFact]:
    """Keeps a fact only if it names a page that was read, every figure in it is on that page and
    no page gives a different figure for the same thing."""
    text_by_url = {page.url: page.text for page in pages}
    return [
        fact
        for fact in facts
        if is_backed_by_page(fact, text_by_url.get(fact.source_url))
        and not is_contradicted(fact, pages)
    ]


def is_backed_by_page(fact: CompanyFact, page_text: str | None) -> bool:
    if not fact.statement.strip() or not page_text:
        return False
    return all(figure in page_text for figure in figures_in(fact.statement))


def figures_in(statement: str) -> list[str]:
    return [figure.rstrip(".,") for figure in NUMBER.findall(statement)]


def describe_sourced_facts(facts: list[CompanyFact]) -> str:
    return "\n".join(f"- {fact.statement.strip()} (source: {fact.source_url})" for fact in facts)


def is_contradicted(fact: CompanyFact, pages: list[SitePage]) -> bool:
    """True when a page counts the same things (data centres, say) with a different number."""
    claimed = {(figure, nouns) for figure, nouns in describe_counts(fact.statement)}
    for page in pages:
        for other_figure, other_nouns in describe_counts(page.text):
            for figure, nouns in claimed:
                shared = nouns & other_nouns
                if other_figure != figure and len(shared) >= SHARED_NOUNS_FOR_CONFLICT:
                    return True
    return False


def describe_counts(text: str) -> list[tuple[str, frozenset[str]]]:
    return [
        (figure.rstrip(".,"), frozenset(count_nouns(words)))
        for figure, words in FIGURE_AND_NOUNS.findall(text)
    ]


def count_nouns(words: str) -> list[str]:
    spelled = to_australian(words).lower()
    tokens = [token.removesuffix("s") for token in re.findall(r"[a-z]+", spelled)]
    return [token for token in tokens if token not in FILLER_WORDS]
