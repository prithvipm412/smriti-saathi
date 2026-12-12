"""alerts.distress_source

Revision ID: d4f2a8c1e5b3
Revises: b7e1c2d4a9f0
Create Date: 2026-12-13 01:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'd4f2a8c1e5b3'
down_revision: Union[str, None] = 'b7e1c2d4a9f0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('alerts', sa.Column('distress_source', sa.String(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('alerts') as batch_op:
        batch_op.drop_column('distress_source')
