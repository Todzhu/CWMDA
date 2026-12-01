<div align="center">

<img alt="CWMDA Logo" width="120" src="https://wu-clan.github.io/picx-images-hosting/logo/fba.png">

# CWMDA Backend

中西医多组学数据分析云平台后端 (Cloud-based Multi-omics Data Analysis)

简体中文 | [English](./README.en.md)

[![Python](https://img.shields.io/badge/python-3.10%2B-blue)](https://www.python.org/downloads/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16.0%2B-%23336791)](https://www.postgresql.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.128%2B-009688)](https://fastapi.tiangolo.com/)
[![Celery](https://img.shields.io/badge/Celery-5.6%2B-37814A)](https://docs.celeryq.dev/)

</div>

---

## 📖 项目简介

CWMDA Backend 是一个面向生物信息学的企业级多组学数据分析云平台后端，基于 [FastAPI Best Architecture](https://github.com/fastapi-practices/fastapi_best_architecture) 构建。提供完整的用户认证、权限管理、异步任务调度和配置驱动的云端分析工具执行能力。

### 核心特性

- 🚀 **高性能异步框架** - 基于 FastAPI + Granian，支持高并发请求处理
- 🔐 **完善的权限体系** - JWT 认证 + RBAC 权限控制 + 数据权限过滤
- ⚡ **异步任务调度** - Celery + Redis/RabbitMQ 支持后台分析任务
- 🧬 **配置化分析工具** - JSON Schema 驱动的 R/Python 脚本执行引擎
- 📊 **多环境支持** - Singularity、Conda、Docker 容器化运行环境
- 🐳 **容器化部署** - 完整的 Docker Compose 编排方案

---

## 🏗️ 技术架构

### 伪三层架构

| 层级 | 目录 | 说明 |
|------|------|------|
| 视图层 | `api/` | 路由定义与请求处理 |
| 数据传输 | `schema/` | Pydantic 模型校验 |
| 业务逻辑 | `service/` | 核心业务逻辑 |
| 数据访问 | `crud/` | 数据库 CRUD 操作 |
| 数据模型 | `model/` | SQLAlchemy ORM 模型 |

### 目录结构

```
backend/
├── alembic/            # 数据库迁移
├── app/                # 业务应用模块
│   ├── admin/          # 系统管理（用户、角色、菜单、部门等）
│   ├── cloudTools/     # 云端分析工具（核心模块）
│   ├── scPipeline/     # 单细胞分析流程
│   └── task/           # Celery 异步任务
├── common/             # 公共组件
├── core/               # 核心配置
├── database/           # 数据库连接
├── middleware/         # 中间件
├── plugin/             # 插件系统
├── scripts/            # R/Python 分析脚本
└── tools/              # 命令行工具
```

---

## 🚀 快速开始

### 环境要求

- Python 3.10+
- PostgreSQL 16+ 或 MySQL 8.0+
- Redis 7.0+
- R 4.0+ / Python 分析环境

### 安装步骤

**1. 克隆仓库**

```bash
git clone https://github.com/your-repo/cwmda-backend.git
cd cwmda-backend
```

**2. 安装依赖**

```bash
# 推荐使用 uv
uv sync

# 或使用 pip
pip install -r requirements.txt
```

**3. 初始化项目**

```bash
# 自动化初始化
fba init --auto

# 或手动初始化（需要先配置 .env）
fba init
```

**4. 启动服务**

```bash
# 开发模式
fba run

# 启动 Celery Worker（分析任务执行）
fba celery worker
```

访问 API 文档：`http://127.0.0.1:8000/docs`

---

## 🧬 云端分析工具

### 配置驱动架构

分析工具通过 JSON Schema 配置化定义，无需编写前端代码：

```json
{
  "input_schema": {
    "files": [
      {"key": "data", "label": "表达矩阵", "required": true}
    ]
  },
  "param_schema": {
    "properties": {
      "log_fc": {"type": "number", "title": "Log2FC 阈值", "default": 1.0},
      "p_value": {"type": "number", "title": "P值阈值", "default": 0.05}
    }
  },
  "output_config": {
    "outputs": [
      {"key": "volcano", "type": "echarts", "title": "火山图"},
      {"key": "result", "type": "table", "title": "差异基因表"}
    ]
  }
}
```

### 运行环境支持

| 环境类型 | 说明 |
|----------|------|
| `system` | 系统默认 R/Python |
| `singularity` | Singularity 容器 (.sif) |
| `conda` | Conda 环境 |
| `docker` | Docker 容器 |

### 任务执行流程

1. 用户提交分析参数和数据
2. 后端创建任务记录，推送到 Celery 队列
3. Worker 在指定环境中执行 R/Python 脚本
4. 脚本输出 JSON 结果到任务目录
5. 前端轮询/WebSocket 获取结果并渲染

---

## ⚙️ 命令行工具

```bash
# 查看帮助
fba --help

# 初始化项目
fba init [--auto]

# 运行服务
fba run                     # 启动 API 服务
fba celery worker           # 启动 Celery Worker
fba celery beat             # 启动定时任务
fba celery flower           # 启动任务监控面板

# 插件管理
fba add --repo-url <URL>    # 安装插件
```

---

## 🔧 配置说明

### 环境变量 (.env)

```ini
# 环境模式
ENVIRONMENT='dev'

# 数据库配置
DATABASE_TYPE='postgresql'
DATABASE_HOST='127.0.0.1'
DATABASE_PORT=5432
DATABASE_USER='postgres'
DATABASE_PASSWORD='password'

# Redis 配置
REDIS_HOST='127.0.0.1'
REDIS_PORT=6379

# Token 密钥
TOKEN_SECRET_KEY='your_secret_key'

# 分析任务配置
MEDIAN_DIR='/data/median'    # 分析任务输出目录
```

---

## 宿主机热修验收

在预发布宿主机上使用本次发布目录的 `fba-ctl.sh`。测试实例使用独立的数据库、Redis、端口和 `MEDIAN_DIR`。更换代码目录时，用 `FBA_ENV_FILE` 指定私有配置，用 `REPORT_TEMPLATES_ROOT` 指定现有普通报告模板目录。保留已有数据目录的绝对路径。若旧版本曾将云工具文件写入发布目录的 backend/median，而其他任务使用自定义目录，切换前须核对两处数据并备份，避免历史文件无法访问。科学 Python、R 和 fastp 路径须与该宿主机安装位置一致。

1. 在依赖服务就绪后，从发布目录运行 `./fba-ctl.sh start`、`./fba-ctl.sh start-celery` 和 `./fba-ctl.sh start-beat`。通过 API 实际登录测试账号。
2. 在同一应用环境运行 `celery -A backend.app.task.celery inspect active_queues`，核对通用、分析、单细胞流程和质控四个 worker 的订阅与该实例配置一致。
3. 用合成输入分别提交云工具分析、普通报告、单细胞步骤和单细胞质控报告。记录任务 ID、终态和下载文件，核对文件可读且对应本次输入。
4. 运行 `python -m pytest -q backend/tests/scPipeline/test_download_cache.py`，测试使用临时目录验证过期下载包可清理，当前结果引用的旧分析目录仍可读。

## 🐳 Docker 部署

```bash
# 启动所有服务
docker-compose up -d

# 查看日志
docker-compose logs -f backend
```

---

## 📝 开发指南

### 添加新的分析工具

1. 在 `backend/scripts/` 下编写 R/Python 分析脚本
2. 脚本需接收命令行参数并输出 JSON 结果
3. 在数据库 `cloud_tool` 表中配置工具的 Schema
4. 前端自动根据配置渲染界面

### 分析脚本规范

```r
# 命令行参数
args <- commandArgs(trailingOnly = TRUE)
input_file <- args[1]
output_dir <- args[2]
log_fc <- as.numeric(args[3])

# 分析逻辑
# ...

# 输出结果（必须输出 JSON 文件到 output_dir）
jsonlite::write_json(result, file.path(output_dir, "result.json"))
```

---

## 📄 许可证

本项目基于 [MIT](./LICENSE) 许可证开源。

---

## 🔗 相关链接

- [前端项目](../fronted/README.md)
- [FastAPI Best Architecture 文档](https://fastapi-practices.github.io/fastapi_best_architecture_docs/)
- [FastAPI 官方文档](https://fastapi.tiangolo.com/)
- [Celery 官方文档](https://docs.celeryq.dev/)
