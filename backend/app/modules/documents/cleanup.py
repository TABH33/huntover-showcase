from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from app.db.models import ApplicationStatus
from app.modules.documents.repository import LetterRepository
from app.modules.documents.schemas import CleanupReport, LetterRecord
from app.modules.tracker import TrackedApplication, TrackerService

ENDED = (ApplicationStatus.REJECTED, ApplicationStatus.CLOSED, ApplicationStatus.WITHDRAWN)


@dataclass(frozen=True)
class DocumentRules:
    directory: Path
    file_days: int
    retention_days: int


class DocumentCleanup:
    """Word files are throw-away copies; letter text outlives an ended application by a while."""

    def __init__(self, letters: LetterRepository, tracker: TrackerService, rules: DocumentRules):
        self._letters = letters
        self._tracker = tracker
        self._rules = rules

    def run(self, now: datetime) -> CleanupReport:
        applications = {item.job_id: item for item in self._tracker.list_applications(None)}
        return CleanupReport(
            files_removed=self._remove_files(applications, now),
            letters_cleared=self._clear_old_text(applications, now),
        )

    def _remove_files(self, applications: dict[int, TrackedApplication], now: datetime) -> int:
        removed = 0
        for letter in self._letters.list_with_files():
            path = self._rules.directory / letter.file_name
            if not path.exists():
                self._letters.set_file_name(letter.id, "")
            elif self._is_submitted(applications.get(letter.job_id)) or self._is_stale(path, now):
                path.unlink()
                self._letters.set_file_name(letter.id, "")
                removed += 1
        return removed

    def _clear_old_text(self, applications: dict[int, TrackedApplication], now: datetime) -> int:
        cleared = 0
        cutoff = now - timedelta(days=self._rules.retention_days)
        for job_id, application in applications.items():
            if application.status in ENDED and self._ended_before(application, cutoff):
                cleared += self._letters.clear_text(job_id, now)
        return cleared

    def _ended_before(self, application: TrackedApplication, cutoff: datetime) -> bool:
        history = self._tracker.list_history(application.id)
        return bool(history) and history[-1].created_at <= cutoff

    def _is_stale(self, path: Path, now: datetime) -> bool:
        age = now.timestamp() - path.stat().st_mtime
        return age > timedelta(days=self._rules.file_days).total_seconds()

    @staticmethod
    def _is_submitted(application: TrackedApplication | None) -> bool:
        return application is not None and application.status != ApplicationStatus.NEEDS_ACTION


__all__ = ["DocumentCleanup", "DocumentRules", "LetterRecord"]
