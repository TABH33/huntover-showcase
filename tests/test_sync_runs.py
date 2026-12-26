from app.core.errors import AiUnavailableError
from app.modules.email_watcher import SyncReport
from app.modules.scheduler import RunStatus, SyncRunExecutor


class RecordingStore:
    def __init__(self) -> None:
        self.statuses: list[RunStatus] = []
        self.report = SyncReport()
        self.error = ""

    def save_progress(self, run_id: str, status: RunStatus, report: SyncReport) -> None:
        self.statuses.append(status)
        self.report = report

    def save_failure(self, run_id: str, error: str) -> None:
        self.statuses.append(RunStatus.FAILED)
        self.error = error


class StubSync:
    def __init__(self, failure: Exception | None = None) -> None:
        self._failure = failure

    def sync(self, on_progress) -> SyncReport:
        if self._failure is not None:
            raise self._failure
        on_progress(SyncReport(fetched=2))
        return SyncReport(fetched=2, updated=1)


def test_a_finished_run_reports_progress_then_done() -> None:
    store = RecordingStore()

    SyncRunExecutor(store, StubSync()).execute("run-1")

    assert store.statuses == [RunStatus.RUNNING, RunStatus.DONE]
    assert store.report.updated == 1


def test_a_run_that_cannot_start_is_recorded_as_failed() -> None:
    store = RecordingStore()

    SyncRunExecutor(store, StubSync(AiUnavailableError("model down"))).execute("run-1")

    assert store.statuses == [RunStatus.FAILED]
    assert "model down" in store.error
