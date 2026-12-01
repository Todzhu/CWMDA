"""Add the SinglecellLab page with the existing single-cell menu's roles.

Revision ID: f1a2b3c4d5e6
Revises: f0a1b2c3d4e5
"""

import sqlalchemy as sa
from alembic import op

revision = 'f1a2b3c4d5e6'
down_revision = 'f0a1b2c3d4e5'
branch_labels = None
depends_on = None


def upgrade() -> None:
    connection = op.get_bind()
    metadata = sa.MetaData()
    menu = sa.Table('sys_menu', metadata, autoload_with=connection)
    role_menu = sa.Table('sys_role_menu', metadata, autoload_with=connection)
    source = connection.execute(
        sa.select(menu.c.id, menu.c.parent_id, menu.c.sort)
        .where(menu.c.path.in_(['/sc-pipeline', '/analysis/sc-pipeline']))
        .order_by(menu.c.id)
        .limit(1)
    ).mappings().one()
    menu_id = connection.scalar(sa.select(menu.c.id).where(menu.c.name == 'SinglecellLab'))
    if menu_id is None:
        result = connection.execute(menu.insert().values(
            title='单细胞实验室', name='SinglecellLab', path='/analysis/singlecell-lab',
            parent_id=source['parent_id'], sort=source['sort'] + 1,
            icon='lucide:flask-conical', type=3, component='IFrameView',
            link='/singlecell-lab/?embedded=1',
            status=1, display=1, cache=1, created_time=sa.func.current_timestamp(),
            remark='SinglecellLab：样本设计、FASTQ 生成与单细胞分析',
        ))
        menu_id = result.inserted_primary_key[0]
    source_roles = set(connection.scalars(
        sa.select(role_menu.c.role_id).where(role_menu.c.menu_id == source['id'])
    ))
    existing_roles = set(connection.scalars(
        sa.select(role_menu.c.role_id).where(role_menu.c.menu_id == menu_id)
    ))
    for role_id in source_roles - existing_roles:
        connection.execute(role_menu.insert().values(role_id=role_id, menu_id=menu_id))


def downgrade() -> None:
    connection = op.get_bind()
    menu_id = connection.scalar(sa.text("SELECT id FROM sys_menu WHERE name = 'SinglecellLab'"))
    if menu_id is not None:
        connection.execute(sa.text('DELETE FROM sys_role_menu WHERE menu_id = :id'), {'id': menu_id})
        connection.execute(sa.text('DELETE FROM sys_menu WHERE id = :id'), {'id': menu_id})
