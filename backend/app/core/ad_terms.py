import re

MAXIMUM_TERMS = 5
SKILL_SPLIT = re.compile(r"[(),&/]|\band\b")
MINIMUM_TERM_LENGTH = 2


def candidate_phrases(skills: list[str]) -> list[str]:
    """Each skill and each item inside its brackets, e.g. 'AWS (EC2, RDS)' gives AWS, EC2, RDS."""
    phrases = [part.strip() for skill in skills for part in SKILL_SPLIT.split(skill)]
    return list(dict.fromkeys(phrase for phrase in phrases if len(phrase) >= MINIMUM_TERM_LENGTH))


def ad_terms_candidate_has(ad: str, skills: list[str]) -> list[str]:
    """Skills of the candidate that the ad names itself, so a letter can use the ad's wording."""
    found = [phrase for phrase in candidate_phrases(skills) if names_term(ad, phrase)]
    return found[:MAXIMUM_TERMS]


def names_term(text: str, term: str) -> bool:
    pattern = rf"(?<![A-Za-z0-9]){re.escape(term)}(?![A-Za-z0-9])"
    return re.search(pattern, text, re.IGNORECASE) is not None
