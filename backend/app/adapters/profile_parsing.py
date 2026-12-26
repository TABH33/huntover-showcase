from typing import Protocol

from app.core.ai import AiRequest, TaskAi, TaskType
from app.core.skill_lists import add_listed_skills, split_skill_lists
from app.db.models import ProfileData

CV_LIMIT = 9000
INSTRUCTIONS = (
    "You read a CV and extract the candidate's profile. Reply with only a JSON object: "
    '{"full_name": <string>, "email": <string>, "phone": <string or "">, '
    '"location": <string or "">, '
    '"summary": <two sentences describing the candidate, using only facts in the CV>, '
    '"skills": [<technical and professional skills named in the CV, one tool per item>], '
    '"target_roles": [<job titles the candidate is suited to, based on the CV>], '
    '"target_locations": [<cities or regions the CV suggests, or []>]}. '
    "Use an empty string or list when the CV does not say. Never invent facts."
)


class ProfileParser(Protocol):
    def parse(self, cv_text: str) -> ProfileData: ...


class AiProfileParser:
    def __init__(self, ai: TaskAi) -> None:
        self._ai = ai

    def parse(self, cv_text: str) -> ProfileData:
        request = AiRequest(TaskType.CV_PARSING, INSTRUCTIONS, f"CV\n{cv_text[:CV_LIMIT]}")
        profile = self._ai.complete_structured(request, ProfileData)
        skills = add_listed_skills(split_skill_lists(profile.skills), cv_text)
        return profile.model_copy(update={"skills": skills})
