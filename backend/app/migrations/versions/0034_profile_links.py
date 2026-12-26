"""GitHub and portfolio links on the profile, for assisted apply

Revision ID: 0034
Revises: 0033
Create Date: 2026-12-31 13:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0034'
down_revision: Union[str, Sequence[str], None] = '0033'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('profile') as batch:
        batch.add_column(sa.Column('github', sa.String(), nullable=False, server_default=''))
        batch.add_column(sa.Column('portfolio', sa.String(), nullable=False, server_default=''))


def downgrade() -> None:
    with op.batch_alter_table('profile') as batch:
        batch.drop_column('portfolio')
        batch.drop_column('github')
