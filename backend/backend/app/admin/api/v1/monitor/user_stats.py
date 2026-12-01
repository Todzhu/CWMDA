from __future__ import annotations

from datetime import datetime, time, timedelta
from typing import Any

from fastapi import APIRouter, Query
from sqlalchemy import and_, case, desc, func, or_, select

from backend.app.admin.model import LoginLog, OperaLog, User
from backend.app.cloudTools.model import AnalysisTask, UserFile
from backend.app.reporting.model import ReportJob
from backend.app.scPipeline.model import ScPipeline
from backend.common.response.response_schema import ResponseModel, response_base
from backend.common.security.jwt import DependsSuperUser
from backend.database.db import CurrentSession

router = APIRouter()


def _today_start() -> datetime:
    return datetime.combine(datetime.now().date(), time.min)


def _range_start(days: int) -> datetime:
    safe_days = max(1, min(days, 365))
    return datetime.combine(datetime.now().date() - timedelta(days=safe_days - 1), time.min)


def _date_key(value: Any) -> str:
    return str(value)[:10]


def _format_datetime(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _datetime_compare_key(value: datetime) -> datetime:
    return value.replace(tzinfo=None)


def _format_bytes(size: int | None) -> str:
    value = float(size or 0)
    units = ['B', 'KB', 'MB', 'GB', 'TB']
    unit_index = 0
    while value >= 1024 and unit_index < len(units) - 1:
        value /= 1024
        unit_index += 1
    if unit_index == 0:
        return f'{int(value)} {units[unit_index]}'
    return f'{value:.2f} {units[unit_index]}'


async def _count(db: CurrentSession, stmt) -> int:
    result = await db.execute(stmt)
    return int(result.scalar() or 0)


async def _daily_count_map(db: CurrentSession, column, value_column, start_at: datetime) -> dict[str, int]:
    result = await db.execute(
        select(func.date(column), func.count(value_column))
        .where(column >= start_at)
        .group_by(func.date(column))
    )
    return {_date_key(day): int(count or 0) for day, count in result.all()}


async def _name_by_user_id(db: CurrentSession, user_ids: list[int]) -> dict[int, dict[str, Any]]:
    if not user_ids:
        return {}
    result = await db.execute(
        select(User.id, User.username, User.nickname)
        .where(User.id.in_(user_ids))
    )
    return {
        int(user_id): {
            'user_id': int(user_id),
            'username': username,
            'nickname': nickname,
        }
        for user_id, username, nickname in result.all()
    }


@router.get('/overview', summary='平台用户使用概览', dependencies=[DependsSuperUser])
async def get_user_stats_overview(db: CurrentSession) -> ResponseModel:
    today_start = _today_start()
    week_start = _range_start(7)

    user_row = (
        await db.execute(
            select(
                func.count(User.id),
                func.count(case((User.status == 1, User.id))),
            )
        )
    ).one()
    total_users, enabled_users = int(user_row[0] or 0), int(user_row[1] or 0)

    login_row = (
        await db.execute(
            select(
                func.count(
                    func.distinct(
                        case(
                            (and_(LoginLog.status == 1, LoginLog.login_time >= today_start), LoginLog.username),
                        )
                    )
                ),
                func.count(func.distinct(case((LoginLog.status == 1, LoginLog.username)))),
                func.count(case((LoginLog.login_time >= today_start, LoginLog.id))),
            ).where(LoginLog.login_time >= week_start)
        )
    ).one()
    today_active_users, week_active_users, today_logins = (
        int(login_row[0] or 0),
        int(login_row[1] or 0),
        int(login_row[2] or 0),
    )

    task_row = (
        await db.execute(
            select(
                func.count(AnalysisTask.id),
                func.count(case((AnalysisTask.status == 'failed', AnalysisTask.id))),
            ).where(AnalysisTask.created_at >= today_start)
        )
    ).one()
    today_analysis_tasks, failed_tasks = int(task_row[0] or 0), int(task_row[1] or 0)

    report_row = (
        await db.execute(
            select(
                func.count(ReportJob.id),
                func.count(case((ReportJob.status == 'failed', ReportJob.id))),
            ).where(ReportJob.created_time >= today_start)
        )
    ).one()
    today_reports, failed_reports = int(report_row[0] or 0), int(report_row[1] or 0)

    sc_row = (
        await db.execute(
            select(
                func.count(ScPipeline.id),
                func.count(case((ScPipeline.status == 'error', ScPipeline.id))),
            ).where(ScPipeline.created_at >= today_start)
        )
    ).one()
    today_sc_pipelines, failed_sc_pipelines = int(sc_row[0] or 0), int(sc_row[1] or 0)

    total_storage = await _count(
        db,
        select(func.coalesce(func.sum(UserFile.size), 0)).where(UserFile.type == 'file'),
    )

    return response_base.success(data={
        'total_users': total_users,
        'enabled_users': enabled_users,
        'today_active_users': today_active_users,
        'week_active_users': week_active_users,
        'today_logins': today_logins,
        'today_analysis_tasks': today_analysis_tasks,
        'today_reports': today_reports,
        'today_sc_pipelines': today_sc_pipelines,
        'today_failed_jobs': failed_tasks + failed_reports + failed_sc_pipelines,
        'total_storage_bytes': total_storage,
        'total_storage_text': _format_bytes(total_storage),
    })


@router.get('/trends', summary='平台用户使用趋势', dependencies=[DependsSuperUser])
async def get_user_stats_trends(
    db: CurrentSession,
    days: int = Query(default=7, ge=1, le=365),
) -> ResponseModel:
    safe_days = max(1, min(days, 365))
    start_at = _range_start(safe_days)
    dates = [
        (start_at.date() + timedelta(days=index)).isoformat()
        for index in range(safe_days)
    ]

    login_rows = (
        await db.execute(
            select(
                func.date(LoginLog.login_time),
                func.count(LoginLog.id),
                func.count(func.distinct(case((LoginLog.status == 1, LoginLog.username)))),
            )
            .where(LoginLog.login_time >= start_at)
            .group_by(func.date(LoginLog.login_time))
        )
    ).all()
    login_map = {_date_key(day): int(logins or 0) for day, logins, _ in login_rows}
    active_user_map = {_date_key(day): int(active or 0) for day, _, active in login_rows}
    analysis_map = await _daily_count_map(db, AnalysisTask.created_at, AnalysisTask.id, start_at)
    report_map = await _daily_count_map(db, ReportJob.created_time, ReportJob.id, start_at)
    sc_pipeline_map = await _daily_count_map(db, ScPipeline.created_at, ScPipeline.id, start_at)

    return response_base.success(data=[
        {
            'date': day,
            'logins': login_map.get(day, 0),
            'active_users': active_user_map.get(day, 0),
            'analysis_tasks': analysis_map.get(day, 0),
            'reports': report_map.get(day, 0),
            'sc_pipelines': sc_pipeline_map.get(day, 0),
        }
        for day in dates
    ])


@router.get('/rankings', summary='平台用户使用排行', dependencies=[DependsSuperUser])
async def get_user_stats_rankings(
    db: CurrentSession,
    days: int = Query(default=30, ge=1, le=365),
    limit: int = Query(default=10, ge=1, le=50),
) -> ResponseModel:
    start_at = _range_start(days)

    login_rows = await db.execute(
        select(LoginLog.username, func.max(LoginLog.username), func.count(LoginLog.id).label('total'))
        .where(LoginLog.login_time >= start_at, LoginLog.status == 1)
        .group_by(LoginLog.username)
        .order_by(desc('total'))
        .limit(limit)
    )
    login_ranking = [
        {'username': username, 'nickname': username, 'value': int(total or 0)}
        for username, _name, total in login_rows.all()
    ]

    async def user_id_ranking(model, time_column, value_column, extra_where=()):
        rows = await db.execute(
            select(model.user_id, func.count(value_column).label('total'))
            .where(time_column >= start_at, *extra_where)
            .group_by(model.user_id)
            .order_by(desc('total'))
            .limit(limit)
        )
        pairs = [(int(user_id), int(total or 0)) for user_id, total in rows.all()]
        names = await _name_by_user_id(db, [user_id for user_id, _total in pairs])
        return [
            {
                **names.get(user_id, {'user_id': user_id, 'username': str(user_id), 'nickname': str(user_id)}),
                'value': total,
            }
            for user_id, total in pairs
        ]

    async def storage_ranking():
        rows = await db.execute(
            select(UserFile.user_id, func.coalesce(func.sum(UserFile.size), 0).label('total'))
            .where(UserFile.type == 'file')
            .group_by(UserFile.user_id)
            .order_by(desc('total'))
            .limit(limit)
        )
        pairs = [(int(user_id), int(total or 0)) for user_id, total in rows.all()]
        names = await _name_by_user_id(db, [user_id for user_id, _total in pairs])
        return [
            {
                **names.get(user_id, {'user_id': user_id, 'username': str(user_id), 'nickname': str(user_id)}),
                'value': total,
                'value_text': _format_bytes(total),
            }
            for user_id, total in pairs
        ]

    return response_base.success(data={
        'login': login_ranking,
        'analysis_task': await user_id_ranking(AnalysisTask, AnalysisTask.created_at, AnalysisTask.id),
        'report': await user_id_ranking(ReportJob, ReportJob.created_time, ReportJob.id),
        'sc_pipeline': await user_id_ranking(ScPipeline, ScPipeline.created_at, ScPipeline.id),
        'storage': await storage_ranking(),
    })


@router.get('/users', summary='平台用户使用明细', dependencies=[DependsSuperUser])
async def get_user_stats_users(
    db: CurrentSession,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    days: int = Query(default=30, ge=1, le=365),
    keyword: str | None = Query(default=None),
) -> ResponseModel:
    start_at = _range_start(days)
    filters = []
    if keyword:
        keyword_pattern = f'%{keyword.strip()}%'
        filters.append(or_(User.username.ilike(keyword_pattern), User.nickname.ilike(keyword_pattern)))

    total = await _count(db, select(func.count(User.id)).where(*filters))
    users_result = await db.execute(
        select(User)
        .where(*filters)
        .order_by(User.last_login_time.desc(), User.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    users = list(users_result.scalars().all())
    user_ids = [int(user.id) for user in users]
    usernames = [user.username for user in users]

    async def aggregate_by_user_id(model, value_column, time_column=None, extra_where=()):
        if not user_ids:
            return {}
        conditions = [model.user_id.in_(user_ids), *extra_where]
        if time_column is not None:
            conditions.append(time_column >= start_at)
        result = await db.execute(
            select(model.user_id, func.count(value_column))
            .where(*conditions)
            .group_by(model.user_id)
        )
        return {int(user_id): int(count or 0) for user_id, count in result.all()}

    async def aggregate_max_by_user_id(model, value_column, time_column=None):
        if not user_ids:
            return {}
        conditions = [model.user_id.in_(user_ids)]
        if time_column is not None:
            conditions.append(time_column >= start_at)
        result = await db.execute(
            select(model.user_id, func.max(value_column))
            .where(*conditions)
            .group_by(model.user_id)
        )
        return {int(user_id): value for user_id, value in result.all()}

    async def aggregate_count_and_max(model, value_column, time_column):
        if not user_ids:
            return {}, {}
        result = await db.execute(
            select(model.user_id, func.count(value_column), func.max(time_column))
            .where(model.user_id.in_(user_ids), time_column >= start_at)
            .group_by(model.user_id)
        )
        counts: dict[int, int] = {}
        max_times: dict[int, Any] = {}
        for user_id, count, max_time in result.all():
            uid = int(user_id)
            counts[uid] = int(count or 0)
            max_times[uid] = max_time
        return counts, max_times

    login_counts = {}
    opera_counts = {}
    last_login_map = {}
    if usernames:
        login_result = await db.execute(
            select(LoginLog.username, func.count(LoginLog.id), func.max(LoginLog.login_time))
            .where(LoginLog.username.in_(usernames), LoginLog.login_time >= start_at, LoginLog.status == 1)
            .group_by(LoginLog.username)
        )
        for username, count, last_login in login_result.all():
            login_counts[str(username)] = int(count or 0)
            last_login_map[str(username)] = last_login

        opera_result = await db.execute(
            select(OperaLog.username, func.count(OperaLog.id))
            .where(OperaLog.username.in_(usernames), OperaLog.opera_time >= start_at)
            .group_by(OperaLog.username)
        )
        opera_counts = {str(username): int(count or 0) for username, count in opera_result.all()}

    analysis_counts, last_analysis_map = await aggregate_count_and_max(
        AnalysisTask, AnalysisTask.id, AnalysisTask.created_at
    )
    report_counts, last_report_map = await aggregate_count_and_max(
        ReportJob, ReportJob.id, ReportJob.created_time
    )
    sc_pipeline_counts = await aggregate_by_user_id(ScPipeline, ScPipeline.id, ScPipeline.created_at)
    last_sc_map = await aggregate_max_by_user_id(ScPipeline, ScPipeline.updated_at, ScPipeline.updated_at)

    file_counts: dict[int, int] = {}
    storage_map: dict[int, int] = {}
    if user_ids:
        storage_result = await db.execute(
            select(UserFile.user_id, func.count(UserFile.id), func.coalesce(func.sum(UserFile.size), 0))
            .where(UserFile.user_id.in_(user_ids), UserFile.type == 'file')
            .group_by(UserFile.user_id)
        )
        for user_id, count, size in storage_result.all():
            uid = int(user_id)
            file_counts[uid] = int(count or 0)
            storage_map[uid] = int(size or 0)

    items = []
    for user in users:
        user_id = int(user.id)
        recent_values = [
            value
            for value in (
                last_login_map.get(user.username),
                last_analysis_map.get(user_id),
                last_report_map.get(user_id),
                last_sc_map.get(user_id),
            )
            if value is not None
        ]
        last_active = max(recent_values, key=_datetime_compare_key) if recent_values else user.last_login_time
        storage_bytes = storage_map.get(user_id, 0)
        items.append({
            'user_id': user_id,
            'username': user.username,
            'nickname': user.nickname,
            'status': user.status,
            'is_superuser': user.is_superuser,
            'is_staff': user.is_staff,
            'join_time': _format_datetime(user.join_time),
            'last_login_time': _format_datetime(user.last_login_time),
            'last_active_time': _format_datetime(last_active),
            'login_count': login_counts.get(user.username, 0),
            'operation_count': opera_counts.get(user.username, 0),
            'analysis_task_count': analysis_counts.get(user_id, 0),
            'report_count': report_counts.get(user_id, 0),
            'sc_pipeline_count': sc_pipeline_counts.get(user_id, 0),
            'file_count': file_counts.get(user_id, 0),
            'storage_bytes': storage_bytes,
            'storage_text': _format_bytes(storage_bytes),
        })

    return response_base.success(data={
        'items': items,
        'total': total,
        'page': page,
        'page_size': page_size,
    })
