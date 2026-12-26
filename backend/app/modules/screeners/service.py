import re
from enum import StrEnum

from pydantic import BaseModel

from app.db.models import ProfileData
from app.modules.profile import ProfileService

YES = "Yes"
NO = "No"


class QuestionTopic(StrEnum):
    WORK_RIGHTS = "work_rights"
    CITIZENSHIP = "citizenship"
    SPONSORSHIP = "sponsorship"
    OTHER_VISA = "other_visa"


TOPIC_PATTERNS = {
    QuestionTopic.WORK_RIGHTS: re.compile(
        r"work rights|right to work|(legally|authori[sz]ed|entitled|eligible).{0,30}\bwork", re.I
    ),
    QuestionTopic.CITIZENSHIP: re.compile(r"citizen|permanent resident|\bPR\b", re.I),
    QuestionTopic.SPONSORSHIP: re.compile(r"sponsor", re.I),
    QuestionTopic.OTHER_VISA: re.compile(r"visa|immigration|residen(cy|t)|\b4[89]\d\b", re.I),
}


class ScreenerAnswer(BaseModel):
    question: str
    answer: str
    answered: bool
    needs_review: bool
    reason: str = ""


class ScreenerService:
    """Work-rights screeners come from the profile; other visa questions are flagged."""

    def __init__(self, profiles: ProfileService) -> None:
        self._profiles = profiles

    def answer(self, question: str) -> ScreenerAnswer:
        topics = [topic for topic, pattern in TOPIC_PATTERNS.items() if pattern.search(question)]
        profile = self._profiles.get_profile()
        specific = [topic for topic in topics if topic != QuestionTopic.OTHER_VISA]
        if len(specific) == 1:
            reply = self._reply_for(specific[0], profile)
            if reply:
                return ScreenerAnswer(
                    question=question, answer=reply, answered=True, needs_review=False
                )
        if topics:
            return flag_for_review(
                question, "A visa or work-rights question the rules do not cover"
            )
        return ScreenerAnswer(question=question, answer="", answered=False, needs_review=False)

    @staticmethod
    def _reply_for(topic: QuestionTopic, profile: ProfileData) -> str:
        if topic == QuestionTopic.WORK_RIGHTS and profile.has_full_work_rights:
            return YES
        if topic == QuestionTopic.CITIZENSHIP and not profile.is_citizen_or_resident:
            return NO
        if topic == QuestionTopic.SPONSORSHIP:
            return profile.sponsorship_answer
        return ""


def flag_for_review(question: str, reason: str) -> ScreenerAnswer:
    return ScreenerAnswer(
        question=question, answer="", answered=False, needs_review=True, reason=reason
    )
