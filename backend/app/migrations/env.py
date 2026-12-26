from alembic import context
from sqlalchemy.engine import Connection
from sqlmodel import SQLModel

from app.core.config import load_settings
from app.db import models  # noqa: F401  (registers tables on SQLModel.metadata)
from app.db.session import build_engine

target_metadata = SQLModel.metadata


def migrate(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata, render_as_batch=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations() -> None:
    connection = context.config.attributes.get("connection")
    if connection is not None:
        migrate(connection)
        return
    with build_engine(load_settings().database_url).connect() as own_connection:
        migrate(own_connection)


run_migrations()
