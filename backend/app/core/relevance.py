import re

BLOCK_LIMIT = 600
WORD = re.compile(r"[a-z][a-z0-9+#.]{3,}")
EDUCATION = re.compile(r"\b(bachelor|master|degree|diploma|university|graduat\w*)\b", re.I)
COMMON_WORDS = frozenset(
    {
        *("with", "that", "this", "from", "have", "will", "your", "their", "about", "into"),
        *("more", "work", "team", "role", "experience", "skills", "ability", "strong"),
        *("across", "within", "also", "such", "other", "well", "need", "needs", "looking"),
        *("join", "working", "years", "year", "using", "use", "used", "what", "when", "who"),
    }
)


def trim_to_budget(text: str, budget: int) -> str:
    """Cuts at a word boundary so a long text keeps its start, where the ad states the role."""
    if len(text) <= budget:
        return text
    return text[:budget].rsplit(None, 1)[0].rstrip(",;:- ") + " ..."


def select_relevant(text: str, reference: str, budget: int) -> str:
    """Keeps the blocks of `text` that share the most terms with `reference`, in original order."""
    blocks = split_blocks(text)
    wanted = keywords(reference)
    ranked = sorted(
        (index for index, block in enumerate(blocks) if score(block, wanted) > 0),
        key=lambda index: (-score(blocks[index], wanted), index),
    )
    chosen: list[int] = []
    used = 0
    for index in ranked:
        if used + len(blocks[index]) <= budget:
            chosen.append(index)
            used += len(blocks[index])
    return "\n\n".join(blocks[index] for index in sorted(chosen))


def split_blocks(text: str) -> list[str]:
    blocks: list[str] = []
    for paragraph in re.split(r"\n\s*\n", text):
        blocks.extend(pack_lines(paragraph.strip().splitlines()))
    return [block for block in blocks if block.strip()]


def pack_lines(lines: list[str]) -> list[str]:
    packed: list[str] = []
    current = ""
    for line in lines:
        if current and len(current) + len(line) > BLOCK_LIMIT:
            packed.append(current)
            current = ""
        current = f"{current}\n{line}" if current else line
    return [*packed, current] if current else packed


def keywords(text: str) -> set[str]:
    return set(WORD.findall(text.lower())) - COMMON_WORDS


def score(block: str, wanted: set[str]) -> int:
    """Education always ranks above unrelated blocks: a letter may state the degree."""
    return len(keywords(block) & wanted) + (1 if EDUCATION.search(block) else 0)
