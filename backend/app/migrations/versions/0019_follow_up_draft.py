"""drafted follow-up emails for applications with no reply

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-24 21:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel


revision: str = '0019'
down_revision: Union[str, Sequence[str], None] = '0018'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    text = sqlmodel.sql.sqltypes.AutoString()
    moment = sqlmodel.sql.sqltypes.UTCDateTime()
    op.create_table(
        'followupdraft',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('application_id', sa.Integer(), nullable=False),
        sa.Column('subject', text, nullable=False),
        sa.Column('text', text, nullable=False),
        sa.Column('provider', text, nullable=False),
        sa.Column('flags', sa.JSON(), nullable=False),
        sa.Column('status', text, nullable=False),
        sa.Column('created_at', moment, nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['user.id']),
        sa.ForeignKeyConstraint(['application_id'], ['application.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_followupdraft_user_id', 'followupdraft', ['user_id'])
    op.create_index('ix_followupdraft_application_id', 'followupdraft', ['application_id'])


def downgrade() -> None:
    op.drop_table('followupdraft')
