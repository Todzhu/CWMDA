from datetime import datetime

from pydantic import ConfigDict, Field

from backend.common.schema import SchemaBase


class GetCloudToolDetail(SchemaBase):
    """云端工具详情"""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description='工具 ID')
    title: str = Field(description='工具名称')
    description: str | None = Field(None, description='工具描述')
    icon: str | None = Field(None, description='图标标识')
    color: str | None = Field(None, description='图标颜色')
    omics_category: str = Field(description='组学分类')
    func_category: str | None = Field(None, description='功能分类')
    views: int = Field(description='浏览次数')
    stars: int = Field(description='收藏数')
    status: int = Field(description='状态')
    sort: int = Field(description='排序')
    # 配置驱动字段
    input_schema: dict | None = Field(None, description='输入文件配置(JSON Schema)')
    param_schema: dict | None = Field(None, description='执行参数配置(JSON Schema)')
    output_config: dict | None = Field(None, description='输出可视化配置')
    runner_type: str | None = Field(None, description='执行引擎类型')
    script_path: str | None = Field(None, description='脚本/规则路径')
    # 运行环境配置
    env_type: str | None = Field(None, description='环境类型: singularity|conda|docker|system')
    env_config: dict | None = Field(None, description='环境配置 JSON')
    # 辅助功能配置
    guide_doc: str | None = Field(None, description='使用指南(Markdown)')
    video_url: str | None = Field(None, description='视频教程链接')
    example_data: list | None = Field(None, description='示例数据配置')
    # 执行行为配置
    is_long_running: bool = Field(False, description='是否为长时间任务')
    created_time: datetime = Field(description='创建时间')
    updated_time: datetime | None = Field(None, description='更新时间')


class GetCloudToolCategories(SchemaBase):
    """云端工具分类"""

    omics: list[str] = Field(description='组学分类列表')
    func: list[str] = Field(description='功能分类列表')


class CreateCloudToolParam(SchemaBase):
    """创建云端工具参数"""

    title: str = Field(description='工具名称')
    omics_category: str = Field(description='组学分类')
    description: str | None = Field(None, description='工具描述')
    icon: str | None = Field(None, description='图标标识')
    color: str | None = Field(None, description='图标颜色')
    func_category: str | None = Field(None, description='功能分类')
    status: int = Field(default=1, description='状态(0停用 1正常)')
    sort: int = Field(default=0, description='排序')
    # 配置驱动字段
    input_schema: dict | None = Field(None, description='输入文件配置(JSON Schema)')
    param_schema: dict | None = Field(None, description='执行参数配置(JSON Schema)')
    output_config: dict | None = Field(None, description='输出可视化配置')
    runner_type: str | None = Field(None, description='执行引擎类型')
    script_path: str | None = Field(None, description='脚本/规则路径')
    # 运行环境配置
    env_type: str | None = Field(None, description='环境类型: singularity|conda|docker|system')
    env_config: dict | None = Field(None, description='环境配置 JSON')
    # 辅助功能配置
    guide_doc: str | None = Field(None, description='使用指南(Markdown)')
    video_url: str | None = Field(None, description='视频教程链接')
    example_data: list | None = Field(None, description='示例数据配置')
    # 执行行为配置
    is_long_running: bool = Field(default=False, description='是否为长时间任务')


class UpdateCloudToolParam(SchemaBase):
    """更新云端工具参数"""

    title: str | None = Field(None, description='工具名称')
    omics_category: str | None = Field(None, description='组学分类')
    description: str | None = Field(None, description='工具描述')
    icon: str | None = Field(None, description='图标标识')
    color: str | None = Field(None, description='图标颜色')
    func_category: str | None = Field(None, description='功能分类')
    status: int | None = Field(None, description='状态(0停用 1正常)')
    sort: int | None = Field(None, description='排序')
    # 配置驱动字段
    input_schema: dict | None = Field(None, description='输入文件配置(JSON Schema)')
    param_schema: dict | None = Field(None, description='执行参数配置(JSON Schema)')
    output_config: dict | None = Field(None, description='输出可视化配置')
    runner_type: str | None = Field(None, description='执行引擎类型')
    script_path: str | None = Field(None, description='脚本/规则路径')
    # 运行环境配置
    env_type: str | None = Field(None, description='环境类型: singularity|conda|docker|system')
    env_config: dict | None = Field(None, description='环境配置 JSON')
    # 辅助功能配置
    guide_doc: str | None = Field(None, description='使用指南(Markdown)')
    video_url: str | None = Field(None, description='视频教程链接')
    example_data: list | None = Field(None, description='示例数据配置')
    # 执行行为配置
    is_long_running: bool | None = Field(None, description='是否为长时间任务')

