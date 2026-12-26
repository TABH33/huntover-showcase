"""what the employer-site resolver found for each job

Revision ID: 0022
Revises: 0021
Create Date: 2026-12-26 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel


revision: str = '0022'
down_revision: Union[str, Sequence[str], None] = '0021'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TEXT_COLUMNS = ('careers_url', 'ats_kind', 'apply_email', 'apply_email_source', 'resolver_status')


def upgrade() -> None:
    text = sqlmodel.sql.sqltypes.AutoString()
    with op.batch_alter_table('job', schema=None) as batch_op:
        for name in TEXT_COLUMNS:
            batch_op.add_column(sa.Column(name, text, nullable=False, server_default=''))
        batch_op.add_column(sa.Column('portal_only', sa.Boolean(), nullable=False, server_default=sa.false()))
        batch_op.add_column(
            sa.Column('resolver_checked_at', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=True)
        )


def downgrade() -> None:
    with op.batch_alter_table('job', schema=None) as batch_op:
        batch_op.drop_column('resolver_checked_at')
        batch_op.drop_column('portal_only')
        for name in reversed(TEXT_COLUMNS):
            batch_op.drop_column(name)
