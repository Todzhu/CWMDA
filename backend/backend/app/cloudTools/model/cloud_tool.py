from datetime import datetime

import sqlalchemy as sa

from sqlalchemy.orm import Mapped, mapped_column

from backend.common.model import Base, id_key


class CloudTool(Base):
    """云端分析工具表"""

    __tablename__ = 'cloud_tool'

    id: Mapped[id_key] = mapped_column(init=False)
    title: Mapped[str] = mapped_column(sa.String(128), comment='工具名称')
    omics_category: Mapped[str] = mapped_column(sa.String(64), index=True, comment='组学分类')
    # Optional fields with defaults must come after required fields
    description: Mapped[str | None] = mapped_column(sa.Text, default=None, comment='工具描述')
    icon: Mapped[str | None] = mapped_column(sa.String(512), default=None, comment='图标标识或图片URL')
    color: Mapped[str | None] = mapped_column(sa.String(32), default=None, comment='图标颜色')
    func_category: Mapped[str | None] = mapped_column(sa.String(64), default=None, index=True, comment='功能分类')
    views: Mapped[int] = mapped_column(default=0, comment='浏览次数')
    stars: Mapped[int] = mapped_column(default=0, comment='收藏数')
    status: Mapped[int] = mapped_column(default=1, index=True, comment='状态(0停用 1正常)')
    sort: Mapped[int] = mapped_column(default=0, comment='排序')
    # 配置驱动字段
    input_schema: Mapped[dict | None] = mapped_column(sa.JSON, default=None, comment='输入文件配置(JSON Schema)')
    param_schema: Mapped[dict | None] = mapped_column(sa.JSON, default=None, comment='执行参数配置(JSON Schema)')
    output_config: Mapped[dict | None] = mapped_column(sa.JSON, default=None, comment='输出可视化配置')
    runner_type: Mapped[str | None] = mapped_column(sa.String(32), default='r_script', comment='执行引擎类型')
    script_path: Mapped[str | None] = mapped_column(sa.String(256), default=None, comment='脚本/规则路径')
    # 运行环境配置
    env_type: Mapped[str | None] = mapped_column(sa.String(32), default=None, comment='环境类型: singularity|conda|docker|system')
    env_config: Mapped[dict | None] = mapped_column(sa.JSON, default=None, comment='环境配置 JSON')
    # 辅助功能配置
    guide_doc: Mapped[str | None] = mapped_column(sa.Text, default=None, comment='使用指南(Markdown)')
    video_url: Mapped[str | None] = mapped_column(sa.String(256), default=None, comment='视频教程链接')
    example_data: Mapped[dict | None] = mapped_column(sa.JSON, default=None, comment='示例数据配置')
    # 长时间任务配置
    is_long_running: Mapped[bool] = mapped_column(sa.Boolean, default=False, comment='是否为长时间任务')
    estimated_duration: Mapped[int | None] = mapped_column(sa.Integer, default=None, comment='预计运行时长（秒）')
