"""remember when a rate-limited job board may be read again

Revision ID: 0029
Revises: 0028
Create Date: 2026-12-30 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0029'
down_revision: Union[str, Sequence[str], None] = '0028'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('watchedcompany', schema=None) as batch_op:
        batch_op.add_column(sa.Column('retry_after', sa.DateTime(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('watchedcompany', schema=None) as batch_op:
        batch_op.drop_column('retry_after')
