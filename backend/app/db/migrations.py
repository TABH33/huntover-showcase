from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy.engine import Engine

MIGRATIONS_DIRECTORY = Path(__file__).resolve().parent.parent / "migrations"


def upgrade_to_latest(target: Engine) -> None:
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIRECTORY))
    with target.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
