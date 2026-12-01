"""用户文件 CRUD"""

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy_crud_plus import CRUDPlus

from backend.app.cloudTools.model import UserFile


class CRUDUserFile(CRUDPlus[UserFile]):
    """用户文件数据库操作类"""

    async def get_by_id(self, db: AsyncSession, file_id: int, *, for_update: bool = False) -> UserFile | None:
        """获取单个文件"""
        if for_update:
            result = await db.execute(select(UserFile).where(UserFile.id == file_id).with_for_update())
            return result.scalar_one_or_none()
        return await self.select_model(db, file_id)

    async def get_list(
        self,
        db: AsyncSession,
        *,
        user_id: int,
        parent_id: int | None = None,
        keyword: str | None = None,
    ) -> list[UserFile]:
        """
        获取文件列表

        :param db: 数据库会话
        :param user_id: 用户ID
        :param parent_id: 父文件夹ID, None=根目录
        :param keyword: 搜索关键词
        :return:
        """
        stmt = select(UserFile).where(UserFile.user_id == user_id)

        if keyword:
            # 搜索模式：忽略 parent_id，全局搜索
            stmt = stmt.where(UserFile.name.ilike(f'%{keyword}%'))
        else:
            # 正常浏览模式：按 parent_id 过滤
            # 使用 IS NULL 处理 None 的情况
            if parent_id is None:
                stmt = stmt.where(UserFile.parent_id.is_(None))
            else:
                stmt = stmt.where(UserFile.parent_id == parent_id)

        stmt = stmt.order_by(UserFile.type.desc(), UserFile.name)  # folder first

        result = await db.execute(stmt)
        return list(result.scalars().all())

    async def check_name_exists(
        self,
        db: AsyncSession,
        user_id: int,
        parent_id: int | None,
        name: str,
        exclude_id: int | None = None,
    ) -> bool:
        """检查同目录下是否存在同名文件"""
        stmt = select(UserFile).where(
            UserFile.user_id == user_id,
            UserFile.name == name,
        )
        if parent_id is None:
            stmt = stmt.where(UserFile.parent_id.is_(None))
        else:
            stmt = stmt.where(UserFile.parent_id == parent_id)

        if exclude_id:
            stmt = stmt.where(UserFile.id != exclude_id)

        result = await db.execute(stmt)
        return result.scalar_one_or_none() is not None

    async def create(self, db: AsyncSession, obj_in: dict) -> UserFile:
        """创建文件记录"""
        user_file = UserFile(**obj_in)
        db.add(user_file)
        await db.flush()
        await db.refresh(user_file)
        return user_file

    async def update(self, db: AsyncSession, file_id: int, obj_in: dict) -> int:
        """更新文件记录"""
        return await self.update_model(db, file_id, obj_in)

    async def delete(self, db: AsyncSession, file_id: int) -> int:
        """删除文件记录"""
        return await self.delete_model(db, file_id)

    async def get_children(self, db: AsyncSession, parent_id: int) -> list[UserFile]:
        """获取文件夹下的所有子项"""
        stmt = select(UserFile).where(UserFile.parent_id == parent_id)
        result = await db.execute(stmt)
        return list(result.scalars().all())

    async def get_all_folders(self, db: AsyncSession, user_id: int) -> list[UserFile]:
        """获取用户的所有文件夹"""
        stmt = (
            select(UserFile)
            .where(UserFile.user_id == user_id, UserFile.type == 'folder')
            .order_by(UserFile.name)
        )
        result = await db.execute(stmt)
        return list(result.scalars().all())

    async def lock_storage_usage(self, db: AsyncSession, user_id: int) -> int:
        from backend.app.admin.model.user import User

        # The callers have only read source metadata. Start a fresh snapshot so the
        # SUM after the user lock includes the previous writer's committed bytes.
        await db.commit()
        (await db.execute(select(User.id).where(User.id == user_id).with_for_update())).scalar_one()
        return await self.get_total_size(db, user_id)

    async def get_total_size(self, db: AsyncSession, user_id: int) -> int:
        """获取用户所有文件的总大小（字节）"""
        stmt = select(func.coalesce(func.sum(UserFile.size), 0)).where(
            UserFile.user_id == user_id,
            UserFile.type == 'file',
        )
        result = await db.execute(stmt)
        return int(result.scalar_one())


user_file_dao: CRUDUserFile = CRUDUserFile(UserFile)
