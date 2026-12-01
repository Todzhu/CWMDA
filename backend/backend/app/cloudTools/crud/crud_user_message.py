from sqlalchemy import Select, delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy_crud_plus import CRUDPlus

from backend.app.cloudTools.model import UserMessage


class CRUDUserMessage(CRUDPlus[UserMessage]):
    """用户站内信数据库操作类"""

    async def get_unread_count(self, db: AsyncSession, user_id: int) -> int:
        """
        获取用户未读消息数

        :param db: 数据库会话
        :param user_id: 用户ID
        :return:
        """
        stmt = select(func.count(UserMessage.id)).where(
            UserMessage.user_id == user_id,
            UserMessage.is_read == False
        )
        result = await db.execute(stmt)
        return result.scalar() or 0

    async def get_list_select(
        self, 
        *, 
        user_id: int,
        is_read: bool | None = None,
    ) -> Select:
        """
        获取用户消息列表查询表达式

        :param user_id: 用户ID
        :param is_read: 已读状态过滤
        :return:
        """
        filters = {'user_id': user_id}
        if is_read is not None:
            filters['is_read'] = is_read
        
        return await self.select_order('created_time', 'desc', **filters)

    async def mark_as_read(self, db: AsyncSession, msg_id: int, user_id: int) -> int:
        """
        标记消息为已读

        :param db: 数据库会话
        :param msg_id: 消息ID
        :param user_id: 用户ID（用于权限校验）
        :return:
        """
        stmt = (
            update(UserMessage)
            .where(UserMessage.id == msg_id, UserMessage.user_id == user_id)
            .values(is_read=True)
        )
        result = await db.execute(stmt)
        return result.rowcount

    async def mark_all_as_read(self, db: AsyncSession, user_id: int) -> int:
        """
        标记用户所有消息为已读

        :param db: 数据库会话
        :param user_id: 用户ID
        :return:
        """
        stmt = (
            update(UserMessage)
            .where(UserMessage.user_id == user_id, UserMessage.is_read == False)
            .values(is_read=True)
        )
        result = await db.execute(stmt)
        return result.rowcount

    async def clear_all(self, db: AsyncSession, user_id: int) -> int:
        """
        清空用户所有消息

        :param db: 数据库会话
        :param user_id: 用户ID
        :return:
        """
        stmt = delete(UserMessage).where(UserMessage.user_id == user_id)
        result = await db.execute(stmt)
        return result.rowcount or 0


user_message_dao: CRUDUserMessage = CRUDUserMessage(UserMessage)
