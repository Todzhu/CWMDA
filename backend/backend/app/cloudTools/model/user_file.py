"""用户文件/文件夹模型"""

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from backend.common.model import Base, id_key


class UserFile(Base):
    """用户文件/文件夹表"""

    __tablename__ = 'sys_user_file'

    id: Mapped[id_key] = mapped_column(init=False)
    user_id: Mapped[int] = mapped_column(sa.BigInteger, index=True, comment='所属用户ID')
    name: Mapped[str] = mapped_column(sa.String(255), comment='文件/文件夹名')
    type: Mapped[str] = mapped_column(sa.String(16), index=True, comment='类型: file/folder')
    # Optional fields with defaults must come after required fields
    parent_id: Mapped[int | None] = mapped_column(
        sa.BigInteger,
        sa.ForeignKey('sys_user_file.id', ondelete='CASCADE'),
        default=None,
        index=True,
        comment='父文件夹ID (null=根目录)'
    )
    size: Mapped[int] = mapped_column(sa.BigInteger, default=0, comment='文件大小(字节)')
    storage_path: Mapped[str | None] = mapped_column(sa.String(512), default=None, comment='相对存储路径')
    mime_type: Mapped[str | None] = mapped_column(sa.String(128), default=None, comment='MIME类型')
