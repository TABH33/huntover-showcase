from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.identity import CurrentUserId, SessionDependency
from app.modules.autopilot import AutopilotStatus, AutopilotSwitch, SqlAutopilotStore

router = APIRouter(prefix="/autopilot", tags=["autopilot"])


def provide_autopilot_switch(session: SessionDependency, user_id: CurrentUserId) -> AutopilotSwitch:
    return AutopilotSwitch(SqlAutopilotStore(session, user_id))


Switch = Annotated[AutopilotSwitch, Depends(provide_autopilot_switch)]


@router.get("")
def read_autopilot(switch: Switch) -> AutopilotStatus:
    return switch.status()


@router.post("/pause")
def pause_autopilot(switch: Switch) -> AutopilotStatus:
    return switch.pause()


@router.post("/resume")
def resume_autopilot(switch: Switch) -> AutopilotStatus:
    return switch.resume()
