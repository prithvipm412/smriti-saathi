"""family-recorded reminder voices; devices.elder_id

Revision ID: b7e1c2d4a9f0
Revises: 8036c5344442
Create Date: 2026-12-12 23:30:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'b7e1c2d4a9f0'
down_revision: Union[str, None] = '8036c5344442'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('reminder_voices',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('elder_id', sa.Integer(), nullable=False),
    sa.Column('slot', sa.String(), nullable=False),
    sa.Column('kind', sa.String(), nullable=False),
    sa.Column('medicine_id', sa.Integer(), nullable=True),
    sa.Column('filename', sa.String(), nullable=False),
    sa.Column('content_type', sa.String(), nullable=False),
    sa.Column('size_bytes', sa.Integer(), nullable=False),
    sa.Column('duration_ms', sa.Integer(), nullable=False),
    sa.Column('sha256', sa.String(), nullable=False),
    sa.Column('created_at', sa.String(), nullable=False),
    sa.Column('updated_at', sa.String(), nullable=False),
    sa.ForeignKeyConstraint(['elder_id'], ['elder.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('elder_id', 'slot', name='uq_reminder_voice_slot')
    )
    # Plain ADD COLUMN (no table rebuild: push_tokens references devices).
    # SQLite can't add a FK constraint this way; the ORM model declares it.
    op.add_column('devices', sa.Column('elder_id', sa.Integer(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('devices') as batch_op:
        batch_op.drop_column('elder_id')
    op.drop_table('reminder_voices')
