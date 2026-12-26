from typing import Annotated

from fastapi import Depends
from sqlmodel import Session

from app.core.config import load_settings
from app.db.session import open_session
from app.db.users import ensure_user

SessionDependency = Annotated[Session, Depends(open_session)]


def provide_current_user_id(session: SessionDependency) -> int:
    # Sign-in is not built yet: every request acts as the configured default user.
    return ensure_user(session, load_settings().default_user_id)


CurrentUserId = Annotated[int, Depends(provide_current_user_id)]
