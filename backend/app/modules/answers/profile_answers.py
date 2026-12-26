from enum import StrEnum

from app.core.errors import ProfileNotFoundError
from app.db.models import ProfileData
from app.modules.answers.schemas import ProfileAnswer, ProfileAnswerKind
from app.modules.profile import ProfileService
from app.modules.screeners import ScreenerAnswer, ScreenerService

YES = "Yes"
NO = "No"


class ProfileField(StrEnum):
    WORK_RIGHTS = "has_full_work_rights"
    CITIZENSHIP = "is_citizen_or_resident"
    SPONSORSHIP = "sponsorship_answer"


QUESTIONS = {
    ProfileField.WORK_RIGHTS: "Do you have the right to work in Australia?",
    ProfileField.CITIZENSHIP: "Are you an Australian citizen or permanent resident?",
    ProfileField.SPONSORSHIP: "Will you now or in the future require visa sponsorship?",
}
YES_NO_FIELDS = (ProfileField.WORK_RIGHTS, ProfileField.CITIZENSHIP)


class ProfileAnswerBook:
    """The screener answers that live in the profile, readable and editable in one place."""

    def __init__(self, profiles: ProfileService, screeners: ScreenerService) -> None:
        self._profiles = profiles
        self._screeners = screeners

    def screen(self, question: str) -> ScreenerAnswer:
        return self._screeners.answer(question)

    def read(self) -> list[ProfileAnswer]:
        try:
            profile = self._profiles.get_profile()
        except ProfileNotFoundError:
            return []
        return [self._present(field, profile) for field in ProfileField]

    def change(self, field: ProfileField, answer: str) -> ProfileAnswer:
        profile = self._profiles.get_profile()
        value = answer.strip() == YES if field in YES_NO_FIELDS else answer.strip()
        changed = profile.model_copy(update={field.value: value})
        self._profiles.save_profile(changed)
        return self._present(field, changed)

    @staticmethod
    def _present(field: ProfileField, profile: ProfileData) -> ProfileAnswer:
        value = getattr(profile, field.value)
        is_choice = field in YES_NO_FIELDS
        return ProfileAnswer(
            field=field.value,
            question=QUESTIONS[field],
            answer=(YES if value else NO) if is_choice else value,
            kind=ProfileAnswerKind.CHOICE if is_choice else ProfileAnswerKind.TEXT,
        )
