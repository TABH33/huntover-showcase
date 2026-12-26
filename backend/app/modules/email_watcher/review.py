from app.modules.email_watcher.repository import MailLedger
from app.modules.email_watcher.schemas import ReviewItem


class ReviewQueue:
    def __init__(self, ledger: MailLedger) -> None:
        self._ledger = ledger

    def list_items(self) -> list[ReviewItem]:
        return self._ledger.list_review()

    def dismiss(self, item_id: int) -> None:
        self._ledger.remove_review(item_id)
