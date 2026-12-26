"""profile facts used to answer work-rights screeners

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-23 22:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel


revision: str = '0013'
down_revision: Union[str, Sequence[str], None] = '0012'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    text = sqlmodel.sql.sqltypes.AutoString()
    with op.batch_alter_table('profile', schema=None) as batch_op:
        batch_op.add_column(sa.Column('has_full_work_rights', sa.Boolean(), nullable=False, server_default=sa.false()))
        batch_op.add_column(sa.Column('is_citizen_or_resident', sa.Boolean(), nullable=False, server_default=sa.false()))
        batch_op.add_column(sa.Column('sponsorship_answer', text, nullable=False, server_default=''))


def downgrade() -> None:
    with op.batch_alter_table('profile', schema=None) as batch_op:
        batch_op.drop_column('sponsorship_answer')
        batch_op.drop_column('is_citizen_or_resident')
        batch_op.drop_column('has_full_work_rights')
