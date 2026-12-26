import logging
from typing import Protocol

logger = logging.getLogger(__name__)


class UserNotifier(Protocol):
    def notify(self, message: str) -> None: ...


class LoggingNotifier:
    def __init__(self, user_id: int) -> None:
        self._user_id = user_id

    def notify(self, message: str) -> None:
        logger.warning("Notice for user %s: %s", self._user_id, message)
