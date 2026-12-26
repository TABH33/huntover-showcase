"""which employers were already checked for a public job board

Revision ID: 0027
Revises: 0026
Create Date: 2026-12-29 09:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel


revision: str = '0027'
down_revision: Union[str, Sequence[str], None] = '0026'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    text = sqlmodel.sql.sqltypes.AutoString()
    op.create_table(
        'boardattempt',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('name_key', text, nullable=False),
        sa.Column('found', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('checked_at', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['user.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_boardattempt_user_id', 'boardattempt', ['user_id'])
    op.create_index('ix_boardattempt_name_key', 'boardattempt', ['name_key'])


def downgrade() -> None:
    op.drop_table('boardattempt')
