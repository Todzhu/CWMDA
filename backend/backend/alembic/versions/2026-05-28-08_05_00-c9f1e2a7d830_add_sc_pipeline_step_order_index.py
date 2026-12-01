"""add sc pipeline step order index

Revision ID: c9f1e2a7d830
Revises: b7f3c1d9a201
Create Date: 2026-05-28 08:05:00

"""
from alembic import op
import sqlalchemy as sa

revision = 'c9f1e2a7d830'
down_revision = 'b7f3c1d9a201'
branch_labels = None
depends_on = None

INDEX_NAME = 'ix_sc_pipeline_step_pipeline_step_index'
TABLE_NAME = 'sc_pipeline_step'


def _has_index(name: str) -> bool:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    return any(index['name'] == name for index in inspector.get_indexes(TABLE_NAME))


def upgrade():
    if not _has_index(INDEX_NAME):
        op.create_index(INDEX_NAME, TABLE_NAME, ['pipeline_id', 'step_index'], unique=False)


def downgrade():
    if _has_index(INDEX_NAME):
        op.drop_index(INDEX_NAME, table_name=TABLE_NAME)
