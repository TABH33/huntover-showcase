"""profile work rights and CV background text

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-23 20:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel


revision: str = '0011'
down_revision: Union[str, Sequence[str], None] = '0010'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    text = sqlmodel.sql.sqltypes.AutoString()
    with op.batch_alter_table('profile', schema=None) as batch_op:
        batch_op.add_column(sa.Column('work_rights', text, nullable=False, server_default=''))
        batch_op.add_column(sa.Column('background', text, nullable=False, server_default=''))


def downgrade() -> None:
    with op.batch_alter_table('profile', schema=None) as batch_op:
        batch_op.drop_column('background')
        batch_op.drop_column('work_rights')
