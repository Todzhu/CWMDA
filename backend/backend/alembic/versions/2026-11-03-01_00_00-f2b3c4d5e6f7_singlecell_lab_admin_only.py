"""Remove role grants for the administrator-only SinglecellLab page.

Revision ID: f2b3c4d5e6f7
Revises: f1a2b3c4d5e6
"""

import sqlalchemy as sa
from alembic import op

revision = 'f2b3c4d5e6f7'
down_revision = 'f1a2b3c4d5e6'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(sa.text("DELETE FROM sys_role_menu WHERE menu_id IN "
                       "(SELECT id FROM sys_menu WHERE name = 'SinglecellLab')"))


def downgrade() -> None:
    op.execute(sa.text("""
        INSERT INTO sys_role_menu (role_id, menu_id)
        SELECT DISTINCT assigned.role_id, lab.id
        FROM sys_role_menu assigned
        JOIN sys_menu source ON source.id = assigned.menu_id
        JOIN sys_menu lab ON lab.name = 'SinglecellLab'
        WHERE source.path IN ('/sc-pipeline', '/analysis/sc-pipeline')
          AND NOT EXISTS (
              SELECT 1 FROM sys_role_menu existing
              WHERE existing.role_id = assigned.role_id AND existing.menu_id = lab.id
          )
    """))
