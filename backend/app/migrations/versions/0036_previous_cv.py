"""keep the previous CV file when the profile CV is replaced

Revision ID: 0036
Revises: 0035
Create Date: 2026-12-31 15:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0036'
down_revision: Union[str, Sequence[str], None] = '0035'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('profile') as batch:
        batch.add_column(sa.Column('previous_cv_file', sa.String(), nullable=False, server_default=''))


def downgrade() -> None:
    with op.batch_alter_table('profile') as batch:
        batch.drop_column('previous_cv_file')
