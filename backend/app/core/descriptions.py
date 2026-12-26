from app.core.relevance import select_relevant
from app.db.models import ProfileData

CV_BUDGET = 2600
NOTES_BUDGET = 1500
JOB_AD_BUDGET = 3000


def keep_whole_lines(text: str, budget: int) -> str:
    """Never cuts a note in half: a cut line would lose the source it ends with."""
    kept: list[str] = []
    used = 0
    for line in text.splitlines():
        used += len(line) + 1
        if used > budget:
            break
        kept.append(line)
    return "\n".join(kept)


def describe_profile(profile: ProfileData) -> str:
    return "\n".join(
        [
            f"Name: {profile.full_name}",
            f"Summary: {profile.summary}",
            f"Skills: {', '.join(profile.skills)}",
            f"Target roles: {', '.join(profile.target_roles)}",
            f"Target locations: {', '.join(profile.target_locations)}",
        ]
    )


def describe_job(title: str, company: str, description: str) -> str:
    return f"Title: {title}\nCompany: {company}\nDescription: {description}"


def describe_letter_facts(profile: ProfileData, company_notes: str, job_text: str) -> str:
    """Only what one letter needs: work rights are added later as fixed text, never sent."""
    relevant_cv = select_relevant(profile.background, job_text, CV_BUDGET)
    notes = keep_whole_lines(company_notes, NOTES_BUDGET)
    sections = [
        describe_profile(profile),
        f"CV TEXT (parts relevant to this job)\n{relevant_cv}" if relevant_cv else "",
        f"COMPANY NOTES (each line ends with its source)\n{notes}" if notes else "",
    ]
    return "\n\n".join(section for section in sections if section)
