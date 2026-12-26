import os
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, create_engine

os.environ["PREMIUM_PROVIDER"] = "none"

from app.api.dependencies import provide_meaning_matcher, provide_web_reader
from app.db.session import create_tables, open_session
from app.main import app
from fakes import FakeWebReader


@pytest.fixture
def session() -> Iterator[Session]:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    create_tables(engine)
    with Session(engine) as open_session_for_test:
        yield open_session_for_test


@pytest.fixture
def client() -> Iterator[TestClient]:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    create_tables(engine)

    def open_test_session() -> Iterator[Session]:
        with Session(engine) as session:
            yield session

    app.dependency_overrides[open_session] = open_test_session
    app.dependency_overrides[provide_web_reader] = FakeWebReader
    app.dependency_overrides[provide_meaning_matcher] = lambda: None
    yield TestClient(app)
    app.dependency_overrides.clear()
