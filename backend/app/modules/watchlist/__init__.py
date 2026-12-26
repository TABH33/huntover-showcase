from app.modules.watchlist.detection import slug_candidates
from app.modules.watchlist.discovery import (
    BoardDiscovery,
    DiscoveryParts,
    SqlDiscoveryLog,
)
from app.modules.watchlist.employers import AUSTRALIAN_EMPLOYERS
from app.modules.watchlist.repository import SqlWatchlistRepository, WatchlistRepository
from app.modules.watchlist.schemas import (
    DiscoveryReport,
    FetchReport,
    NewWatchedCompany,
    SeedReport,
    WatchedCompanyRecord,
)
from app.modules.watchlist.service import WatchlistService

__all__ = [
    "AUSTRALIAN_EMPLOYERS",
    "BoardDiscovery",
    "DiscoveryParts",
    "DiscoveryReport",
    "SqlDiscoveryLog",
    "FetchReport",
    "NewWatchedCompany",
    "SeedReport",
    "SqlWatchlistRepository",
    "WatchedCompanyRecord",
    "WatchlistRepository",
    "WatchlistService",
    "slug_candidates",
]
