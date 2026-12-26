import httpx

from app.adapters.ats_boards.ashby import AshbyReader
from app.adapters.ats_boards.greenhouse import GreenhouseReader
from app.adapters.ats_boards.lever import LeverReader
from app.adapters.ats_boards.models import AtsBoardReader, BoardJob
from app.adapters.ats_boards.smartrecruiters import SmartRecruitersReader
from app.adapters.ats_boards.workable import WorkableReader

__all__ = ["AtsBoardReader", "BoardJob", "build_board_readers"]


def build_board_readers(client: httpx.Client) -> list[AtsBoardReader]:
    return [
        GreenhouseReader(client),
        LeverReader(client),
        AshbyReader(client),
        SmartRecruitersReader(client),
        WorkableReader(client),
    ]
