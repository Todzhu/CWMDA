from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.cloudTools.crud import cloud_tool_dao
from backend.app.cloudTools.model import CloudTool
from backend.app.cloudTools.schema import CreateCloudToolParam, UpdateCloudToolParam
from backend.common.exception import errors
from backend.common.pagination import paging_data


class CloudToolAdminService:
    """云端工具管理服务类"""

    @staticmethod
    async def get_list(
        *,
        db: AsyncSession,
        search: str | None = None,
        omics: str | None = None,
        status: int | None = None,
    ) -> dict[str, Any]:
        """
        获取工具列表（管理端）

        :param db: 数据库会话
        :param search: 搜索关键词
        :param omics: 组学分类
        :param status: 状态过滤
        :return:
        """
        tool_select = await cloud_tool_dao.get_all_select(search=search, omics=omics, status=status)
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
        if not tool:
            raise errors.NotFoundError(msg='工具不存在')
        return tool

    @staticmethod
    async def create(*, db: AsyncSession, obj: CreateCloudToolParam) -> None:
        """
        创建工具

        :param db: 数据库会话
        :param obj: 创建参数
        :return:
        """
        await cloud_tool_dao.create(db, obj)

    @staticmethod
    async def update(*, db: AsyncSession, pk: int, obj: UpdateCloudToolParam) -> int:
        """
        更新工具

        :param db: 数据库会话
        :param pk: 工具 ID
        :param obj: 更新参数
        :return:
        """
        tool = await cloud_tool_dao.get(db, pk)
        if not tool:
            raise errors.NotFoundError(msg='工具不存在')
        return await cloud_tool_dao.update(db, pk, obj.model_dump(exclude_unset=True))

    @staticmethod
    async def delete(*, db: AsyncSession, pk: int) -> int:
        """
        删除工具

        :param db: 数据库会话
        :param pk: 工具 ID
        :return:
        """
        tool = await cloud_tool_dao.get(db, pk)
        if not tool:
            raise errors.NotFoundError(msg='工具不存在')
        return await cloud_tool_dao.delete(db, pk)


cloud_tool_admin_service: CloudToolAdminService = CloudToolAdminService()
