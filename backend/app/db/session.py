from collections.abc import Iterator
from pathlib import Path

from sqlalchemy.engine import Engine
from sqlmodel import Session, SQLModel, create_engine

from app.core.config import load_settings
from app.db import models  # noqa: F401  (registers tables on SQLModel.metadata)

SQLITE_PREFIX = "sqlite:///"


def build_engine(database_url: str) -> Engine:
    if database_url.startswith(SQLITE_PREFIX) and ":memory:" not in database_url:
        Path(database_url.removeprefix(SQLITE_PREFIX)).parent.mkdir(parents=True, exist_ok=True)
    return create_engine(database_url, connect_args={"check_same_thread": False})


engine = build_engine(load_settings().database_url)


def create_tables(target: Engine) -> None:
    SQLModel.metadata.create_all(target)


def open_session() -> Iterator[Session]:
    with Session(engine) as session:
        yield session
