"""company research cache and stored cover letters

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-23 17:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel


revision: str = '0010'
down_revision: Union[str, Sequence[str], None] = '0009'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    text = sqlmodel.sql.sqltypes.AutoString()
    moment = sqlmodel.sql.sqltypes.UTCDateTime()
    op.create_table(
        'companyresearchrecord',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('company_key', text, nullable=False),
        sa.Column('domain', text, nullable=False),
        sa.Column('payload', text, nullable=False),
        sa.Column('fetched_at', moment, nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['user.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_companyresearchrecord_user_id', 'companyresearchrecord', ['user_id'])
    op.create_index('ix_companyresearchrecord_company_key', 'companyresearchrecord', ['company_key'])
    op.create_table(
        'coverletterrecord',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('job_id', sa.Integer(), nullable=False),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.Column('provider', text, nullable=False),
        sa.Column('text', text, nullable=False, server_default=''),
        sa.Column('word_count', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('file_name', text, nullable=False, server_default=''),
        sa.Column('text_deleted_at', moment, nullable=True),
        sa.Column('created_at', moment, nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['user.id']),
        sa.ForeignKeyConstraint(['job_id'], ['job.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_coverletterrecord_user_id', 'coverletterrecord', ['user_id'])
    op.create_index('ix_coverletterrecord_job_id', 'coverletterrecord', ['job_id'])


def downgrade() -> None:
    op.drop_table('coverletterrecord')
    op.drop_table('companyresearchrecord')
