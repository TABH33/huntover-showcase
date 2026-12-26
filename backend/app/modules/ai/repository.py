from datetime import UTC, datetime

from sqlalchemy import func
from sqlmodel import Session, select

from app.core.ai import TaskType
from app.db.models import PremiumPause, QueuedPremiumTask, UsageRecord
from app.modules.ai.usage import QueuedTask, UsageEntry, UsageRow, UsageTotals


class SqlUsageRepository:
    def __init__(self, session: Session, user_id: int) -> None:
        self._session = session
        self._user_id = user_id

    def add_entry(self, entry: UsageEntry) -> None:
        self._session.add(
            UsageRecord(
                user_id=self._user_id,
                provider=entry.provider,
                task=entry.task,
                input_tokens=entry.usage.input_tokens,
                output_tokens=entry.usage.output_tokens,
                cache_read_tokens=entry.usage.cache_read_tokens,
                cost_aud=entry.cost_aud,
            )
        )
        self._session.commit()

    def totals_since(self, since: datetime) -> UsageTotals:
        query = select(
            func.count(UsageRecord.id),
            func.coalesce(func.sum(UsageRecord.input_tokens + UsageRecord.output_tokens), 0),
            func.coalesce(func.sum(UsageRecord.cost_aud), 0.0),
            func.coalesce(func.sum(UsageRecord.cache_read_tokens), 0),
        ).where(UsageRecord.user_id == self._user_id, UsageRecord.created_at >= since)
        calls, tokens, cost_aud, cache_reads = self._session.exec(query).one()
        return UsageTotals(calls, tokens, cost_aud, cache_read_tokens=cache_reads)

    def list_rows_since(self, since: datetime) -> list[UsageRow]:
        rows = self._session.exec(
            select(UsageRecord).where(
                UsageRecord.user_id == self._user_id, UsageRecord.created_at >= since
            )
        )
        return [
            UsageRow(as_utc(row.created_at), row.input_tokens + row.output_tokens, row.cost_aud)
            for row in rows
        ]

    def find_pause(self) -> datetime | None:
        pause = self._session.get(PremiumPause, self._user_id)
        return None if pause is None else as_utc(pause.resume_at)

    def save_pause(self, resume_at: datetime) -> None:
        self._session.merge(PremiumPause(user_id=self._user_id, resume_at=resume_at))
        self._session.commit()

    def add_queued_task(self, task: QueuedTask) -> None:
        self._session.add(
            QueuedPremiumTask(
                user_id=self._user_id,
                task=task.task,
                subject=task.subject,
                retry_after=task.retry_after,
            )
        )
        self._session.commit()

    def list_queued_tasks(self) -> list[QueuedTask]:
        rows = self._session.exec(
            select(QueuedPremiumTask)
            .where(QueuedPremiumTask.user_id == self._user_id)
            .order_by(QueuedPremiumTask.id)
        )
        return [
            QueuedTask(TaskType(row.task), row.subject, as_utc(row.retry_after)) for row in rows
        ]


def as_utc(moment: datetime) -> datetime:
    return moment.replace(tzinfo=UTC) if moment.tzinfo is None else moment
