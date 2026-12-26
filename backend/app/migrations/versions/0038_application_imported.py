"""flag applications imported from history so statistics can tell them from live ones

Revision ID: 0038
Revises: 0037
Create Date: 2026-12-26 09:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0038'
down_revision: Union[str, Sequence[str], None] = '0037'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('application') as batch:
        batch.add_column(sa.Column('imported', sa.Boolean(), nullable=False, server_default=sa.false()))
    op.execute(
        "UPDATE application SET imported = 1 "
        "WHERE applied_at IS NOT NULL AND julianday(applied_at) < julianday(created_at) - 1"
    )


def downgrade() -> None:
    with op.batch_alter_table('application') as batch:
        batch.drop_column('imported')
