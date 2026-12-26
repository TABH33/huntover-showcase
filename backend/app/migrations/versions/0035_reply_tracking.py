"""when the employer or the owner last wrote on an application, and Gmail thread ids

Revision ID: 0035
Revises: 0034
Create Date: 2026-12-31 14:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0035'
down_revision: Union[str, Sequence[str], None] = '0034'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('application') as batch:
        batch.add_column(sa.Column('last_exchange_at', sa.DateTime(), nullable=True))
    with op.batch_alter_table('outboundemail') as batch:
        batch.add_column(sa.Column('thread_id', sa.String(), nullable=False, server_default=''))
        batch.add_column(sa.Column('rfc_message_id', sa.String(), nullable=False, server_default=''))


def downgrade() -> None:
    with op.batch_alter_table('outboundemail') as batch:
        batch.drop_column('rfc_message_id')
        batch.drop_column('thread_id')
    with op.batch_alter_table('application') as batch:
        batch.drop_column('last_exchange_at')
