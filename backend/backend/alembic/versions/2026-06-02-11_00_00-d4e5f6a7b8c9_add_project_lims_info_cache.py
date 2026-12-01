"""add project lims info cache

Revision ID: d4e5f6a7b8c9
Revises: b2c3d4e5f6a7
Create Date: 2026-06-02 11:00:00

"""
from alembic import op

revision = 'd4e5f6a7b8c9'
down_revision = 'b2c3d4e5f6a7'
branch_labels = None
depends_on = None


def upgrade():
    op.execute(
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
            `synced_at` DATETIME NOT NULL,
            PRIMARY KEY (`id`),
            KEY `ix_project_lims_info_cache_project_no` (`project_no`),
            KEY `ix_project_lims_info_cache_project_name` (`project_name`),
            KEY `ix_project_lims_info_cache_link_type` (`link_type`),
            KEY `ix_project_lims_info_cache_customer_company` (`customer_company`),
            KEY `ix_project_lims_info_cache_second_level_code` (`second_level_code`),
            KEY `ix_project_lims_info_cache_species_abb` (`species_abb`)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='LIMS 项目信息本地缓存'
        '''
    )
    op.execute(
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
        '''
    )


def downgrade():
    op.execute('DROP TABLE IF EXISTS `project_lims_sync_log`')
    op.execute('DROP TABLE IF EXISTS `project_lims_info_cache`')
