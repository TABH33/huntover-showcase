from app.db.models import current_time
from app.modules.autopilot.repository import AutopilotStore
from app.modules.autopilot.schemas import AutopilotStatus


class AutopilotSwitch:
    """Pausing stops the daily pipeline, letters, resolver and email dispatch until resumed."""

    def __init__(self, store: AutopilotStore) -> None:
        self._store = store

    def status(self) -> AutopilotStatus:
        return self._store.read()

    def is_paused(self) -> bool:
        return self._store.read().paused

    def pause(self) -> AutopilotStatus:
        if not self.is_paused():
            self._store.save_paused(current_time())
        return self.status()

    def resume(self) -> AutopilotStatus:
        self._store.clear()
        return self.status()
