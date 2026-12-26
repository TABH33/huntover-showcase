"""withdrawn application status

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-23 11:00:00.000000

"""
from typing import Sequence, Union

from alembic import op

revision: str = '0006'
down_revision: Union[str, Sequence[str], None] = '0005'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # SQLite stores the enum as plain text; PostgreSQL has a real type to extend.
    if op.get_bind().dialect.name == 'postgresql':
        op.execute("ALTER TYPE applicationstatus ADD VALUE IF NOT EXISTS 'WITHDRAWN'")


def downgrade() -> None:
    """A PostgreSQL enum value cannot be dropped; nothing to undo on SQLite."""
