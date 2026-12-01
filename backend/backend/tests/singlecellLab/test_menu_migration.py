import importlib.util
from pathlib import Path

import sqlalchemy as sa


def test_menu_creation_and_admin_restriction_preserve_other_grants(monkeypatch):
    path = Path(__file__).parents[2] / 'alembic/versions/2026-11-03-00_00_00-f1a2b3c4d5e6_add_singlecell_lab_menu.py'
    spec = importlib.util.spec_from_file_location('singlecell_lab_menu_migration', path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    engine = sa.create_engine('sqlite://')
    metadata = sa.MetaData()
    menu = sa.Table(
        'sys_menu', metadata,
        sa.Column('id', sa.Integer, primary_key=True),
        *[sa.Column(name, sa.String) for name in ['title', 'name', 'path', 'icon', 'component', 'link', 'remark']],
        *[sa.Column(name, sa.Integer) for name in ['parent_id', 'sort', 'type', 'status', 'display', 'cache']],
        sa.Column('created_time', sa.DateTime),
    )
    roles = sa.Table(
        'sys_role_menu', metadata,
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('role_id', sa.Integer), sa.Column('menu_id', sa.Integer),
    )
    metadata.create_all(engine)
    with engine.begin() as connection:
        connection.execute(menu.insert().values(id=100, name='单细胞分析', path='/sc-pipeline', sort=5))
        connection.execute(roles.insert().values(role_id=8, menu_id=100))
        monkeypatch.setattr(migration.op, 'get_bind', lambda: connection)
        migration.upgrade()
        migration.upgrade()
        lab = connection.execute(sa.select(menu).where(menu.c.name == 'SinglecellLab')).mappings().one()
        assert lab['path'] == '/analysis/singlecell-lab'
        assert lab['component'] == 'IFrameView'
        assert lab['type'] == 3
        assert lab['link'] == '/singlecell-lab/?embedded=1'
        assert connection.scalars(sa.select(roles.c.role_id).where(roles.c.menu_id == lab['id'])).all() == [8]
        restriction_path = path.with_name('2026-11-03-01_00_00-f2b3c4d5e6f7_singlecell_lab_admin_only.py')
        restriction_spec = importlib.util.spec_from_file_location('lab_admin_menu_migration', restriction_path)
        restriction = importlib.util.module_from_spec(restriction_spec)
        restriction_spec.loader.exec_module(restriction)
        monkeypatch.setattr(restriction.op, 'execute', connection.execute)
        restriction.upgrade()
        assert connection.scalars(sa.select(roles.c.menu_id)).all() == [100]
        assert connection.scalar(sa.select(menu.c.id).where(menu.c.name == 'SinglecellLab')) == lab['id']
        restriction.downgrade()
        assert connection.scalars(sa.select(roles.c.role_id).where(roles.c.menu_id == lab['id'])).all() == [8]
        migration.downgrade()
        assert connection.scalars(sa.select(menu.c.id)).all() == [100]
        assert connection.scalars(sa.select(roles.c.menu_id)).all() == [100]
    engine.dispose()
