from dataclasses import dataclass, field

from app.modules.digest import Digest
from app.modules.rescore import RescoreSummary


@dataclass(frozen=True)
class ReportFacts:
    digest: Digest
    emails_waiting: int
    failures: list[str] = field(default_factory=list)
    rescore: RescoreSummary | None = None
