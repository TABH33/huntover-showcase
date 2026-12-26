"""cache read tokens, logged apart from the capped usage

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-24 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0015'
down_revision: Union[str, Sequence[str], None] = '0014'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('usagerecord', schema=None) as batch_op:
        batch_op.add_column(
            sa.Column('cache_read_tokens', sa.Integer(), nullable=False, server_default='0')
        )


def downgrade() -> None:
    with op.batch_alter_table('usagerecord', schema=None) as batch_op:
        batch_op.drop_column('cache_read_tokens')
