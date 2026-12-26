"""Which languages and frameworks an ad requires (not "nice to have") that the candidate lacks."""

import re
from dataclasses import dataclass

from app.core.ad_terms import names_term

LANGUAGES = {
    "Python": ("python",),
    "Java": ("java",),
    "Kotlin": ("kotlin",),
    "JavaScript": ("javascript",),
    "TypeScript": ("typescript",),
    "C#": ("c#", "csharp"),
    "C++": ("c++",),
    "Go": ("golang",),
    "Rust": ("rust",),
    "Ruby": ("ruby",),
    "PHP": ("php",),
    "Scala": ("scala",),
    "Swift": ("swift",),
}
FRAMEWORKS = {
    "Spring Boot": ("spring boot", "spring"),
    "Django": ("django",),
    "Flask": ("flask",),
    "FastAPI": ("fastapi",),
    "React": ("react", "react.js"),
    "Angular": ("angular",),
    "Vue": ("vue", "vue.js"),
    "Node.js": ("node.js", "nodejs"),
    ".NET": (".net", "dotnet"),
    "Rails": ("rails", "ruby on rails"),
    "Laravel": ("laravel",),
}
# Alternatives a candidate may know instead, so "Go" in a profile satisfies "golang".
ALIASES = {"Go": ("go",), "JavaScript": ("js",), "TypeScript": ("ts",), "C#": ("c sharp",)}

OPTIONAL_CUE = re.compile(
    r"nice to have|desirable|bonus|preferred|advantag|a plus|beneficial|highly regarded"
    r"|would be great|familiar|(?:don.t|do not) need|not required|no need",
    re.I,
)
REQUIRED_CUE = re.compile(
    r"experience (?:with|in|using|of)|proficien|strong|expertise|knowledge of|hands-on"
    r"|commercial|\byears?\b|\bmust\b|required|solid|skilled|background in"
    r"|codebase|tech(?:nology)? stack|our stack|written in|built (?:in|with|on)",
    re.I,
)
REQUIRED_HEADING = re.compile(
    r"^\W*(?:requirements?|you have|you will need|what you(?:'|’)ll need|what we(?:'|’)re looking"
    r" for|must haves?|essential|qualifications|about you|skills)\b",
    re.I,
)
OPTIONAL_HEADING = re.compile(
    r"^\W*(?:nice to haves?|bonus|desirable|preferred|advantageous|a plus)\b", re.I
)
OTHER_HEADING = re.compile(
    r"^\W*(?:responsibilities|about (?:us|the role|the team)|benefits|what you(?:'|’)ll do"
    r"|the role|who we are)\b",
    re.I,
)
SEGMENT_SPLIT = re.compile(r"[\n•·]+|(?<=[.!?])\s+")
ALTERNATIVE_JOINER = re.compile(r"\s*(?:/|,|\bor\b)\s*", re.I)
MAXIMUM_HEADING_LENGTH = 60

PRIMARY_LANGUAGE_CAP = 75
OTHER_REQUIRED_CAP = 80


@dataclass(frozen=True)
class RequiredGroup:
    kind: str
    names: tuple[str, ...]


@dataclass(frozen=True)
class StackVerdict:
    cap: int
    note: str


def required_groups(ad: str) -> list[RequiredGroup]:
    found: dict[RequiredGroup, None] = {}
    section = ""
    for segment in SEGMENT_SPLIT.split(ad):
        section = next_section(segment, section)
        if is_required(segment, section):
            for group in groups_in(segment):
                found[group] = None
    return list(found)


def next_section(segment: str, section: str) -> str:
    if OPTIONAL_HEADING.match(segment):
        return "optional"
    if REQUIRED_HEADING.match(segment):
        return "required"
    if OTHER_HEADING.match(segment) and len(segment) <= MAXIMUM_HEADING_LENGTH:
        return ""
    return section


def is_required(segment: str, section: str) -> bool:
    if OPTIONAL_CUE.search(segment) or section == "optional":
        return False
    return section == "required" or bool(REQUIRED_CUE.search(segment))


def groups_in(segment: str) -> list[RequiredGroup]:
    mentions = sorted(
        (match.start(), match.end(), kind, name)
        for kind, vocabulary in (("language", LANGUAGES), ("framework", FRAMEWORKS))
        for name, spellings in vocabulary.items()
        for spelling in spellings
        for match in spelling_matches(segment, spelling)
    )
    groups: list[list[tuple]] = []
    for mention in dict.fromkeys(mentions):
        if groups and is_alternative(segment, groups[-1][-1], mention):
            groups[-1].append(mention)
        else:
            groups.append([mention])
    return [group_of(items) for items in groups]


def spelling_matches(text: str, spelling: str):
    return re.finditer(rf"(?<![A-Za-z0-9#+.]){re.escape(spelling)}(?![A-Za-z0-9#+])", text, re.I)


def is_alternative(segment: str, previous: tuple, current: tuple) -> bool:
    between = segment[previous[1] : current[0]]
    return previous[2] == current[2] and bool(ALTERNATIVE_JOINER.fullmatch(between))


def group_of(items: list[tuple]) -> RequiredGroup:
    return RequiredGroup(items[0][2], tuple(dict.fromkeys(item[3] for item in items)))


def candidate_knows(profile_text: str, name: str) -> bool:
    spellings = (
        name.lower(),
        *LANGUAGES.get(name, ()),
        *FRAMEWORKS.get(name, ()),
        *ALIASES.get(name, ()),
    )
    return any(names_term(profile_text, spelling) for spelling in spellings)


def judge_required_stack(ad: str, profile_text: str) -> StackVerdict | None:
    groups = required_groups(ad)
    languages = [group for group in groups if group.kind == "language"]
    missing = [
        group for group in groups if not any(candidate_knows(profile_text, n) for n in group.names)
    ]
    if not missing:
        return None
    names = ", ".join("/".join(group.names) for group in missing)
    if languages and languages[0] in missing:
        return StackVerdict(
            PRIMARY_LANGUAGE_CAP, f"required stack missing from your profile ({names}), maximum 75"
        )
    return StackVerdict(
        OTHER_REQUIRED_CAP, f"required stack missing from your profile ({names}), maximum 80"
    )
