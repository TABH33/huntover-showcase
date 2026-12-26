from threading import Lock

from app.db.models import current_time
from app.modules.pipeline.schemas import PipelineReport, PipelineState, PipelineStatus


class PipelineStatusBoard:
    """Progress of each user's latest run; held in memory because a run lasts minutes."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._by_user: dict[int, PipelineStatus] = {}

    def read(self, user_id: int) -> PipelineStatus:
        with self._lock:
            return self._by_user.get(user_id, PipelineStatus()).model_copy(deep=True)

    def try_start(self, user_id: int) -> bool:
        with self._lock:
            if self._by_user.get(user_id, PipelineStatus()).state == PipelineState.RUNNING:
                return False
            status = PipelineStatus(state=PipelineState.RUNNING, started_at=current_time())
            self._by_user[user_id] = status
            return True

    def update(self, user_id: int, step: str, report: PipelineReport) -> None:
        with self._lock:
            status = self._by_user[user_id]
            status.step, status.report = step, report.model_copy(deep=True)

    def finish(self, user_id: int, report: PipelineReport, error: str = "") -> None:
        with self._lock:
            status = self._by_user[user_id]
            status.state = PipelineState.FAILED if error else PipelineState.DONE
            status.report, status.error = report, error
            status.step, status.finished_at = "", current_time()
