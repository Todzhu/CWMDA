from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy.orm.attributes import set_committed_value

from backend.app.scPipeline.model import ScPipeline, ScPipelineStep
from backend.app.scPipeline.schema import ScPipelineCreate, ScPipelineUpdate

# 单细胞分析主流程定义
STEP_TYPES = [
    'data_load',
    'cell_filter',
    'cluster',
    'marker_gene',
    'cell_annotation',
    'report',
]


class CRUDScPipeline:
    async def create(
        self,
        db: AsyncSession,
        user_id: int,
        data: ScPipelineCreate,
        *,
        extra_metadata: dict | None = None,
    ) -> ScPipeline:
        """创建 Pipeline 并初始化所有步骤"""
        pipeline = ScPipeline(
            user_id=user_id,
            name=data.name,
            description=data.description,
            species=data.species,
            data_path=data.data_path,
            is_multi_sample=data.is_multi_sample,
            metadata_json={
                'project_id': data.project_id,
                'project_info': data.project_info,
                'tissue': data.tissue,
                **(extra_metadata or {}),
            },
        )
        db.add(pipeline)
        await db.flush()
        if pipeline.id is None:
            raise RuntimeError('创建分析项目失败：未获取到项目ID')

        for idx, step_type in enumerate(STEP_TYPES):
            db.add(
                ScPipelineStep(
                    pipeline_id=pipeline.id,
                    step_index=idx,
                    step_type=step_type,
                    pipeline=pipeline,
                )
            )

        await db.commit()
        return pipeline

    async def get_by_id(
        self, db: AsyncSession, pipeline_id: int, *, for_update: bool = False, summary: bool = False,
    ) -> ScPipeline | None:
        """获取 Pipeline（包含步骤）"""
        steps = selectinload(ScPipeline.steps)
        if summary:
            steps = steps.defer(ScPipelineStep.result_data).defer(ScPipelineStep.execution_context)
        stmt = (
            select(ScPipeline)
            .options(steps)
            .where(ScPipeline.id == pipeline_id)
        )
        if for_update:
            stmt = stmt.with_for_update().execution_options(populate_existing=True)
        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    @staticmethod
    def _list_filters(user_id: int, *, keyword=None, status=None, species=None, step_type=None, report=None):
        filters = [ScPipeline.user_id == user_id]
        if keyword:
            filters.append(ScPipeline.name.contains(keyword.strip(), autoescape=True))
        if status:
            filters.append(ScPipeline.status.in_({'running', 'in_progress'}) if status == 'running' else ScPipeline.status == status)
        if species:
            filters.append(ScPipeline.species == species)
        if step_type:
            index = STEP_TYPES.index(step_type)
            filters.append(ScPipeline.current_step >= index if step_type == 'report' else ScPipeline.current_step == index)
        if report is not None:
            has_report = ScPipeline.steps.any(and_(ScPipelineStep.step_type == 'report', ScPipelineStep.status == 'completed'))
            filters.append(has_report if report else ~has_report)
        return filters

    async def list_by_user(
        self, db: AsyncSession, user_id: int, *, offset: int = 0, limit: int = 20,
        keyword=None, status=None, species=None, step_type=None, report=None,
    ) -> list[ScPipeline]:
        """分页列出用户流程，筛选条件与总数查询保持一致。"""
        stmt = (
            select(ScPipeline)
            .options(selectinload(ScPipeline.steps).defer(ScPipelineStep.result_data).defer(ScPipelineStep.execution_context))
            .where(*self._list_filters(user_id, keyword=keyword, status=status, species=species, step_type=step_type, report=report))
            .order_by(ScPipeline.updated_at.desc(), ScPipeline.id.desc())
            .offset(offset).limit(limit)
        )
        result = await db.execute(stmt)
        pipelines = list(result.scalars().all())
        if pipelines:
            # Fetch only summary JSON keys rather than every marker table and log.
            summaries = await db.execute(select(
                ScPipelineStep.id,
                ScPipelineStep.result_data['stats'],
                ScPipelineStep.result_data['files'],
                ScPipelineStep.result_data['message'],
            ).where(ScPipelineStep.pipeline_id.in_([item.id for item in pipelines])))
            by_id = {row[0]: dict(zip(('stats', 'files', 'message'), row[1:])) for row in summaries}
            for pipeline in pipelines:
                for step in pipeline.steps:
                    set_committed_value(step, 'result_data', {key: value for key, value in by_id[step.id].items() if value is not None})
        return pipelines

    async def count_by_user(
        self, db: AsyncSession, user_id: int, *, keyword=None, status=None, species=None, step_type=None, report=None,
    ) -> int:
        result = await db.execute(
            select(func.count()).select_from(ScPipeline)
            .where(*self._list_filters(user_id, keyword=keyword, status=status, species=species, step_type=step_type, report=report))
        )
        return result.scalar_one()

    async def update(self, db: AsyncSession, pipeline: ScPipeline, data: ScPipelineUpdate) -> ScPipeline:
        """更新 Pipeline"""
        for field, value in data.model_dump(exclude_unset=True).items():
            setattr(pipeline, field, value)
        await db.commit()
        await db.refresh(pipeline)
        return pipeline

    async def delete(self, db: AsyncSession, pipeline: ScPipeline) -> None:
        """删除 Pipeline"""
        await db.delete(pipeline)
        await db.commit()

    async def get_step(self, db: AsyncSession, pipeline_id: int, step_index: int) -> ScPipelineStep | None:
        """获取指定步骤"""
        stmt = (
            select(ScPipelineStep)
            .where(ScPipelineStep.pipeline_id == pipeline_id)
            .where(ScPipelineStep.step_index == step_index)
        )
        result = await db.execute(stmt)
        return result.scalar_one_or_none()


sc_pipeline_crud = CRUDScPipeline()
