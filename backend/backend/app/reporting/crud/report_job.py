from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.reporting.model import ReportJob


class ReportJobCRUD:
    async def create(self, db: AsyncSession, job: ReportJob) -> ReportJob:
        db.add(job)
        await db.flush()
        return job

    async def get_by_id(self, db: AsyncSession, job_id: int) -> ReportJob | None:
        stmt = select(ReportJob).options(selectinload(ReportJob.single_cell_qc)).where(ReportJob.id == job_id)
        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    async def list_by_user(
        self,
        db: AsyncSession,
        user_id: int,
        page: int,
        page_size: int,
        status: str | None = None,
    ) -> tuple[list[ReportJob], int]:
        stmt = select(ReportJob).options(selectinload(ReportJob.single_cell_qc)).where(ReportJob.user_id == user_id)
        count_stmt = select(func.count()).select_from(ReportJob).where(ReportJob.user_id == user_id)
        if status:
            stmt = stmt.where(ReportJob.status == status)
            count_stmt = count_stmt.where(ReportJob.status == status)
        stmt = stmt.order_by(ReportJob.created_time.desc()).offset((page - 1) * page_size).limit(page_size)
        result = await db.execute(stmt)
        items = list(result.scalars().all())
        total = (await db.execute(count_stmt)).scalar() or 0
        return items, total

    async def delete(self, db: AsyncSession, job: ReportJob) -> None:
        await db.delete(job)


report_job_crud = ReportJobCRUD()
