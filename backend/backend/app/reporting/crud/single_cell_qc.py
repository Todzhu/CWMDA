from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.reporting.model import SingleCellQcReport


class SingleCellQcCRUD:
    async def get_by_job_id(self, db: AsyncSession, job_id: int) -> SingleCellQcReport | None:
        result = await db.execute(
            select(SingleCellQcReport)
            .options(selectinload(SingleCellQcReport.samples))
            .where(SingleCellQcReport.report_job_id == job_id)
        )
        return result.scalar_one_or_none()

    async def report_no_exists(self, db: AsyncSession, report_no: str) -> bool:
        result = await db.execute(select(SingleCellQcReport.id).where(SingleCellQcReport.report_no == report_no))
        return result.scalar_one_or_none() is not None


single_cell_qc_crud = SingleCellQcCRUD()
