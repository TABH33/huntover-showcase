from sqlmodel import Session

from app.db.models import User


def ensure_user(session: Session, user_id: int) -> int:
    if session.get(User, user_id) is None:
        session.add(User(id=user_id))
        session.commit()
    return user_id
