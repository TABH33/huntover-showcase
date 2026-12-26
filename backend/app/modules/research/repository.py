from datetime import datetime
from typing import Protocol

from sqlmodel import Session, select

from app.adapters.company_research import CompanyResearch
from app.db.models import CompanyResearchRecord


class ResearchCache(Protocol):
    def find_since(self, company_key: str, since: datetime) -> CompanyResearch | None: ...

    def save(self, company_key: str, research: CompanyResearch, moment: datetime) -> None: ...


class SqlResearchCache:
    def __init__(self, session: Session, user_id: int) -> None:
        self._session = session
        self._user_id = user_id

    def find_since(self, company_key: str, since: datetime) -> CompanyResearch | None:
        row = self._session.exec(
            select(CompanyResearchRecord)
            .where(
                CompanyResearchRecord.user_id == self._user_id,
                CompanyResearchRecord.company_key == company_key,
                CompanyResearchRecord.fetched_at >= since,
            )
            .order_by(CompanyResearchRecord.fetched_at.desc())
        ).first()
        return None if row is None else CompanyResearch.model_validate_json(row.payload)

    def save(self, company_key: str, research: CompanyResearch, moment: datetime) -> None:
        domain = research.website.removeprefix("https://").removeprefix("http://")
        self._session.add(
            CompanyResearchRecord(
                user_id=self._user_id,
                company_key=company_key,
                domain=domain,
                payload=research.model_dump_json(),
                fetched_at=moment,
            )
        )
        self._session.commit()
