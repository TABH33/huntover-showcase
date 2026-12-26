from typing import Any, Protocol

from sqlmodel import Session, select

from app.db.models import EmailAuditRecord, OutboundEmail
from app.modules.emailing.schemas import (
    AuditEntry,
    NewOutbound,
    OutboundRecord,
)


class OutboxRepository(Protocol):
    def add(self, new: NewOutbound) -> OutboundRecord: ...

    def find(self, outbound_id: int) -> OutboundRecord | None: ...

    def list_all(self) -> list[OutboundRecord]: ...

    def update(self, outbound_id: int, changes: dict[str, Any]) -> OutboundRecord: ...

    def add_audit(self, outbound_id: int, event: str, detail: str = "") -> None: ...

    def list_audit(self, outbound_id: int) -> list[AuditEntry]: ...


class SqlOutboxRepository:
    def __init__(self, session: Session, user_id: int) -> None:
        self._session = session
        self._user_id = user_id

    def add(self, new: NewOutbound) -> OutboundRecord:
        row = OutboundEmail(user_id=self._user_id, **new.model_dump())
        row.status = new.status.value
        row.kind = new.kind.value
        self._session.add(row)
        self._session.commit()
        return self._present(row)

    def find(self, outbound_id: int) -> OutboundRecord | None:
        row = self._owned().where(OutboundEmail.id == outbound_id)
        found = self._session.exec(row).first()
        return None if found is None else self._present(found)

    def list_all(self) -> list[OutboundRecord]:
        rows = self._session.exec(self._owned().order_by(OutboundEmail.created_at.desc()))
        return [self._present(row) for row in rows]

    def update(self, outbound_id: int, changes: dict[str, Any]) -> OutboundRecord:
        row = self._session.exec(self._owned().where(OutboundEmail.id == outbound_id)).one()
        values = {key: getattr(value, "value", value) for key, value in changes.items()}
        row.sqlmodel_update(values)
        self._session.add(row)
        self._session.commit()
        return self._present(row)

    def add_audit(self, outbound_id: int, event: str, detail: str = "") -> None:
        self._session.add(
            EmailAuditRecord(
                user_id=self._user_id, outbound_id=outbound_id, event=event, detail=detail
            )
        )
        self._session.commit()

    def list_audit(self, outbound_id: int) -> list[AuditEntry]:
        rows = self._session.exec(
            select(EmailAuditRecord)
            .where(
                EmailAuditRecord.user_id == self._user_id,
                EmailAuditRecord.outbound_id == outbound_id,
            )
            .order_by(EmailAuditRecord.created_at)
        )
        return [AuditEntry.model_validate(row, from_attributes=True) for row in rows]

    def _owned(self):
        return select(OutboundEmail).where(OutboundEmail.user_id == self._user_id)

    @staticmethod
    def _present(row: OutboundEmail) -> OutboundRecord:
        return OutboundRecord.model_validate(row, from_attributes=True)
