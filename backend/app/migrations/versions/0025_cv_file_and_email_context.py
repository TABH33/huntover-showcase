"""original CV file on the profile and the evidence for an application email

Revision ID: 0025
Revises: 0024
Create Date: 2026-12-27 09:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel


revision: str = '0025'
down_revision: Union[str, Sequence[str], None] = '0024'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    text = sqlmodel.sql.sqltypes.AutoString()
    with op.batch_alter_table('profile', schema=None) as batch_op:
        batch_op.add_column(sa.Column('cv_file', text, nullable=False, server_default=''))
    with op.batch_alter_table('job', schema=None) as batch_op:
        batch_op.add_column(sa.Column('apply_email_context', text, nullable=False, server_default=''))


def downgrade() -> None:
    with op.batch_alter_table('job', schema=None) as batch_op:
        batch_op.drop_column('apply_email_context')
    with op.batch_alter_table('profile', schema=None) as batch_op:
        batch_op.drop_column('cv_file')
