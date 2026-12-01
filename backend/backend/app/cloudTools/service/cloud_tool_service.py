from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.cloudTools.crud import cloud_tool_dao
from backend.app.cloudTools.model import CloudTool
from backend.app.cloudTools.schema import GetCloudToolCategories
from backend.common.exception import errors
from backend.common.pagination import paging_data


class CloudToolService:
    """云端工具服务类"""

    @staticmethod
    async def get_list(
        *,
        db: AsyncSession,
        search: str | None = None,
        omics: str | None = None,
        func: list[str] | None = None,
    ) -> dict[str, Any]:
        """
        获取工具列表

        :param db: 数据库会话
        :param search: 搜索关键词
        :param omics: 组学分类
        :param func: 功能分类列表
        :return:
        """
        tool_select = await cloud_tool_dao.get_select(search=search, omics=omics, func=func)
        return await paging_data(db, tool_select)

    @staticmethod
    async def get(*, db: AsyncSession, pk: int) -> CloudTool:
        """
        获取工具详情

        :param db: 数据库会话
        :param pk: 工具 ID
        :return:
        """
        tool = await cloud_tool_dao.get(db, pk)
        if not tool or tool.status != 1:
            raise errors.NotFoundError(msg='工具不存在')
        # 增加浏览次数
        await cloud_tool_dao.increment_views(db, pk)
        return tool

    @staticmethod
    async def get_categories(*, db: AsyncSession) -> GetCloudToolCategories:
        """
        获取工具分类

        :param db: 数据库会话
        :return:
        """
        omics = await cloud_tool_dao.get_omics_categories(db)
        func = await cloud_tool_dao.get_func_categories(db)
        return GetCloudToolCategories(omics=omics, func=func)


cloud_tool_service: CloudToolService = CloudToolService()
