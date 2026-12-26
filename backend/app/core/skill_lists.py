import re

GROUPED = re.compile(r"^(?P<head>[^()]+?)\s*\((?P<inside>[^()]*[,;/][^()]*)\)\s*$")
SEPARATORS = re.compile(r"\s*[,;/]\s*|\s+&\s+")


def split_skill_lists(skills: list[str]) -> list[str]:
    """'Ollama (Llama 3.1, Qwen)' becomes Ollama, Llama 3.1 and Qwen; plain skills are untouched."""
    expanded: dict[str, str] = {}
    for skill in skills:
        for item in _expand(skill.strip()):
            expanded.setdefault(item.lower(), item)
    return list(expanded.values())


def _expand(skill: str) -> list[str]:
    grouped = GROUPED.match(skill)
    if grouped is None:
        return [skill] if skill else []
    inside = [part.strip() for part in SEPARATORS.split(grouped["inside"]) if part.strip()]
    return [grouped["head"].strip(), *inside]


CV_GROUP = re.compile(
    r"(?P<head>[A-Za-z][\w.+#& -]{1,40}?)\s*\((?P<inside>[^()\n]*[,;/][^()\n]*)\)"
)
MAXIMUM_ITEM_WORDS = 3


def add_listed_skills(skills: list[str], cv_text: str) -> list[str]:
    """Adds the items of 'Skill (a, b)' lists in the CV when the model kept only the head skill."""
    known = {skill.lower() for skill in skills}
    found: list[str] = []
    for group in CV_GROUP.finditer(cv_text):
        if group["head"].strip().lower() not in known:
            continue
        items = [part.strip() for part in SEPARATORS.split(group["inside"]) if part.strip()]
        found.extend(item for item in items if len(item.split()) <= MAXIMUM_ITEM_WORDS)
    return split_skill_lists([*skills, *found])
