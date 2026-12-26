"""keep the model's own score apart from the adjusted fit score

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-24 18:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0017'
down_revision: Union[str, Sequence[str], None] = '0016'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('job', schema=None) as batch_op:
        batch_op.add_column(sa.Column('model_score', sa.Integer(), nullable=True))
    op.execute('UPDATE job SET model_score = fit_score WHERE fit_score IS NOT NULL')


def downgrade() -> None:
    with op.batch_alter_table('job', schema=None) as batch_op:
        batch_op.drop_column('model_score')
