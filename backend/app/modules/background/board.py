import uuid
from threading import Lock

from app.db.models import current_time
from app.modules.background.schemas import BackgroundTask, TaskState

KEPT_PER_USER = 10


class TaskBoard:
    """Progress of slow work started from the API; in memory because tasks last minutes."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._by_user: dict[int, list[BackgroundTask]] = {}

    def start(self, user_id: int, kind: str, label: str) -> BackgroundTask:
        task = BackgroundTask(
            id=uuid.uuid4().hex, kind=kind, label=label, started_at=current_time(), step="Queued"
        )
        with self._lock:
            tasks = [task, *self._by_user.get(user_id, [])]
            self._by_user[user_id] = tasks[:KEPT_PER_USER]
        return task.model_copy()

    def update(self, user_id: int, task_id: str, step: str) -> None:
        with self._lock:
            self._find(user_id, task_id).step = step

    def finish(self, user_id: int, task_id: str, error: str = "") -> None:
        with self._lock:
            task = self._find(user_id, task_id)
            task.state = TaskState.FAILED if error else TaskState.DONE
            task.error, task.step, task.finished_at = error, "", current_time()

    def list(self, user_id: int) -> list[BackgroundTask]:
        with self._lock:
            return [task.model_copy() for task in self._by_user.get(user_id, [])]

    def _find(self, user_id: int, task_id: str) -> BackgroundTask:
        return next(task for task in self._by_user[user_id] if task.id == task_id)
