from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from app.adapters.cv_files import read_cv_text
from app.adapters.cv_store import CvStore
from app.adapters.profile_parsing import ProfileParser
from app.core.errors import ProfileNotFoundError
from app.db.models import ProfileData
from app.modules.background import BackgroundTask
from app.modules.profile.repository import ProfileRepository

OWNER_FACTS = (
    "linkedin",
    "work_rights",
    "has_full_work_rights",
    "is_citizen_or_resident",
    "sponsorship_answer",
)


StepListener = Callable[[str], None]


def ignore_step(step: str) -> None:
    """Default listener for callers that do not show progress."""


@dataclass(frozen=True)
class CvUpload:
    user_id: int
    filename: str
    data: bytes


class CvLauncher(Protocol):
    def import_cv(self, upload: CvUpload) -> BackgroundTask:
        """Starts reading a first CV in the background."""
        ...

    def replace_cv(self, upload: CvUpload) -> BackgroundTask:
        """Starts swapping the CV in the background."""
        ...


class ProfileService:
    def __init__(self, repository: ProfileRepository) -> None:
        self._repository = repository

    def get_profile(self) -> ProfileData:
        profile = self._repository.find()
        if profile is None:
            raise ProfileNotFoundError
        return profile

    def save_profile(self, data: ProfileData) -> None:
        self._repository.save(self._keep_cv_file(data))

    def _keep_cv_file(self, data: ProfileData) -> ProfileData:
        existing = self._repository.find()
        if existing is None:
            return data
        previous = data.previous_cv_file or existing.previous_cv_file
        if data.cv_file:
            return data.model_copy(update={"previous_cv_file": previous})
        return data.model_copy(update={"cv_file": existing.cv_file, "previous_cv_file": previous})


class ProfileImportService:
    """Upload -> text -> parsed profile, saved so the owner can edit it."""

    def __init__(self, parser: ProfileParser, profiles: ProfileService, store: CvStore) -> None:
        self._parser = parser
        self._profiles = profiles
        self._store = store

    def import_cv(self, upload: CvUpload, progress: StepListener = ignore_step) -> ProfileData:
        cv_text = self._read(upload, progress)
        parsed = self._parse(cv_text, progress)
        original = self._store.save(upload.user_id, upload.filename, upload.data)
        fields = {"background": cv_text, "cv_file": original}
        profile = self._keep_owner_facts(parsed.model_copy(update=fields))
        progress("Saving the profile")
        self._profiles.save_profile(profile)
        return profile

    def replace_cv(self, upload: CvUpload, progress: StepListener = ignore_step) -> ProfileData:
        """Swap the CV and re-read skills; everything else the owner edited stays as it is."""
        cv_text = self._read(upload, progress)
        parsed = self._parse(cv_text, progress)
        existing = self._profiles.get_profile()
        stored = self._store.save(upload.user_id, upload.filename, upload.data)
        previous = existing.cv_file if existing.cv_file != stored else existing.previous_cv_file
        profile = existing.model_copy(
            update={
                "skills": parsed.skills,
                "summary": parsed.summary or existing.summary,
                "background": cv_text,
                "cv_file": stored,
                "previous_cv_file": previous,
            }
        )
        progress("Saving the profile")
        self._profiles.save_profile(profile)
        return profile

    @staticmethod
    def _read(upload: CvUpload, progress: StepListener) -> str:
        progress("Reading the file")
        return read_cv_text(upload.filename, upload.data)

    def _parse(self, cv_text: str, progress: StepListener) -> ProfileData:
        progress("Extracting skills with the local model (a few minutes on CPU)")
        return self._parser.parse(cv_text)

    def _keep_owner_facts(self, parsed: ProfileData) -> ProfileData:
        try:
            existing = self._profiles.get_profile()
        except ProfileNotFoundError:
            return parsed
        return parsed.model_copy(update={name: getattr(existing, name) for name in OWNER_FACTS})
