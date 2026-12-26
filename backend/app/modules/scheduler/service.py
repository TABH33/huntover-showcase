from typing import Protocol

from app.core.errors import HuntOverError, SyncRunNotFoundError
from app.modules.email_watcher import SyncReport, SyncService
from app.modules.scheduler.repository import SyncRunStore
from app.modules.scheduler.schemas import RunStatus, SyncRunView


class RunLauncher(Protocol):
    def launch(self, run_id: str, max_messages: int | None) -> None: ...


class SyncJobService:
    def __init__(self, store: SyncRunStore, launcher: RunLauncher) -> None:
        self._store = store
        self._launcher = launcher

    def start(self, max_messages: int | None = None) -> SyncRunView:
        active = self._store.find_active()
        if active is not None:
            return active
        run = self._store.create()
        self._launcher.launch(run.id, max_messages)
        return run

    def get(self, run_id: str) -> SyncRunView:
        run = self._store.find(run_id)
        if run is None:
            raise SyncRunNotFoundError(run_id)
        return run


class SyncRunExecutor:
    def __init__(self, store: SyncRunStore, sync: SyncService) -> None:
        self._store = store
        self._sync = sync

    def execute(self, run_id: str) -> None:
        def record(report: SyncReport) -> None:
            self._store.save_progress(run_id, RunStatus.RUNNING, report)

        try:
            report = self._sync.sync(record)
        except HuntOverError as error:
            self._store.save_failure(run_id, str(error))
            return
        self._store.save_progress(run_id, RunStatus.DONE, report)
