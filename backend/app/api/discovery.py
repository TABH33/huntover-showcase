from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.identity import CurrentUserId, SessionDependency
from app.core.config import load_settings
from app.jobs import build_discovery, employers_to_discover
from app.modules.watchlist import BoardDiscovery, DiscoveryReport

router = APIRouter(prefix="/watchlist", tags=["watchlist"])


def provide_discovery(session: SessionDependency, user_id: CurrentUserId) -> BoardDiscovery:
    return build_discovery(session, user_id)


@router.post("/discover")
def discover_boards(
    discovery: Annotated[BoardDiscovery, Depends(provide_discovery)], limit: int | None = None
) -> DiscoveryReport:
    names_per_run = limit or load_settings().discovery_names_per_run
    return discovery.discover(employers_to_discover(), names_per_run)
