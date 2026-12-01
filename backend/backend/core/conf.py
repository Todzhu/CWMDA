import shutil

from functools import cache
from re import Pattern
from typing import Any, Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, PydanticBaseSettingsSource, SettingsConfigDict

from backend.core.path_conf import ENV_EXAMPLE_FILE_PATH, ENV_FILE_PATH
from backend.plugin.settings_source import PluginSettingsSource


class Settings(BaseSettings):
    """全局配置"""

    model_config = SettingsConfigDict(
        env_file=ENV_FILE_PATH,
        env_file_encoding='utf-8',
        extra='allow',
        case_sensitive=True,
    )

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        """自定义配置源优先级"""
        return env_settings, dotenv_settings, PluginSettingsSource(settings_cls)

    # .env 当前环境
    ENVIRONMENT: Literal['dev', 'prod']

    # FastAPI
    FASTAPI_API_V1_PATH: str = '/api/v1'
    FASTAPI_TITLE: str = 'Bioinfo'
    FASTAPI_DESCRIPTION: str = '生信分析流程、工具接口开发'
    FASTAPI_DOCS_URL: str = '/docs'
    FASTAPI_REDOC_URL: str = '/redoc'
    FASTAPI_OPENAPI_URL: str | None = '/openapi'
    FASTAPI_STATIC_FILES: bool = True

    # .env 数据库
    DATABASE_TYPE: Literal['mysql', 'postgresql']
    DATABASE_HOST: str
    DATABASE_PORT: int
    DATABASE_USER: str
    DATABASE_PASSWORD: str

    # 数据库
    DATABASE_ECHO: bool | Literal['debug'] = False
    DATABASE_POOL_ECHO: bool | Literal['debug'] = False
    DATABASE_SCHEMA: str = 'fba'
    DATABASE_CHARSET: str = 'utf8mb4'
    DATABASE_PK_MODE: Literal['autoincrement', 'snowflake'] = 'autoincrement'

    # .env Redis
    REDIS_HOST: str
    REDIS_PORT: int
    REDIS_PASSWORD: str
    REDIS_DATABASE: int

    # Redis
    REDIS_TIMEOUT: int = 5

    # 缓存
    CACHE_LOCAL_ENABLED: bool = True
    CACHE_LOCAL_MAXSIZE: int = 100000
    CACHE_LOCAL_TTL: int = 60 * 60 * 2  # 2 小时
    CACHE_REDIS_TTL: int = 60 * 60 * 2  # 2 小时
    CACHE_CONFIG_REDIS_PREFIX: str = 'fba:cache:config'
    CACHE_DICT_REDIS_PREFIX: str = 'fba:cache:dict'
    CACHE_PUBSUB_CHANNEL: str = 'fba:cache:invalidate'
    CACHE_PUBSUB_RECONNECT_DELAY: int = 5  # 重连延迟（秒）
    CACHE_PUBSUB_MAX_RECONNECT_ATTEMPTS: int = 10  # 最大重连次数

    # .env Snowflake
    SNOWFLAKE_ENABLED: bool = False
    SNOWFLAKE_DATACENTER_ID: int | None = None
    SNOWFLAKE_WORKER_ID: int | None = None

    # Snowflake
    SNOWFLAKE_REDIS_PREFIX: str = 'fba:snowflake'
    SNOWFLAKE_HEARTBEAT_INTERVAL_SECONDS: int = 30
    SNOWFLAKE_NODE_TTL_SECONDS: int = 60

    # .env Token
    TOKEN_SECRET_KEY: str  # 密钥 secrets.token_urlsafe(32)

    # Token
    TOKEN_ALGORITHM: str = 'HS256'
    TOKEN_EXPIRE_SECONDS: int = 60 * 60 * 24  # 1 天
    TOKEN_REFRESH_EXPIRE_SECONDS: int = 60 * 60 * 24 * 7  # 7 天
    TOKEN_REDIS_PREFIX: str = 'fba:token'
    TOKEN_EXTRA_INFO_REDIS_PREFIX: str = 'fba:token_extra_info'
    TOKEN_ONLINE_REDIS_PREFIX: str = 'fba:token_online'
    TOKEN_REFRESH_REDIS_PREFIX: str = 'fba:refresh_token'
    TOKEN_REQUEST_PATH_EXCLUDE: list[str] = [  # JWT / RBAC 路由白名单
        f'{FASTAPI_API_V1_PATH}/auth/login',
    ]
    TOKEN_REQUEST_PATH_EXCLUDE_PATTERN: list[Pattern[str]] = []  # JWT / RBAC 路由白名单（正则）

    # 用户安全
    USER_LOCK_REDIS_PREFIX: str = 'fba:user:lock'
    USER_LOCK_THRESHOLD: int = 5  # 用户密码错误锁定阈值，0 表示禁用锁定
    USER_LOCK_SECONDS: int = 60 * 5  # 5 分钟
    USER_PASSWORD_EXPIRY_DAYS: int = 365  # 用户密码有效期，0 表示永不过期
    USER_PASSWORD_REMINDER_DAYS: int = 7  # 用户密码到期提醒，0 表示不提醒
    USER_PASSWORD_HISTORY_CHECK_COUNT: int = 3
    USER_PASSWORD_MIN_LENGTH: int = 6
    USER_PASSWORD_MAX_LENGTH: int = 32
    USER_PASSWORD_REQUIRE_SPECIAL_CHAR: bool = False
    PASSWORD_RESET_REDIS_PREFIX: str = 'fba:auth:password-reset'
    PASSWORD_RESET_CAPTCHA_EXPIRE_SECONDS: int = 60 * 10
    PASSWORD_RESET_SEND_COOLDOWN_SECONDS: int = 60
    PASSWORD_RESET_SEND_LIMIT_PER_HOUR: int = 5
    PASSWORD_RESET_MAX_VERIFY_ATTEMPTS: int = 5
    PASSWORD_RESET_LOCK_SECONDS: int = 30

    # 登录
    LOGIN_CAPTCHA_ENABLED: bool = True
    LOGIN_CAPTCHA_REDIS_PREFIX: str = 'fba:login:captcha'
    LOGIN_CAPTCHA_EXPIRE_SECONDS: int = 60 * 5  # 5 分钟
    LOGIN_FAILURE_PREFIX: str = 'fba:login:failure'

    # JWT
    JWT_USER_REDIS_PREFIX: str = 'fba:user'

    # RBAC
    RBAC_ROLE_MENU_MODE: bool = True
    RBAC_ROLE_MENU_EXCLUDE: list[str] = []

    # Cookie
    COOKIE_REFRESH_TOKEN_KEY: str = 'fba_refresh_token'
    COOKIE_REFRESH_TOKEN_EXPIRE_SECONDS: int = 60 * 60 * 24 * 7  # 7 天
    COOKIE_SECURE: bool = False
    COOKIE_SAMESITE: Literal['lax', 'strict', 'none'] = 'lax'
    COOKIE_PATH: str = f'{FASTAPI_API_V1_PATH}/auth'
    COOKIE_DOMAIN: str | None = None

    # SinglecellLab 内部接入配置；未部署实验室时不影响主系统启动。
    SINGLECELL_LAB_UPSTREAM: str = 'http://127.0.0.1:18574'
    SINGLECELL_LAB_PROXY_TOKEN_FILE: str = '/home/ztt/development/SinglecellLab/work/runtime/service/cwmda-proxy.key'

    # 外部化数据与资产根目录（留空时回退到历史默认位置，保证平滑兼容）
    MEDIAN_DIR: str = ''
    TOOLS_DIR: str = ''
    REPORT_TEMPLATES_ROOT: str = ''

    # 数据权限
    DATA_PERMISSION_MODEL_EXCLUDE: list[str] = [  # 排除允许进行数据过滤的 SQLA 模型
        'DataScope',
        'DataRule',
        'sys_role_data_scope',
        'sys_data_scope_rule',
    ]
    DATA_PERMISSION_COLUMN_EXCLUDE: list[str] = [  # 排除允许进行数据过滤的 SQLA 模型列
        'id',
        'sort',
        'del_flag',
        'created_time',
        'updated_time',
    ]
    DATA_PERMISSION_MODEL_TEMPLATE_VARIABLES: list[dict[str, str]] = [  # 数据规则模型可用模板变量
        {'key': '__ALL__', 'comment': '所有模型'},
    ]
    DATA_PERMISSION_COLUMN_TEMPLATE_VARIABLES: list[dict[str, str]] = [  # 数据规则字段可用模板变量
        {'key': '__dept_id__', 'comment': '部门 ID'},
        {'key': '__created_by__', 'comment': '创建者'},
    ]
    DATA_PERMISSION_TEMPLATE_VARIABLES: list[dict[str, str]] = [  # 数据规则值可用模板变量
        {'key': '${user_id}', 'comment': '当前登录用户 ID'},
        {'key': '${dept_id}', 'comment': '当前登录用户部门 ID'},
        {'key': '${now}', 'comment': '当前时间'},
    ]

    # Socket.IO
    WS_SESSION_REDIS_PREFIX: str = 'fba:ws:session'

    # CORS
    CORS_ALLOWED_ORIGINS: list[str] = [  # 末尾不带斜杠
        'http://127.0.0.1',
        'http://localhost:5173',
        'http://172.30.10.205:5173',
        'http://172.30.10.216:5173'
    ]
    CORS_EXPOSE_HEADERS: list[str] = [
        'X-Request-ID',
    ]

    # 中间件配置
    MIDDLEWARE_CORS: bool = True

    # 请求限制配置
    REQUEST_LIMITER_REDIS_PREFIX: str = 'fba:limiter'
    TRUSTED_PROXY_CIDRS: list[str] = ['127.0.0.1/32', '::1/128', '172.10.10.0/24', '172.18.0.0/16']

    # 时间配置
    DATETIME_TIMEZONE: str = 'Asia/Shanghai'
    DATETIME_FORMAT: str = '%Y-%m-%d %H:%M:%S'

    # 文件上传
    UPLOAD_READ_SIZE: int = 1024
    UPLOAD_FILE_SIZE_MAX: int = 1024 * 1024 * 1024  # 1 GB
    REQUEST_BODY_SIZE_MAX: int = 16 * 1024 * 1024  # 16 MB（JSON / 表单等）
    REQUEST_MULTIPART_BODY_SIZE_MAX: int = UPLOAD_FILE_SIZE_MAX + 16 * 1024 * 1024
    USER_STORAGE_QUOTA_BYTES: int = 10 * 1024 * 1024 * 1024  # 10 GB
    USER_TEMP_STORAGE_QUOTA_BYTES: int = 2 * 1024 * 1024 * 1024  # 2 GB
    TEMP_FILE_TTL_SECONDS: int = 24 * 60 * 60
    TEMP_FILE_CLEANUP_INTERVAL_SECONDS: int = 60 * 60
    UPLOAD_ARCHIVE_MAX_FILE_COUNT: int = 10_000
    UPLOAD_ARCHIVE_MAX_EXTRACTED_SIZE: int = 10 * 1024 * 1024 * 1024  # 10 GB
    UPLOAD_ARCHIVE_MAX_COMPRESSION_RATIO: int = 200
    UPLOAD_ARCHIVE_ALLOW_RAR: bool = False
    ANALYSIS_INLINE_CONTENT_SIZE_MAX: int = 10 * 1024 * 1024  # 10 MB
    ANALYSIS_TASK_MAX_ACTIVE_PER_USER: int = 3
    ANALYSIS_TASK_MAX_ACTIVE_GLOBAL: int = 20
    ANALYSIS_TASK_PENDING_TIMEOUT_SECONDS: int = 30 * 60
    ANALYSIS_TASK_RUNNING_TIMEOUT_SECONDS: int = 48 * 60 * 60
    ANALYSIS_TASK_RECONCILE_INTERVAL_SECONDS: int = 5 * 60
    ANALYSIS_PROCESS_MEMORY_LIMIT_BYTES: int = 32 * 1024 * 1024 * 1024  # 32 GB
    ANALYSIS_PROCESS_CPU_LIMIT_SECONDS: int = 24 * 60 * 60
    ANALYSIS_DOCKER_MEMORY_LIMIT: str = '32g'
    ANALYSIS_DOCKER_CPU_LIMIT: float = 8.0
    UPLOAD_IMAGE_EXT_INCLUDE: list[str] = ['jpg', 'jpeg', 'png', 'gif', 'webp']
    UPLOAD_IMAGE_SIZE_MAX: int = 5 * 1024 * 1024  # 5 MB
    UPLOAD_VIDEO_EXT_INCLUDE: list[str] = ['mp4', 'mov', 'avi', 'flv']
    UPLOAD_VIDEO_SIZE_MAX: int = 20 * 1024 * 1024  # 20 MB

    # 分析文件预览
    ANALYSIS_PREVIEW_PYTHON_BIN: str = ''
    ANALYSIS_PREVIEW_RSCRIPT_BIN: str = ''
    ANALYSIS_PREVIEW_TIMEOUT_SECONDS: int = 120


    # 演示模式配置
    DEMO_MODE: bool = False
    DEMO_MODE_EXCLUDE: set[tuple[str, str]] = {
        ('POST', f'{FASTAPI_API_V1_PATH}/auth/login'),
        ('POST', f'{FASTAPI_API_V1_PATH}/auth/logout'),
        ('GET', f'{FASTAPI_API_V1_PATH}/auth/captcha'),
        ('POST', f'{FASTAPI_API_V1_PATH}/auth/refresh'),
    }

    # IP 定位配置
    IP_LOCATION_PARSE: Literal['online', 'offline', 'false'] = 'offline'
    IP_LOCATION_REDIS_PREFIX: str = 'fba:ip:location'
    IP_LOCATION_EXPIRE_SECONDS: int = 60 * 60 * 24  # 1 天

    # Trace ID
    TRACE_ID_REQUEST_HEADER_KEY: str = 'X-Request-ID'
    TRACE_ID_LOG_LENGTH: int = 32  # UUID 长度，必须小于等于 32
    TRACE_ID_LOG_DEFAULT_VALUE: str = '-'

    # 日志
    LOG_FORMAT: str = (
        '<green>{time:YYYY-MM-DD HH:mm:ss.SSS}</> | <lvl>{level: <8}</> | <cyan>{request_id}</> | <lvl>{message}</>'
    )

    # 日志（控制台）
    LOG_STD_LEVEL: str = 'INFO'

    # 日志（文件）
    LOG_FILE_ACCESS_LEVEL: str = 'INFO'
    LOG_FILE_ERROR_LEVEL: str = 'ERROR'
    LOG_ACCESS_FILENAME: str = 'fba_access.log'
    LOG_ERROR_FILENAME: str = 'fba_error.log'

    # 操作日志
    OPERA_LOG_PATH_EXCLUDE: list[str] = [
        '/favicon.ico',
        '/docs',
        '/redoc',
        '/openapi',
        f'{FASTAPI_API_V1_PATH}/auth/login/swagger',
        f'{FASTAPI_API_V1_PATH}/auth/password-reset/email-captcha',
        f'{FASTAPI_API_V1_PATH}/auth/password-reset',
        f'{FASTAPI_API_V1_PATH}/oauth2/github/callback',
        f'{FASTAPI_API_V1_PATH}/oauth2/google/callback',
    ]
    OPERA_LOG_PATH_EXCLUDE_PREFIX: list[str] = [
        f'{FASTAPI_API_V1_PATH}/sys/analysis-tools/tools/data/',
    ]
    OPERA_LOG_REDACT_KEYS: list[str] = [
        'password',
        'old_password',
        'new_password',
        'confirm_password',
        'captcha',
        'token',
        'access_token',
        'refresh_token',
        'api_key',
        'secret',
    ]
    OPERA_LOG_OMIT_KEYS: list[str] = ['file_contents']
    OPERA_LOG_BODY_READ_MAX_BYTES: int = 64 * 1024
    OPERA_LOG_VALUE_MAX_BYTES: int = 2 * 1024
    OPERA_LOG_SERIALIZED_MAX_BYTES: int = 10 * 1024
    OPERA_LOG_QUEUE_MAXSIZE: int = 100000
    OPERA_LOG_QUEUE_BATCH_CONSUME_SIZE: int = 100
    OPERA_LOG_QUEUE_TIMEOUT: int = 60  # 1 分钟

    # Plugin 配置
    PLUGIN_REQUIRED: list[str] = ['dict']
    PLUGIN_PIP_CHINA: bool = True
    PLUGIN_PIP_INDEX_URL: str = 'https://mirrors.aliyun.com/pypi/simple/'
    PLUGIN_PIP_MAX_RETRY: int = 3
    PLUGIN_REDIS_PREFIX: str = 'fba:plugin'

    # I18n 配置
    I18N_DEFAULT_LANGUAGE: str = 'zh-CN'

    # Grafana
    GRAFANA_METRICS_ENABLE: bool = False
    GRAFANA_OTLP_GRPC_ENDPOINT: str = 'fba_alloy:4317'

    ##################################################
    # [ App ] task
    ##################################################
    # .env Redis
    CELERY_BROKER_REDIS_DATABASE: int

    # .env RabbitMQ
    # docker run -d --hostname fba-mq --name fba-mq  -p 5672:5672 -p 15672:15672 rabbitmq:latest
    CELERY_RABBITMQ_HOST: str
    CELERY_RABBITMQ_PORT: int
    CELERY_RABBITMQ_USERNAME: str
    CELERY_RABBITMQ_PASSWORD: str

    # 基础配置
    CELERY_BROKER: Literal['rabbitmq', 'redis'] = 'redis'
    CELERY_RABBITMQ_VHOST: str = ''
    CELERY_REDIS_PREFIX: str = 'fba:celery'
    CELERY_TASK_MAX_RETRIES: int = 5

    # 单细胞 FASTQ 质控报告
    SC_QC_RAWDATA_ROOT: str = '/mnt/NexData_file/nas/rawdata'
    SC_QC_YEAR_DIR_GLOB: str = 'rawdata-sc-*'
    SC_QC_FASTP_BIN: str = '/home/ztt/.local/bin/fba-fastp-0.24.0'
    SC_QC_RSCRIPT_BIN: str = '/home/ztt/mambaforge/envs/rpy/bin/Rscript'
    SC_QC_FASTP_THREADS: int = 8
    SC_QC_SAMPLE_TIMEOUT_SECONDS: int = 60 * 60 * 24
    SC_QC_TASK_TIMEOUT_SECONDS: int = 60 * 60 * 24 * 7
    SC_QC_CELERY_QUEUE: str = 'single_cell_qc'
    SC_QC_REPORT_TEMPLATE_VERSION: str = '20260813-4-detailed'

    # LIMS 只读数据库；口令只能来自私有 .env
    LIMS_DB_HOST: str = '172.30.10.208'
    LIMS_DB_PORT: int = 3306
    LIMS_DB_USER: str = 'readonly_ztt'
    LIMS_DB_PASSWORD: str = ''
    LIMS_DB_NAME: str = 'yunqike-clothing'

    # 单细胞分析流程（scPipeline）任务资源
    SC_PIPELINE_DATA_ROOT: str = '/mnt/NexData_file/nas/outputdata/cellranger_out'
    SC_PIPELINE_RDS_RSCRIPT_BIN: str = ''
    SC_PIPELINE_STEP_TIMEOUT_SECONDS: int = 60 * 60 * 24
    SC_PIPELINE_THREADS: int = Field(default=8, ge=1)
    SC_PIPELINE_CONCURRENCY: int = Field(default=1, ge=1)
    SC_PIPELINE_QUEUE: str = Field(default='sc_pipeline', pattern=r'^[A-Za-z0-9_.-]+$')

    # 通用分析任务（云工具 / 常规报告）独立队列，避免阻塞轻量 gevent 队列
    ANALYSIS_CELERY_QUEUE: str = Field(default='analysis', pattern=r'^[A-Za-z0-9_.-]+$')
    ANALYSIS_CELERY_CONCURRENCY: int = Field(default=4, ge=1)

    ##################################################
    # [ Plugin ] code_generator
    ##################################################
    CODE_GENERATOR_DOWNLOAD_ZIP_FILENAME: str

    ##################################################
    # [ Plugin ] oauth2
    ##################################################
    # .env
    OAUTH2_GITHUB_CLIENT_ID: str
    OAUTH2_GITHUB_CLIENT_SECRET: str
    OAUTH2_GOOGLE_CLIENT_ID: str
    OAUTH2_GOOGLE_CLIENT_SECRET: str

    # 基础配置（in plugin.toml）
    OAUTH2_STATE_REDIS_PREFIX: str
    OAUTH2_STATE_EXPIRE_SECONDS: int
    OAUTH2_EXCHANGE_REDIS_PREFIX: str
    OAUTH2_EXCHANGE_EXPIRE_SECONDS: int
    OAUTH2_GITHUB_REDIRECT_URI: str
    OAUTH2_GOOGLE_REDIRECT_URI: str
    OAUTH2_FRONTEND_LOGIN_REDIRECT_URI: str
    OAUTH2_FRONTEND_BINDING_REDIRECT_URI: str

    ##################################################
    # [ Plugin ] email
    ##################################################
    # .env
    EMAIL_USERNAME: str
    EMAIL_PASSWORD: str

    # 基础配置（in plugin.toml）
    EMAIL_HOST: str
    EMAIL_PORT: int
    EMAIL_SSL: bool
    EMAIL_CAPTCHA_REDIS_PREFIX: str
    EMAIL_CAPTCHA_EXPIRE_SECONDS: int

    @model_validator(mode='before')
    @classmethod
    def check_env(cls, values: Any) -> Any:
        """检查环境变量"""
        if values.get('ENVIRONMENT') == 'prod':
            # 生产环境默认关闭 OpenAPI 文档与开发态静态目录挂载；
            # 不强行覆写 CELERY_BROKER（保留 Redis）或强制开启 Grafana/OTel。
            if 'FASTAPI_OPENAPI_URL' not in values:
                values['FASTAPI_OPENAPI_URL'] = None
            if 'FASTAPI_STATIC_FILES' not in values:
                values['FASTAPI_STATIC_FILES'] = False

        return values


@cache
def get_settings() -> Settings:
    """获取全局配置单例"""
    if not ENV_FILE_PATH.exists() and ENV_EXAMPLE_FILE_PATH.exists():
        shutil.copy(ENV_EXAMPLE_FILE_PATH, ENV_FILE_PATH)
    return Settings()


# 创建全局配置实例
settings = get_settings()
