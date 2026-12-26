"""cached web search results, also the count of searches made per day

Revision ID: 0026
Revises: 0025
Create Date: 2026-12-28 09:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel


revision: str = '0026'
down_revision: Union[str, Sequence[str], None] = '0025'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    text = sqlmodel.sql.sqltypes.AutoString()
    op.create_table(
        'searchcacherecord',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('query_key', text, nullable=False),
        sa.Column('hits', text, nullable=False),
        sa.Column('created_at', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['user.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_searchcacherecord_user_id', 'searchcacherecord', ['user_id'])
    op.create_index('ix_searchcacherecord_query_key', 'searchcacherecord', ['query_key'])


def downgrade() -> None:
    op.drop_table('searchcacherecord')
