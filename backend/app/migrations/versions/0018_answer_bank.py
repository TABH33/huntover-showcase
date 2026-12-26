"""answer bank for screener questions

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-24 20:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel


revision: str = '0018'
down_revision: Union[str, Sequence[str], None] = '0017'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    text = sqlmodel.sql.sqltypes.AutoString()
    moment = sqlmodel.sql.sqltypes.UTCDateTime()
    op.create_table(
        'answerbankentry',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('topic', text, nullable=False),
        sa.Column('question', text, nullable=False),
        sa.Column('question_key', text, nullable=False),
        sa.Column('answer', text, nullable=False),
        sa.Column('updated_at', moment, nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['user.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_answerbankentry_user_id', 'answerbankentry', ['user_id'])
    op.create_index('ix_answerbankentry_question_key', 'answerbankentry', ['question_key'])


def downgrade() -> None:
    op.drop_table('answerbankentry')
