"""Serialize analysis submissions and persist notification destinations."""

import sqlalchemy as sa
from alembic import op

revision = 'a84cd0137e21'
down_revision = 'f2b3c4d5e6f7'
branch_labels = None
depends_on = None


def upgrade() -> None:
    guard = op.create_table(
        'analysis_submission_guard',
        sa.Column('id', sa.Integer, primary_key=True, autoincrement=False),
    )
    op.bulk_insert(guard, [{'id': 1}])
    op.add_column('cloud_user_message', sa.Column('related_type', sa.String(24), nullable=True))


def downgrade() -> None:
    op.drop_column('cloud_user_message', 'related_type')
    op.drop_table('analysis_submission_guard')
