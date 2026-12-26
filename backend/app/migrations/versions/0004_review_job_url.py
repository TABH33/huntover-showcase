"""review job url

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-22 21:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel


revision: str = '0004'
down_revision: Union[str, Sequence[str], None] = '0003'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('reviewemail', schema=None) as batch_op:
        batch_op.add_column(
            sa.Column('job_url', sqlmodel.sql.sqltypes.AutoString(), nullable=False, server_default='')
        )


def downgrade() -> None:
    with op.batch_alter_table('reviewemail', schema=None) as batch_op:
        batch_op.drop_column('job_url')
