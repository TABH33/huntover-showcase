from pathlib import PurePath

from app.core.assisted_apply import assisted_apply_url, split_name
from app.core.names import display_name
from app.modules.assist.schemas import ApplicantFields, AssistPack
from app.modules.documents import DocumentService
from app.modules.inbox import InboxService
from app.modules.profile import ProfileService


class AssistService:
    """Everything the browser extension needs to fill one application form."""

    def __init__(
        self, profiles: ProfileService, jobs: InboxService, documents: DocumentService
    ) -> None:
        self._profiles = profiles
        self._jobs = jobs
        self._documents = documents

    def pack(self, job_id: int) -> AssistPack:
        job = self._jobs.get_job(job_id)
        profile = self._profiles.get_profile()
        letter = self._latest_letter(job_id)
        return AssistPack(
            job_id=job.id,
            title=job.title,
            company=job.company,
            apply_url=assisted_apply_url(job.url, job.id),
            applicant=self._applicant(profile),
            cover_letter=letter.text if letter else "",
            cover_letter_file_url=f"/jobs/{job.id}/cover-letter/file" if letter else "",
            cv_url="/assist/cv" if profile.cv_file else "",
            cv_filename=cv_filename(profile.full_name, profile.cv_file),
        )

    def _latest_letter(self, job_id: int):
        written = [
            letter
            for letter in self._documents.list_letters(job_id)
            if letter.text_deleted_at is None
        ]
        return written[-1] if written else None

    @staticmethod
    def _applicant(profile) -> ApplicantFields:
        first, last = split_name(profile.full_name)
        return ApplicantFields(
            first_name=first,
            last_name=last,
            full_name=display_name(profile.full_name),
            email=profile.email,
            phone=profile.phone,
            location=profile.location,
            linkedin=web_address(profile.linkedin),
            github=web_address(profile.github),
            portfolio=web_address(profile.portfolio),
        )


def web_address(link: str) -> str:
    link = link.strip()
    return link if not link or link.startswith(("http://", "https://")) else f"https://{link}"


def cv_filename(full_name: str, stored_name: str) -> str:
    if not stored_name:
        return ""
    return f"{display_name(full_name).replace(' ', '_')}_CV{PurePath(stored_name).suffix.lower()}"
