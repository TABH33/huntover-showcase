"""letters written from the title alone are labelled

Revision ID: 0023
Revises: 0022
Create Date: 2026-12-26 11:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0023'
down_revision: Union[str, Sequence[str], None] = '0022'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('coverletterrecord', schema=None) as batch_op:
        batch_op.add_column(sa.Column('title_based', sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    with op.batch_alter_table('coverletterrecord', schema=None) as batch_op:
        batch_op.drop_column('title_based')
