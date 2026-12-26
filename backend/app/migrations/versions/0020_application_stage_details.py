"""assessment stage details and the latest employer message

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-25 09:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel


revision: str = '0020'
down_revision: Union[str, Sequence[str], None] = '0019'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    text = sqlmodel.sql.sqltypes.AutoString()
    with op.batch_alter_table('application', schema=None) as batch_op:
        batch_op.add_column(sa.Column('activity_sender', text, nullable=False, server_default=''))
        batch_op.add_column(sa.Column('activity_excerpt', text, nullable=False, server_default=''))
        batch_op.add_column(sa.Column('due_on', sa.Date(), nullable=True))
        batch_op.add_column(sa.Column('action_url', text, nullable=False, server_default=''))


def downgrade() -> None:
    with op.batch_alter_table('application', schema=None) as batch_op:
        batch_op.drop_column('action_url')
        batch_op.drop_column('due_on')
        batch_op.drop_column('activity_excerpt')
        batch_op.drop_column('activity_sender')
