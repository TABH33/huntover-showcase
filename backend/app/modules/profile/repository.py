from typing import Protocol

from sqlmodel import Session, select

from app.db.models import Profile, ProfileData


class ProfileRepository(Protocol):
    def find(self) -> ProfileData | None: ...

    def save(self, data: ProfileData) -> None: ...


class SqlProfileRepository:
    def __init__(self, session: Session, user_id: int) -> None:
        self._session = session
        self._user_id = user_id

    def find(self) -> ProfileData | None:
        stored = self._find_stored()
        if stored is None:
            return None
        return ProfileData.model_validate(stored, from_attributes=True)

    def save(self, data: ProfileData) -> None:
        stored = self._find_stored()
        if stored is None:
            stored = Profile.model_validate(data, update={"user_id": self._user_id})
        else:
            stored.sqlmodel_update(data.model_dump())
        self._session.add(stored)
        self._session.commit()

    def _find_stored(self) -> Profile | None:
        return self._session.exec(select(Profile).where(Profile.user_id == self._user_id)).first()
