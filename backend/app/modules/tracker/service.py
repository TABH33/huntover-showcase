from datetime import datetime

from app.core.errors import ApplicationNotFoundError
from app.db.models import ApplicationStatus
from app.modules.tracker.duplicates import duplicate_groups, fill_gaps, pick_survivor
from app.modules.tracker.repository import ApplicationRepository
from app.modules.tracker.schemas import (
    ApplicationEdit,
    NewApplication,
    ReplyEvent,
    StatusEvent,
    StatusUpdate,
    TrackedApplication,
)


def flagged_first(applications: list[TrackedApplication]) -> list[TrackedApplication]:
    flagged = [item for item in applications if item.employer_activity_at is not None]
    flagged.sort(key=lambda item: item.employer_activity_at, reverse=True)
    return flagged + [item for item in applications if item.employer_activity_at is None]


class TrackerService:
    def __init__(self, repository: ApplicationRepository) -> None:
        self._repository = repository

    def record_application(self, new: NewApplication) -> TrackedApplication:
        return self._repository.create(new)

    def get_application(self, application_id: int) -> TrackedApplication:
        application = self._repository.find(application_id)
        if application is None:
            raise ApplicationNotFoundError(application_id)
        return application

    def list_applications(self, status: ApplicationStatus | None) -> list[TrackedApplication]:
        if status is None:
            return flagged_first(self._repository.list_all())
        return flagged_first(self._repository.list_with_status(status))

    def change_status(self, application_id: int, update: StatusUpdate) -> None:
        self.get_application(application_id)
        self._repository.update_status(application_id, update)

    def edit_application(self, application_id: int, edit: ApplicationEdit) -> None:
        self.get_application(application_id)
        self._repository.update_details(application_id, edit)

    def merge_duplicates(self) -> int:
        """Folds copies for one job into the earliest application; returns how many went."""
        removed = 0
        for group in duplicate_groups(self._repository.list_all()):
            survivor = pick_survivor(group)
            copies = [item for item in group if item.id != survivor.id]
            self._repository.update_details(survivor.id, fill_gaps(survivor, copies))
            for copy in copies:
                self._repository.delete(copy.id)
                removed += 1
        return removed

    def remove_application(self, application_id: int) -> None:
        self.get_application(application_id)
        self._repository.delete(application_id)

    def list_history(self, application_id: int) -> list[StatusEvent]:
        self.get_application(application_id)
        return self._repository.list_events(application_id)

    def list_replies_since(self, since: datetime) -> list[ReplyEvent]:
        return self._repository.list_replies_since(since)
