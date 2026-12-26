from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.dependencies import provide_watchlist_service
from app.core.config import load_settings
from app.modules.watchlist import (
    FetchReport,
    NewWatchedCompany,
    SeedReport,
    WatchedCompanyRecord,
    WatchlistService,
)

router = APIRouter(prefix="/watchlist", tags=["watchlist"])

WatchlistDependency = Annotated[WatchlistService, Depends(provide_watchlist_service)]


@router.get("")
def list_watched(service: WatchlistDependency) -> list[WatchedCompanyRecord]:
    return service.list_companies()


@router.post("", status_code=201)
def watch_company(new: NewWatchedCompany, service: WatchlistDependency) -> WatchedCompanyRecord:
    return service.watch(new.name)


@router.post("/seed")
def seed_watchlist(service: WatchlistDependency) -> SeedReport:
    return service.seed(load_settings().watchlist_seed)


@router.post("/fetch")
def fetch_boards(service: WatchlistDependency) -> FetchReport:
    return service.fetch_all()


@router.delete("/{company_id}", status_code=204)
def unwatch_company(company_id: int, service: WatchlistDependency) -> None:
    service.unwatch(company_id)
