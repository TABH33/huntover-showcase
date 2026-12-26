"""job location, salary, date, dedupe key and fit details

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-23 14:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel


revision: str = '0008'
down_revision: Union[str, Sequence[str], None] = '0007'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    text = sqlmodel.sql.sqltypes.AutoString()
    with op.batch_alter_table('job', schema=None) as batch_op:
        batch_op.add_column(sa.Column('location', text, nullable=False, server_default=''))
        batch_op.add_column(sa.Column('salary', text, nullable=False, server_default=''))
        batch_op.add_column(sa.Column('posted_at', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=True))
        batch_op.add_column(sa.Column('dedupe_key', text, nullable=False, server_default=''))
        batch_op.add_column(sa.Column('fit_reasons', sa.JSON(), nullable=False, server_default='[]'))
        batch_op.add_column(sa.Column('missing_skills', sa.JSON(), nullable=False, server_default='[]'))
        batch_op.create_index('ix_job_dedupe_key', ['dedupe_key'])


def downgrade() -> None:
    with op.batch_alter_table('job', schema=None) as batch_op:
        batch_op.drop_index('ix_job_dedupe_key')
        for column in ('missing_skills', 'fit_reasons', 'dedupe_key', 'posted_at', 'salary', 'location'):
            batch_op.drop_column(column)
