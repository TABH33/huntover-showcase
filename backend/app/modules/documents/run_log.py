import logging
from typing import Protocol

from sqlmodel import Session, select

from app.db.models import LetterRun
from app.modules.ai import UsageGuard
from app.modules.documents.schemas import LetterRunRecord, PremiumTotals

logger = logging.getLogger(__name__)


class PremiumMeter(Protocol):
    def totals(self) -> PremiumTotals: ...


class LetterRunLog(Protocol):
    def record(self, run: LetterRunRecord) -> None: ...

    def last(self) -> LetterRunRecord | None: ...


class GuardPremiumMeter:
    def __init__(self, guard: UsageGuard) -> None:
        self._guard = guard

    def totals(self) -> PremiumTotals:
        today = self._guard.summarize().today
        return PremiumTotals(calls=today.calls, tokens=today.tokens)


class NoPremiumMeter:
    def totals(self) -> PremiumTotals:
        return PremiumTotals(calls=0, tokens=0)


class NoLetterRunLog:
    def record(self, run: LetterRunRecord) -> None:
        return None

    def last(self) -> LetterRunRecord | None:
        return None


class SqlLetterRunLog:
    def __init__(self, session: Session, user_id: int) -> None:
        self._session = session
        self._user_id = user_id

    def record(self, run: LetterRunRecord) -> None:
        row = LetterRun(
            user_id=self._user_id,
            started_at=run.started_at,
            batch_size=run.batch_size,
            calls=run.calls,
            tokens=run.tokens,
            letters=run.letters,
        )
        self._session.add(row)
        self._session.commit()
        logger.info(
            "Letter run: %s calls, %s tokens, %s letters, %s tokens per letter (batch size %s)",
            run.calls,
            run.tokens,
            run.letters,
            run.tokens_per_letter,
            run.batch_size,
        )

    def last(self) -> LetterRunRecord | None:
        row = self._session.exec(
            select(LetterRun)
            .where(LetterRun.user_id == self._user_id)
            .order_by(LetterRun.id.desc())
        ).first()
        return LetterRunRecord.model_validate(row, from_attributes=True) if row else None
