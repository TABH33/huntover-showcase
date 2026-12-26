from datetime import UTC, datetime, timedelta
from typing import Protocol

from sqlmodel import Session, select

from app.adapters.email_classification import EmailClassification
from app.adapters.mailbox import MailMessage
from app.db.models import (
    MailAuthorization,
    MailConnection,
    ProcessedMessage,
    ReviewEmail,
    current_time,
)
from app.modules.email_watcher.schemas import PendingAuthorization, ReviewItem, StoredConnection

AUTHORIZATION_LIFETIME = timedelta(minutes=15)


class ConnectionStore(Protocol):
    def find(self, provider: str) -> StoredConnection | None: ...

    def save(self, provider: str, encrypted_token: str) -> None: ...

    def mark_synced(self, provider: str, moment: datetime) -> None: ...


class AuthorizationStore(Protocol):
    def save(self, state: str, pending: PendingAuthorization) -> None: ...

    def take(self, state: str) -> PendingAuthorization | None: ...


class MailLedger(Protocol):
    def is_processed(self, provider: str, message_id: str) -> bool: ...

    def mark_processed(self, provider: str, message_id: str) -> None: ...

    def processed_ids(self, provider: str) -> frozenset[str]: ...

    def add_review(
        self, provider: str, message: MailMessage, classification: EmailClassification
    ) -> None: ...

    def list_review(self) -> list[ReviewItem]: ...

    def remove_review(self, item_id: int) -> None: ...


class SqlConnectionStore:
    def __init__(self, session: Session, user_id: int) -> None:
        self._session = session
        self._user_id = user_id

    def find(self, provider: str) -> StoredConnection | None:
        row = self._find_row(provider)
        if row is None:
            return None
        return StoredConnection(row.encrypted_token, as_utc_or_none(row.last_synced_at))

    def save(self, provider: str, encrypted_token: str) -> None:
        row = self._find_row(provider)
        if row is None:
            row = MailConnection(
                user_id=self._user_id, provider=provider, encrypted_token=encrypted_token
            )
        row.encrypted_token = encrypted_token
        self._session.add(row)
        self._session.commit()

    def mark_synced(self, provider: str, moment: datetime) -> None:
        row = self._find_row(provider)
        if row is None:
            return
        row.last_synced_at = moment
        self._session.add(row)
        self._session.commit()

    def _find_row(self, provider: str) -> MailConnection | None:
        return self._session.exec(
            select(MailConnection).where(
                MailConnection.user_id == self._user_id, MailConnection.provider == provider
            )
        ).first()


class SqlAuthorizationStore:
    def __init__(self, session: Session, user_id: int) -> None:
        self._session = session
        self._user_id = user_id

    def save(self, state: str, pending: PendingAuthorization) -> None:
        self._session.add(
            MailAuthorization(
                state=state, user_id=self._user_id, provider=pending.provider, data=pending.data
            )
        )
        self._session.commit()

    def take(self, state: str) -> PendingAuthorization | None:
        row = self._session.get(MailAuthorization, state)
        if row is None or row.user_id != self._user_id:
            return None
        self._session.delete(row)
        self._session.commit()
        if as_utc(row.created_at) < current_time() - AUTHORIZATION_LIFETIME:
            return None
        return PendingAuthorization(row.provider, row.data)


def find_authorization_owner(session: Session, state: str) -> int | None:
    row = session.get(MailAuthorization, state)
    return None if row is None else row.user_id


class SqlMailLedger:
    def __init__(self, session: Session, user_id: int) -> None:
        self._session = session
        self._user_id = user_id

    def is_processed(self, provider: str, message_id: str) -> bool:
        found = self._session.exec(
            select(ProcessedMessage.id).where(
                ProcessedMessage.user_id == self._user_id,
                ProcessedMessage.provider == provider,
                ProcessedMessage.message_id == message_id,
            )
        ).first()
        return found is not None

    def processed_ids(self, provider: str) -> frozenset[str]:
        rows = self._session.exec(
            select(ProcessedMessage.message_id).where(
                ProcessedMessage.user_id == self._user_id, ProcessedMessage.provider == provider
            )
        )
        return frozenset(rows)

    def mark_processed(self, provider: str, message_id: str) -> None:
        self._session.add(
            ProcessedMessage(user_id=self._user_id, provider=provider, message_id=message_id)
        )
        self._session.commit()

    def add_review(
        self, provider: str, message: MailMessage, classification: EmailClassification
    ) -> None:
        self._session.add(
            ReviewEmail(
                user_id=self._user_id,
                provider=provider,
                message_id=message.message_id,
                sender=message.sender,
                subject=message.subject,
                excerpt=message.excerpt,
                category=classification.category,
                company_hint=classification.company,
                role_hint=classification.role,
                job_url=classification.job_url,
                received_at=message.received_at,
            )
        )
        self._session.commit()

    def list_review(self) -> list[ReviewItem]:
        rows = self._session.exec(
            select(ReviewEmail)
            .where(ReviewEmail.user_id == self._user_id)
            .order_by(ReviewEmail.received_at.desc())
        )
        return [ReviewItem.model_validate(row, from_attributes=True) for row in rows]

    def remove_review(self, item_id: int) -> None:
        row = self._session.get(ReviewEmail, item_id)
        if row is None or row.user_id != self._user_id:
            return
        self._session.delete(row)
        self._session.commit()


def as_utc(moment: datetime) -> datetime:
    return moment.replace(tzinfo=UTC) if moment.tzinfo is None else moment


def as_utc_or_none(moment: datetime | None) -> datetime | None:
    return None if moment is None else as_utc(moment)
