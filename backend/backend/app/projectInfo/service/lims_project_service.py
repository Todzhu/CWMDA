import asyncio
import inspect
import math
import os
import re
from collections.abc import Sequence
from datetime import datetime
from typing import Any

import pymysql
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session
from pymysql.cursors import DictCursor

from backend.common.log import log
from backend.core.conf import settings
from backend.utils.timezone import timezone

PROJECT_INFO_COLUMNS = [
    'id',
    'progress_id',
    'callback_url',
    'project_no',
    'project_name',
    'link_type',
    'project_contact_name',
    'project_contact_mail',
    'project_contact_phone',
    'project_manager_name',
    'project_manager_mail',
    'project_manager_phone',
    'experiment_handler_name',
    'experiment_handler_mail',
    'experiment_handler_phone',
    'project_id',
    'saler_name',
    'saler_mail',
    'saler_phone',
    'customer_company',
    'db_address',
    'report_auditor_mail',
    'report_auditor_name',
    'report_audit_phone',
    'species_abb',
    'species_eng_abb',
    'second_level_code',
    'contract_no',
    'single_cell_again_flag',
]
SINGLE_CELL_AGAIN_FLAG_COLUMN = "TINYINT NULL COMMENT '单细胞是否允许重新分析：1允许，0不允许'"


class LimsProjectServiceError(RuntimeError):
    pass


class LimsProjectService:
    table_name = 'bs_project_lims_info'
    cache_table_name = 'project_lims_info_cache'
    sync_log_table_name = 'project_lims_sync_log'
    _cache_tables_ensured: set[tuple[str, str]] = set()
    _sync_lock: asyncio.Lock | None = None

    @classmethod
    def _get_sync_lock(cls) -> asyncio.Lock:
        if cls._sync_lock is None:
            cls._sync_lock = asyncio.Lock()
        return cls._sync_lock

    def _connect(self):
        password = os.environ.get('LIMS_DB_PASSWORD') or settings.LIMS_DB_PASSWORD
        if not password:
            raise LimsProjectServiceError('LIMS 数据库口令未配置，请在后端 .env 中设置 LIMS_DB_PASSWORD')
        try:
            return pymysql.connect(
                host=os.environ.get('LIMS_DB_HOST', settings.LIMS_DB_HOST),
                port=int(os.environ.get('LIMS_DB_PORT', settings.LIMS_DB_PORT)),
                user=os.environ.get('LIMS_DB_USER', settings.LIMS_DB_USER),
                password=password,
                database=os.environ.get('LIMS_DB_NAME', settings.LIMS_DB_NAME),
                connect_timeout=8,
                read_timeout=15,
                write_timeout=15,
                charset='utf8mb4',
                cursorclass=DictCursor,
            )
        except Exception as exc:
            log.exception('LIMS 数据库连接失败')
            raise LimsProjectServiceError('LIMS 数据库连接失败，请检查配置或稍后重试') from exc

    @staticmethod
    def _like(value: str) -> str:
        escaped = value.strip().replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
        return f'%{escaped}%'

    def _remote_project_columns(self, cursor) -> list[str]:
        cursor.execute(f'SHOW COLUMNS FROM `{self.table_name}`')
        available_columns = {str(row['Field']) for row in cursor.fetchall()}
        return [column for column in PROJECT_INFO_COLUMNS if column in available_columns]

    @staticmethod
    def _fill_missing_project_columns(rows: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
        filled_rows = [dict(row) for row in rows]
        for row in filled_rows:
            for column in PROJECT_INFO_COLUMNS:
                row.setdefault(column, None)
        return filled_rows

    def _build_filters(
        self,
        *,
        keyword: str | None,
        project_no: str | None,
        project_name: str | None,
        customer_company: str | None,
        second_level_code: str | None,
    ) -> tuple[str, list[Any]]:
        clauses: list[str] = []
        params: list[Any] = []

        if keyword and keyword.strip():
            like = self._like(keyword)
            clauses.append(
                '('
                '`project_no` LIKE %s ESCAPE \'\\\\\' OR '
                '`project_name` LIKE %s ESCAPE \'\\\\\' OR '
                '`customer_company` LIKE %s ESCAPE \'\\\\\' OR '
                '`contract_no` LIKE %s ESCAPE \'\\\\\''
                ')'
            )
            params.extend([like, like, like, like])

        field_values = {
            'project_no': project_no,
            'project_name': project_name,
            'customer_company': customer_company,
        }
        for field, value in field_values.items():
            if value and value.strip():
                clauses.append(f'`{field}` LIKE %s ESCAPE \'\\\\\'')
                params.append(self._like(value))
        if second_level_code and second_level_code.strip():
            clauses.append('`second_level_code` = %s')
            params.append(second_level_code.strip())

        if not clauses:
            return '', params
        return ' WHERE ' + ' AND '.join(clauses), params

    def _build_named_filters(
        self,
        *,
        keyword: str | None,
        project_no: str | None,
        project_name: str | None,
        customer_company: str | None,
        second_level_code: str | None,
    ) -> tuple[str, dict[str, Any]]:
        clauses: list[str] = []
        params: dict[str, Any] = {}

        if keyword and keyword.strip():
            params['keyword'] = self._like(keyword)
            clauses.append(
                '('
                '`project_no` LIKE :keyword ESCAPE \'\\\\\' OR '
                '`project_name` LIKE :keyword ESCAPE \'\\\\\' OR '
                '`customer_company` LIKE :keyword ESCAPE \'\\\\\' OR '
                '`contract_no` LIKE :keyword ESCAPE \'\\\\\''
                ')'
            )

        field_values = {
            'project_no': project_no,
            'project_name': project_name,
            'customer_company': customer_company,
        }
        for field, value in field_values.items():
            if value and value.strip():
                params[field] = self._like(value)
                clauses.append(f'`{field}` LIKE :{field} ESCAPE \'\\\\\'')
        if second_level_code and second_level_code.strip():
            params['second_level_code'] = second_level_code.strip()
            clauses.append('`second_level_code` = :second_level_code')

        if not clauses:
            return '', params
        return ' WHERE ' + ' AND '.join(clauses), params

    def list_projects(
        self,
        *,
        keyword: str | None = None,
        project_no: str | None = None,
        project_name: str | None = None,
        customer_company: str | None = None,
        second_level_code: str | None = None,
        page: int = 1,
        size: int = 20,
    ) -> dict[str, Any]:
        page = max(page, 1)
        size = min(max(size, 1), 100)
        offset = (page - 1) * size
        where_sql, params = self._build_filters(
            keyword=keyword,
            project_no=project_no,
            project_name=project_name,
            customer_company=customer_company,
            second_level_code=second_level_code,
        )
        count_sql = f'SELECT COUNT(*) AS total FROM `{self.table_name}`{where_sql}'

        try:
            with self._connect() as conn:
                with conn.cursor() as cursor:
                    remote_columns = self._remote_project_columns(cursor)
                    columns_sql = ', '.join(f'`{column}`' for column in remote_columns)
                    cursor.execute(count_sql, params)
                    total = int((cursor.fetchone() or {}).get('total') or 0)
                    cursor.execute(
                        f'SELECT {columns_sql} FROM `{self.table_name}`{where_sql} '
                        'ORDER BY `id` DESC LIMIT %s OFFSET %s',
                        [*params, size, offset],
                    )
                    items: Sequence[dict[str, Any]] = cursor.fetchall()
        except LimsProjectServiceError:
            raise
        except Exception as exc:
            log.exception('LIMS 项目信息查询失败')
            raise LimsProjectServiceError('LIMS 项目信息查询失败，请稍后重试') from exc

        return {
            'items': self._fill_missing_project_columns(items),
            'page': page,
            'size': size,
            'total': total,
            'total_pages': math.ceil(total / size) if total else 0,
            'links': {},
        }

    @staticmethod
    def _now() -> datetime:
        return timezone.now().replace(tzinfo=None)

    @staticmethod
    def _main_project_no(project_no: str) -> str:
        return re.sub(r'-\d+$', '', project_no.strip())

    @staticmethod
    def _clean_merge_value(value: Any) -> str | None:
        if value is None:
            return None
        cleaned = str(value).strip()
        return cleaned or None

    @classmethod
    def merge_main_project_rows(cls, main_project_no: str, rows: Sequence[dict[str, Any]]) -> dict[str, Any]:
        """Merge only the LIMS fields required by the report creation form."""
        field_sources = {
            'project_name': ('project_name',),
            'client_org': ('customer_company',),
            'client_name': ('project_contact_name',),
            'species': ('species_abb', 'species_eng_abb'),
        }
        fields: dict[str, dict[str, Any]] = {}
        for public_name, source_names in field_sources.items():
            candidates: list[str] = []
            for row in rows:
                value = next(
                    (cleaned for source in source_names if (cleaned := cls._clean_merge_value(row.get(source)))),
                    None,
                )
                if value is not None and value not in candidates:
                    candidates.append(value)
            fields[public_name] = {
                'value': candidates[0] if len(candidates) == 1 else None,
                'candidates': candidates,
                'conflicted': len(candidates) > 1,
            }

        project_names = fields['project_name']['candidates']
        lowered = ' '.join(project_names).lower()
        platform_candidates: list[str] = []
        for label, markers in (
            ('10x Genomics', ('10x', '10x genomics')),
            ('SeekSoul', ('seeksoul',)),
            ('C4', ('c4',)),
        ):
            if any(marker in lowered for marker in markers):
                platform_candidates.append(label)
        fields['platform'] = {
            'value': platform_candidates[0] if len(platform_candidates) == 1 else None,
            'candidates': platform_candidates,
            'conflicted': len(platform_candidates) > 1,
        }
        return {
            'main_project_no': cls._main_project_no(main_project_no),
            'matched_count': len(rows),
            'fields': fields,
        }

    @staticmethod
    def _serialize_cached_items(items: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
        serialized = [dict(item) for item in items]
        for item in serialized:
            if item.get('synced_at') is not None:
                item['synced_at'] = str(item['synced_at'])
        return serialized

    async def ensure_cache_tables(self, db: AsyncSession) -> None:
        for ddl in self._cache_table_ddls():
            await db.execute(text(ddl))
        await self._ensure_cache_column(db, 'single_cell_again_flag', SINGLE_CELL_AGAIN_FLAG_COLUMN)
        await db.commit()
        LimsProjectService._cache_tables_ensured.add((self.cache_table_name, self.sync_log_table_name))

    async def _ensure_cache_tables_once(self, db: AsyncSession) -> None:
        cache_key = (self.cache_table_name, self.sync_log_table_name)
        if cache_key in LimsProjectService._cache_tables_ensured:
            return
        await self.ensure_cache_tables(db)

    def ensure_cache_tables_sync(self, db: Session) -> None:
        for ddl in self._cache_table_ddls():
            db.execute(text(ddl))
        self._ensure_cache_column_sync(db, 'single_cell_again_flag', SINGLE_CELL_AGAIN_FLAG_COLUMN)
        db.commit()

    def _cache_table_ddls(self) -> tuple[str, str]:
        return (
            '''
            CREATE TABLE IF NOT EXISTS `project_lims_info_cache` (
                `id` BIGINT NOT NULL COMMENT 'LIMS 主键 ID',
                `progress_id` VARCHAR(64) NULL,
                `callback_url` VARCHAR(255) NULL,
                `project_no` VARCHAR(64) NULL,
                `project_name` VARCHAR(255) NULL,
                `link_type` VARCHAR(64) NULL,
                `project_contact_name` VARCHAR(64) NULL,
                `project_contact_mail` VARCHAR(64) NULL,
                `project_contact_phone` VARCHAR(50) NULL,
                `project_manager_name` VARCHAR(64) NULL,
                `project_manager_mail` VARCHAR(64) NULL,
                `project_manager_phone` VARCHAR(50) NULL,
                `experiment_handler_name` VARCHAR(64) NULL,
                `experiment_handler_mail` VARCHAR(64) NULL,
                `experiment_handler_phone` VARCHAR(255) NULL,
                `project_id` BIGINT NULL,
                `saler_name` VARCHAR(64) NULL,
                `saler_mail` VARCHAR(64) NULL,
                `saler_phone` VARCHAR(64) NULL,
                `customer_company` VARCHAR(255) NULL,
                `db_address` VARCHAR(255) NULL,
                `report_auditor_mail` VARCHAR(255) NULL,
                `report_auditor_name` VARCHAR(255) NULL,
                `report_audit_phone` VARCHAR(255) NULL,
                `species_abb` VARCHAR(255) NULL,
                `species_eng_abb` VARCHAR(255) NULL,
                `second_level_code` VARCHAR(64) NULL,
                `contract_no` VARCHAR(64) NULL,
                `single_cell_again_flag` TINYINT NULL COMMENT '单细胞是否允许重新分析：1允许，0不允许',
                `synced_at` DATETIME NOT NULL,
                PRIMARY KEY (`id`),
                KEY `ix_project_lims_info_cache_project_no` (`project_no`),
                KEY `ix_project_lims_info_cache_project_name` (`project_name`),
                KEY `ix_project_lims_info_cache_link_type` (`link_type`),
                KEY `ix_project_lims_info_cache_customer_company` (`customer_company`),
                KEY `ix_project_lims_info_cache_second_level_code` (`second_level_code`),
                KEY `ix_project_lims_info_cache_species_abb` (`species_abb`)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='LIMS 项目信息本地缓存'
            ''',
            '''
            CREATE TABLE IF NOT EXISTS `project_lims_sync_log` (
                `id` BIGINT NOT NULL AUTO_INCREMENT,
                `status` VARCHAR(20) NOT NULL,
                `total` INT NOT NULL DEFAULT 0,
                `synced` INT NOT NULL DEFAULT 0,
                `error_message` TEXT NULL,
                `started_at` DATETIME NOT NULL,
                `finished_at` DATETIME NULL,
                PRIMARY KEY (`id`),
                KEY `ix_project_lims_sync_log_started_at` (`started_at`)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='LIMS 项目信息同步日志'
            ''',
        )

    def _column_exists_query(self, column_name: str) -> tuple[Any, dict[str, str]]:
        return (
            text(
                'SELECT COUNT(*) AS total FROM information_schema.COLUMNS '
                'WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = :table_name AND COLUMN_NAME = :column_name'
            ),
            {'table_name': self.cache_table_name, 'column_name': column_name},
        )

    async def _ensure_cache_column(self, db: AsyncSession, column_name: str, column_definition: str) -> None:
        stmt, params = self._column_exists_query(column_name)
        result = await db.execute(stmt, params)
        if int((result.mappings().first() or {}).get('total') or 0) == 0:
            await db.execute(
                text(f'ALTER TABLE `{self.cache_table_name}` ADD COLUMN `{column_name}` {column_definition}')
            )

    def _ensure_cache_column_sync(self, db: Session, column_name: str, column_definition: str) -> None:
        stmt, params = self._column_exists_query(column_name)
        result = db.execute(stmt, params)
        if int((result.mappings().first() or {}).get('total') or 0) == 0:
            db.execute(text(f'ALTER TABLE `{self.cache_table_name}` ADD COLUMN `{column_name}` {column_definition}'))

    async def list_cached_projects(
        self,
        db: AsyncSession,
        *,
        keyword: str | None = None,
        project_no: str | None = None,
        project_name: str | None = None,
        customer_company: str | None = None,
        second_level_code: str | None = None,
        page: int = 1,
        size: int = 20,
    ) -> dict[str, Any]:
        await self._ensure_cache_tables_once(db)
        page = max(page, 1)
        size = min(max(size, 1), 100)
        offset = (page - 1) * size
        where_sql, params = self._build_named_filters(
            keyword=keyword,
            project_no=project_no,
            project_name=project_name,
            customer_company=customer_company,
            second_level_code=second_level_code,
        )
        columns_sql = ', '.join([*(f'`{column}`' for column in PROJECT_INFO_COLUMNS), '`synced_at`'])
        count_result = await db.execute(
            text(f'SELECT COUNT(*) AS total FROM `{self.cache_table_name}`{where_sql}'),
            params,
        )
        total = int((count_result.mappings().first() or {}).get('total') or 0)
        list_params = {**params, 'limit': size, 'offset': offset}
        list_result = await db.execute(
            text(
                f'SELECT {columns_sql} FROM `{self.cache_table_name}`{where_sql} '
                'ORDER BY `id` DESC LIMIT :limit OFFSET :offset'
            ),
            list_params,
        )
        items = self._serialize_cached_items(list_result.mappings().all())
        return {
            'items': items,
            'page': page,
            'size': size,
            'total': total,
            'total_pages': math.ceil(total / size) if total else 0,
            'links': {},
        }

    async def resolve_cached_project(self, db: AsyncSession, project_no: str, limit: int = 20) -> dict[str, Any]:
        await self._ensure_cache_tables_once(db)
        cleaned_project_no = project_no.strip()
        if not cleaned_project_no:
            return {'match_type': 'none', 'items': []}

        columns_sql = ', '.join([*(f'`{column}`' for column in PROJECT_INFO_COLUMNS), '`synced_at`'])
        limit = min(max(limit, 1), 50)

        async def fetch_by_condition(condition_sql: str, params: dict[str, Any]) -> list[dict[str, Any]]:
            result = await db.execute(
                text(
                    f'SELECT {columns_sql} FROM `{self.cache_table_name}` '
                    f'WHERE {condition_sql} '
                    'ORDER BY `project_no` ASC, `id` DESC LIMIT :limit'
                ),
                {**params, 'limit': limit},
            )
            return self._serialize_cached_items(result.mappings().all())

        exact_items = await fetch_by_condition('`project_no` = :project_no', {'project_no': cleaned_project_no})
        if len(exact_items) == 1:
            return {'match_type': 'exact', 'items': exact_items}
        if len(exact_items) > 1:
            return {'match_type': 'multiple', 'items': exact_items}

        main_project_no = self._main_project_no(cleaned_project_no)
        if main_project_no != cleaned_project_no:
            main_exact_items = await fetch_by_condition('`project_no` = :project_no', {'project_no': main_project_no})
            if len(main_exact_items) == 1:
                return {'match_type': 'exact', 'items': main_exact_items}
            if len(main_exact_items) > 1:
                return {'match_type': 'multiple', 'items': main_exact_items}

        escaped_prefix = main_project_no.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
        prefix_items = [
            item
            for item in await fetch_by_condition(
                "`project_no` LIKE :project_no_prefix ESCAPE '\\\\'",
                {'project_no_prefix': f'{escaped_prefix}-%'},
            )
            if str(item.get('project_no') or '').startswith(f'{main_project_no}-')
        ]
        if len(prefix_items) == 1:
            return {'match_type': 'prefix', 'items': prefix_items}
        if len(prefix_items) > 1:
            return {'match_type': 'multiple', 'items': prefix_items}
        return {'match_type': 'none', 'items': []}

    async def resolve_cached_main_project(self, db: AsyncSession, project_no: str) -> dict[str, Any]:
        await self._ensure_cache_tables_once(db)
        main_project_no = self._main_project_no(project_no)
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{1,127}', main_project_no):
            raise LimsProjectServiceError('主项目号不合法')
        columns = (
            '`project_no`, `project_name`, `customer_company`, `project_contact_name`, '
            '`species_abb`, `species_eng_abb`'
        )
        escaped_main = main_project_no.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
        result = await db.execute(
            text(
                f'SELECT {columns} FROM `{self.cache_table_name}` '
                "WHERE `project_no` = :main OR `project_no` LIKE :children ESCAPE '\\\\' "
                'ORDER BY `project_no` ASC, `id` DESC'
            ),
            {'main': main_project_no, 'children': f'{escaped_main}-%'},
        )
        rows = [
            dict(row)
            for row in result.mappings().all()
            if row.get('project_no') == main_project_no
            or re.fullmatch(rf'{re.escape(main_project_no)}-\d+', str(row.get('project_no') or ''))
        ]
        return self.merge_main_project_rows(main_project_no, rows)

    async def list_second_level_codes(self, db: AsyncSession) -> dict[str, Any]:
        await self._ensure_cache_tables_once(db)
        result = await db.execute(
            text(
                f'SELECT DISTINCT `second_level_code` FROM `{self.cache_table_name}` '
                "WHERE `second_level_code` IS NOT NULL AND `second_level_code` != '' "
                'ORDER BY `second_level_code` ASC'
            )
        )
        return {
            'items': [str(item['second_level_code']) for item in result.mappings().all()],
        }

    def _fetch_remote_projects(self) -> list[dict[str, Any]]:
        try:
            with self._connect() as conn:
                with conn.cursor() as cursor:
                    remote_columns = self._remote_project_columns(cursor)
                    columns_sql = ', '.join(f'`{column}`' for column in remote_columns)
                    cursor.execute(f'SELECT {columns_sql} FROM `{self.table_name}` ORDER BY `id` ASC')
                    return self._fill_missing_project_columns(cursor.fetchall())
        except LimsProjectServiceError:
            raise
        except Exception as exc:
            log.exception('LIMS 项目信息拉取失败')
            raise LimsProjectServiceError('LIMS 项目信息拉取失败，请稍后重试') from exc

    def _sync_log_insert_statement(self) -> tuple[Any, dict[str, Any]]:
        return (
            text(
                f'INSERT INTO `{self.sync_log_table_name}` '
                '(`status`, `total`, `synced`, `started_at`) '
                'VALUES (:status, :total, :synced, :started_at)'
            ),
            {'status': 'running', 'total': 0, 'synced': 0, 'started_at': self._now()},
        )

    def _sync_log_update_statement(
        self,
        *,
        log_id: int,
        status: str,
        total: int,
        synced: int,
        error_message: str | None = None,
    ) -> tuple[Any, dict[str, Any]]:
        return (
            text(
                f'UPDATE `{self.sync_log_table_name}` '
                'SET `status` = :status, `total` = :total, `synced` = :synced, '
                '`error_message` = :error_message, `finished_at` = :finished_at '
                'WHERE `id` = :id'
            ),
            {
                'id': log_id,
                'status': status,
                'total': total,
                'synced': synced,
                'error_message': error_message,
                'finished_at': self._now(),
            },
        )

    def _cache_insert_statement(self, rows: Sequence[dict[str, Any]]) -> tuple[Any, list[dict[str, Any]]]:
        synced_at = self._now()
        values = [{**row, 'synced_at': synced_at} for row in rows]
        columns = [*PROJECT_INFO_COLUMNS, 'synced_at']
        insert_columns = ', '.join(f'`{column}`' for column in columns)
        bind_columns = ', '.join(f':{column}' for column in columns)
        stmt = text(f'INSERT INTO `{self.cache_table_name}` ({insert_columns}) VALUES ({bind_columns})')
        return stmt, values

    async def _create_sync_log(self, db: AsyncSession) -> int:
        stmt, params = self._sync_log_insert_statement()
        result = await db.execute(stmt, params)
        await db.commit()
        return int(result.lastrowid or 0)

    def _create_sync_log_sync(self, db: Session) -> int:
        stmt, params = self._sync_log_insert_statement()
        result = db.execute(stmt, params)
        db.commit()
        return int(result.lastrowid or 0)

    async def _finish_sync_log(
        self,
        db: AsyncSession,
        *,
        log_id: int,
        status: str,
        total: int,
        synced: int,
        error_message: str | None = None,
    ) -> None:
        stmt, params = self._sync_log_update_statement(
            log_id=log_id, status=status, total=total, synced=synced, error_message=error_message,
        )
        await db.execute(stmt, params)
        await db.commit()

    def _finish_sync_log_sync(
        self,
        db: Session,
        *,
        log_id: int,
        status: str,
        total: int,
        synced: int,
        error_message: str | None = None,
    ) -> None:
        stmt, params = self._sync_log_update_statement(
            log_id=log_id, status=status, total=total, synced=synced, error_message=error_message,
        )
        db.execute(stmt, params)
        db.commit()

    @staticmethod
    def _extract_count(result: Any) -> int:
        if result is None:
            return 0
        try:
            scalar = result.scalar()
        except Exception:
            return 0
        if inspect.iscoroutine(scalar):
            scalar.close()
            return 0
        return scalar if isinstance(scalar, int) else 0

    async def sync_to_cache(self, db: AsyncSession, *, batch_size: int = 500) -> dict[str, Any]:
        async with self._get_sync_lock():
            await self.ensure_cache_tables(db)
            log_id = await self._create_sync_log(db)
            rows: list[dict[str, Any]] = []
            try:
                rows = await asyncio.to_thread(self._fetch_remote_projects)
                if not rows:
                    existing_count = self._extract_count(
                        await db.execute(text(f'SELECT COUNT(*) FROM `{self.cache_table_name}`'))
                    )
                    if existing_count > 0:
                        raise LimsProjectServiceError(
                            f'LIMS 远端返回 0 条记录，已中止覆盖本地 {existing_count} 条缓存数据'
                        )
                await db.execute(text(f'DELETE FROM `{self.cache_table_name}`'))
                if rows:
                    insert_stmt, values = self._cache_insert_statement(rows)
                    for idx in range(0, len(values), batch_size):
                        await db.execute(insert_stmt, values[idx : idx + batch_size])
                await db.commit()
                await self._finish_sync_log(
                    db,
                    log_id=log_id,
                    status='success',
                    total=len(rows),
                    synced=len(rows),
                )
                return {'total': len(rows), 'synced': len(rows), 'status': 'success'}
            except Exception as exc:
                await db.rollback()
                await self._finish_sync_log(
                    db,
                    log_id=log_id,
                    status='error',
                    total=len(rows),
                    synced=0,
                    error_message=str(exc),
                )
                if isinstance(exc, LimsProjectServiceError):
                    raise
                log.exception('LIMS 项目信息同步失败')
                raise LimsProjectServiceError('LIMS 项目信息同步失败，请稍后重试') from exc

    def sync_to_cache_sync(self, db: Session, *, batch_size: int = 500) -> dict[str, Any]:
        self.ensure_cache_tables_sync(db)
        log_id = self._create_sync_log_sync(db)
        rows: list[dict[str, Any]] = []
        try:
            rows = self._fetch_remote_projects()
            if not rows:
                existing_count = self._extract_count(
                    db.execute(text(f'SELECT COUNT(*) FROM `{self.cache_table_name}`'))
                )
                if existing_count > 0:
                    raise LimsProjectServiceError(
                        f'LIMS 远端返回 0 条记录，已中止覆盖本地 {existing_count} 条缓存数据'
                    )
            db.execute(text(f'DELETE FROM `{self.cache_table_name}`'))
            if rows:
                insert_stmt, values = self._cache_insert_statement(rows)
                for idx in range(0, len(values), batch_size):
                    db.execute(insert_stmt, values[idx : idx + batch_size])
            db.commit()
            self._finish_sync_log_sync(
                db,
                log_id=log_id,
                status='success',
                total=len(rows),
                synced=len(rows),
            )
            return {'total': len(rows), 'synced': len(rows), 'status': 'success'}
        except Exception as exc:
            db.rollback()
            self._finish_sync_log_sync(
                db,
                log_id=log_id,
                status='error',
                total=len(rows),
                synced=0,
                error_message=str(exc),
            )
            if isinstance(exc, LimsProjectServiceError):
                raise
            log.exception('LIMS 项目信息同步失败')
            raise LimsProjectServiceError('LIMS 项目信息同步失败，请稍后重试') from exc

    async def sync_status(self, db: AsyncSession) -> dict[str, Any]:
        await self._ensure_cache_tables_once(db)
        count_result = await db.execute(text(f'SELECT COUNT(*) AS total FROM `{self.cache_table_name}`'))
        cached_total = int((count_result.mappings().first() or {}).get('total') or 0)
        log_result = await db.execute(
            text(
                f'SELECT * FROM `{self.sync_log_table_name}` '
                'ORDER BY `started_at` DESC, `id` DESC LIMIT 1'
            )
        )
        log = dict(log_result.mappings().first() or {})
        return {
            'cached_total': cached_total,
            'last_sync_status': log.get('status'),
            'last_sync_total': log.get('total'),
            'last_sync_synced': log.get('synced'),
            'last_sync_error': log.get('error_message'),
            'last_sync_started_at': str(log['started_at']) if log.get('started_at') else None,
            'last_sync_finished_at': str(log['finished_at']) if log.get('finished_at') else None,
        }
