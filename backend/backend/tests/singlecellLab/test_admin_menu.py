from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from backend.app.admin.service import menu_service as menus


@pytest.mark.anyio
@pytest.mark.parametrize('is_admin', [False, True])
async def test_lab_sidebar_is_admin_only_even_if_a_role_still_contains_it(monkeypatch, is_admin):
    lab = SimpleNamespace(id=106, name='SinglecellLab')
    analysis = SimpleNamespace(id=100, name='ScPipeline')
    request = SimpleNamespace(user=SimpleNamespace(
        is_superuser=is_admin, roles=[SimpleNamespace(status=1, menus=[lab, analysis])],
    ))
    query = AsyncMock(return_value=[analysis, lab] if is_admin else [analysis])
    monkeypatch.setattr(menus.menu_dao, 'get_sidebar', query)
    monkeypatch.setattr(menus, 'get_vben5_tree_data', lambda rows: [item.name for item in rows])
    result = await menus.menu_service.get_sidebar(db=None, request=request)
    query.assert_awaited_once_with(None, None if is_admin else [100])
    assert ('SinglecellLab' in result) is is_admin


@pytest.mark.anyio
async def test_regular_user_with_only_lab_grant_has_no_visible_menu(monkeypatch):
    request = SimpleNamespace(user=SimpleNamespace(
        is_superuser=False,
        roles=[SimpleNamespace(status=1, menus=[SimpleNamespace(id=106, name='SinglecellLab')])],
    ))
    query = AsyncMock()
    monkeypatch.setattr(menus.menu_dao, 'get_sidebar', query)
    assert await menus.menu_service.get_sidebar(db=None, request=request) == []
    query.assert_not_awaited()
