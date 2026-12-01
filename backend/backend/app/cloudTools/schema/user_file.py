"""用户文件 Schema"""

from datetime import datetime

from pydantic import ConfigDict, Field

from backend.common.schema import SchemaBase


class UserFileOut(SchemaBase):
    """用户文件响应"""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description='文件ID')
    user_id: int = Field(description='所属用户ID')
    name: str = Field(description='文件名')
    type: str = Field(description='类型: file/folder')
    size: int = Field(description='文件大小(字节)')
    parent_id: int | None = Field(None, description='父文件夹ID')
    storage_path: str | None = Field(None, description='存储路径')
    mime_type: str | None = Field(None, description='MIME类型')
    created_time: datetime | None = Field(None, description='创建时间')
    updated_time: datetime | None = Field(None, description='更新时间')


class UserFileListOut(SchemaBase):
    """用户文件列表响应"""

    items: list[UserFileOut] = Field(description='文件列表')
    total: int = Field(description='总数')


class UserFolderCreate(SchemaBase):
    """创建文件夹请求"""

    name: str = Field(description='文件夹名')
    parent_id: int | None = Field(None, description='父文件夹ID')


class UserFileRename(SchemaBase):
    """重命名请求"""

    name: str = Field(description='新名称')


class UserFileMove(SchemaBase):
    """移动请求"""

    target_parent_id: int | None = Field(description='目标父文件夹ID, null=根目录')


class UserFileBatchDelete(SchemaBase):
    """批量删除请求"""

    ids: list[int] = Field(description='文件ID列表')
