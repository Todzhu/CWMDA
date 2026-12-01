from sqlalchemy import Select, distinct, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy_crud_plus import CRUDPlus

from backend.app.cloudTools.model import CloudTool
from backend.app.cloudTools.schema import CreateCloudToolParam


class CRUDCloudTool(CRUDPlus[CloudTool]):
    """云端工具数据库操作类"""

    async def get(self, db: AsyncSession, tool_id: int) -> CloudTool | None:
        """
        获取工具详情

        :param db: 数据库会话
        :param tool_id: 工具 ID
        :return:
        """
        return await self.select_model(db, tool_id)

    async def get_select(
        self,
        *,
        search: str | None = None,
        omics: str | None = None,
        func: list[str] | None = None,
    ) -> Select:
        """
        获取工具列表查询表达式

        :param search: 搜索关键词
        :param omics: 组学分类
        :param func: 功能分类列表
        :return:
        """
        filters = {'status': 1}

        if omics:
            filters['omics_category'] = omics

        stmt = await self.select_order('sort', 'asc', **filters)

        # 搜索过滤
        if search:
            stmt = stmt.where(
                (CloudTool.title.ilike(f'%{search}%')) | (CloudTool.description.ilike(f'%{search}%'))
            )

        # 功能分类过滤（多选）
        if func:
            stmt = stmt.where(CloudTool.func_category.in_(func))

        return stmt

    async def get_omics_categories(self, db: AsyncSession) -> list[str]:
        """
        获取所有组学分类

        :param db: 数据库会话
        :return:
        """
        stmt = select(distinct(CloudTool.omics_category)).where(CloudTool.status == 1)
        result = await db.execute(stmt)
        return [row[0] for row in result.all() if row[0]]

    async def get_func_categories(self, db: AsyncSession) -> list[str]:
        """
        获取所有功能分类

        :param db: 数据库会话
        :return:
        """
        stmt = select(distinct(CloudTool.func_category)).where(CloudTool.status == 1)
        result = await db.execute(stmt)
        return [row[0] for row in result.all() if row[0]]

    async def increment_views(self, db: AsyncSession, tool_id: int) -> int:
        """
        增加浏览次数

        :param db: 数据库会话
        :param tool_id: 工具 ID
        :return:
        """
        stmt = (
            update(CloudTool)
            .where(CloudTool.id == tool_id)
            .values(views=CloudTool.views + 1)
        )
        result = await db.execute(stmt)
        await db.commit()
        return int(result.rowcount or 0)

    async def get_all_select(
        self,
        *,
        search: str | None = None,
        omics: str | None = None,
        status: int | None = None,
    ) -> Select:
        """
        获取工具列表查询表达式（管理端，不过滤状态）

        :param search: 搜索关键词
        :param omics: 组学分类
        :param status: 状态过滤
        :return:
        """
        filters = {}

        if omics:
            filters['omics_category'] = omics
        if status is not None:
            filters['status'] = status

        stmt = await self.select_order('sort', 'asc', **filters)

        if search:
            stmt = stmt.where(
                (CloudTool.title.ilike(f'%{search}%')) | (CloudTool.description.ilike(f'%{search}%'))
            )

        return stmt

    async def create(self, db: AsyncSession, obj_in: CreateCloudToolParam) -> CloudTool:
        """
        创建工具

        :param db: 数据库会话
        :param obj_in: 创建参数
        :return:
        """
        return await self.create_model(db, obj_in)

    async def update(self, db: AsyncSession, tool_id: int, obj_in: dict) -> int:
        """
        更新工具

        :param db: 数据库会话
        :param tool_id: 工具 ID
        :param obj_in: 更新参数
        :return:
        """
        return await self.update_model(db, tool_id, obj_in)

    async def delete(self, db: AsyncSession, tool_id: int) -> int:
        """
        删除工具

        :param db: 数据库会话
        :param tool_id: 工具 ID
        :return:
        """
        return await self.delete_model(db, tool_id)


cloud_tool_dao: CRUDCloudTool = CRUDCloudTool(CloudTool)
