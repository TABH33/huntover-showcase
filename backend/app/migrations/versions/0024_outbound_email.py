"""email outbox and its audit log

Revision ID: 0024
Revises: 0023
Create Date: 2026-12-26 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel


revision: str = '0024'
down_revision: Union[str, Sequence[str], None] = '0023'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    text = sqlmodel.sql.sqltypes.AutoString()
    op.create_table(
        'outboundemail',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('job_id', sa.Integer(), nullable=True),
        sa.Column('company_key', text, nullable=False, server_default=''),
        sa.Column('company', text, nullable=False, server_default=''),
        sa.Column('kind', text, nullable=False, server_default='application'),
        sa.Column('to_address', text, nullable=False),
        sa.Column('subject', text, nullable=False),
        sa.Column('body', text, nullable=False),
        sa.Column('flags', sa.JSON(), nullable=False),
        sa.Column('fit_score', sa.Integer(), nullable=True),
        sa.Column('status', text, nullable=False),
        sa.Column('scheduled_for', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=True),
        sa.Column('sent_at', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=True),
        sa.Column('provider_message_id', text, nullable=False, server_default=''),
        sa.Column('error', text, nullable=False, server_default=''),
        sa.Column('created_at', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['user.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    for column in ('user_id', 'job_id', 'company_key', 'status'):
        op.create_index(f'ix_outboundemail_{column}', 'outboundemail', [column])
    op.create_table(
        'emailauditrecord',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('outbound_id', sa.Integer(), nullable=False),
        sa.Column('event', text, nullable=False),
        sa.Column('detail', text, nullable=False, server_default=''),
        sa.Column('created_at', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['user.id']),
        sa.ForeignKeyConstraint(['outbound_id'], ['outboundemail.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_emailauditrecord_user_id', 'emailauditrecord', ['user_id'])
    op.create_index('ix_emailauditrecord_outbound_id', 'emailauditrecord', ['outbound_id'])


def downgrade() -> None:
    op.drop_table('emailauditrecord')
    op.drop_table('outboundemail')
