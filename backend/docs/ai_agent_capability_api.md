# FBA 生物信息分析平台 — 二期 AI Agent / MCP 能力接口规范（Phase 2 Capability API）

> **文档状态**：Stage 5 交付基线（基于已完成 Stage 0–5 重构后的真实路由与服务契约生成）  
> **适用对象**：二期 AI Agent 编排层、MCP (Model Context Protocol) Server 开发者、自动化生信流水线客户端

---

## 1. 总体接入架构

经过 Stage 0–5 原地重构后，FBA 后端已具备 **清晰的业务域边界、权威的 Schema 自描述能力、隔离的四队列 Celery 计算底座与统一任务中心聚合视图**。二期接入 AI Agent / MCP 时，**无需修改 FBA 底层业务架构**，只需在 FBA 外部（或同进程只读插件层）挂接一层轻量 **MCP Adapter / Agent Gateway**：

```mermaid
flowchart LR
    Agent["LLM / Bioinfo AI Agent"] -->|MCP Protocol| MCP["FBA MCP Server (薄适配层)"]
    MCP -->|HTTPS + Bearer JWT| API["FBA FastAPI Gateway (/api/v1)"]
    API --> Unified["统一任务中心 (/sys/tasks/unified)"]
    API --> Tools["云工具域 (/sys/analysis-tools)"]
    API --> MyData["我的数据域 (/sys/my-data)"]
    API --> ScPipe["单细胞流程域 (/sc-pipeline)"]
    API --> Report["报告中心域 (/sys/reporting)"]
    API --> LIMS["LIMS 项目域 (/project-info)"]
    Tools & ScPipe & Report -->|隔离 4 队列| Celery["Celery: celery / analysis / sc_pipeline / single_cell_qc"]
```

### 核心设计原则

1. **Schema 驱动，零硬编码参数**：Agent 在提交任何计算任务前，必须先调用工具/步骤 Schema 接口获取最新字段定义、类型、上下界与可用模型列表（如 `GET /api/v1/sys/analysis-tools/{pk}`、`GET /api/v1/sc-pipeline/step-schemas`）。
2. **用户态权限继承与最小权限原则**：MCP Server 必须代表具体已认证用户透传 JWT（或受限 Service Token），所有数据读写、任务查看与文件下载天然受限于该用户的 `user_id` 与 RBAC 权限；管理员域（`scope=all`、LIMS 同步、工具配置修改）默认不对普通 Agent 开放。
3. **异步长任务统一观测**：所有生信计算均为异步 Celery 任务。Agent 提交任务后立即返回 `task_id` / `pipeline_id` / `job_id`，通过 `GET /api/v1/sys/tasks/unified`（或各域状态/SSE 接口）跟踪进度，严禁在单次工具调用内阻塞等待数十分钟的计算。
4. **三级操作风险分级**：
   - `read_only`（只读查询/预览/Schema 发现）：Agent 可直接自动执行。
   - `compute_job`（提交/取消计算任务、创建项目、保存产物到网盘）：可自动执行或按预算策略确认，受 Celery 并发与配额约束。
   - `destructive`（删除任务/文件/项目、触发全量 LIMS 同步）：**必须强制要求 Human-in-the-Loop（人工二次确认）**。

---

## 2. 认证、错误与响应契约

### 2.1 认证与租户隔离
- **认证头**：`Authorization: Bearer <access_token>`（由 `/api/v1/auth/login` 签发，支持 refresh token 单飞续期）。
- **用户隔离**：所有业务接口均从 JWT 解析 `request.user.id`，默认仅返回当前用户数据；`/api/v1/sys/tasks/unified?scope=all` 等跨用户查询仅允许 `is_superuser=True`，否则返回 HTTP `403`。
- **路径与执行安全（已在底层强制生效）**：
  - 所有文件读写受 `backend/common/storage.py` 沙箱根目录校验保护（阻断 `..` 路径穿越）。
  - 所有 R / Python / fastp 子进程经过 `backend/common/execution/env.py` 环境变量净化，绝不暴露数据库、Redis、LIMS 或 JWT 密钥。
  - Docker 容器执行仅对输入文件单文件 `:ro` 只读挂载，输出目录独立隔离。

### 2.2 标准 JSON 响应包络
绝大多数 JSON 接口返回统一结构（SSE 流与文件/ZIP/PDF 二进制下载除外）：

```json
{
  "code": 200,
  "msg": "请求成功",
  "data": { ... }
}
```

---

## 3. 分域能力接口清单（已与路由表逐项核验）

### 3.1 统一任务中心与平台状态（观测与调度入口）

| HTTP | 路径 | 能力说明 | 风险级别 | 建议 MCP Tool |
| --- | --- | --- | --- | --- |
| `GET` | `/api/v1/sys/tasks/unified` | 聚合分页查询当前用户的云工具、单细胞流程、报告任务；支持 `domain`、`status`、`status_group`（`all\|active\|completed\|failed`）、`keyword`、`active_first`、`scope`（`mine\|all`） | `read_only` | `fba_list_unified_tasks` |
| `GET` | `/api/v1/sys/tasks/unified/summary` | 轻量级任务计数摘要（总计、运行中、排队中、已完成、失败及各域活跃数） | `read_only` | `fba_get_task_summary` |
| `GET` | `/api/v1/sys/platform/status-summary` | 获取平台当前 CPU/内存负载等级（`normal\|busy\|high`）与队列繁忙提示 | `read_only` | `fba_get_platform_load` |
| `GET` | `/api/v1/sys/messages` | 获取站内任务通知列表（含 `related_type` 与 `related_id`） | `read_only` | `fba_list_notifications` |

**`GET /api/v1/sys/tasks/unified` 归一化状态集合**：
`pending` | `queued` | `running` | `cancelling` | `completed` | `failed` | `cancelled` | `paused`

---

### 3.2 云端分析工具域（`cloudTools`）

| HTTP | 路径 | 能力说明 | 风险级别 | 建议 MCP Tool |
| --- | --- | --- | --- | --- |
| `GET` | `/api/v1/sys/analysis-tools/categories` | 获取分析工具分类目录 | `read_only` | `fba_list_tool_categories` |
| `GET` | `/api/v1/sys/analysis-tools` | 分页/按分类/关键词检索可用云端生信工具 | `read_only` | `fba_search_tools` |
| `GET` | `/api/v1/sys/analysis-tools/{pk}` | 获取工具完整元信息与 `input_schema` / `param_schema` / `output_schema` / 示例数据配置 | `read_only` | `fba_get_tool_schema` |
| `POST` | `/api/v1/sys/analysis-tools/tools/preview-rds` | 预览用户可访问的 `.rds` / `.rda` / `.h5ad` 单细胞对象元数据（细胞群、基因数、metadata 列） | `read_only` | `fba_preview_singlecell_file` |
| `POST` | `/api/v1/sys/analysis-tools/{tool_id}/preflight` | 执行工具预检钩子（如 `scTenifoldKnk` 目标基因在所选细胞群的表达量检测） | `read_only` | `fba_preflight_tool` |
| `POST` | `/api/v1/sys/analysis-tools/{tool_id}/execute` | 提交云工具异步分析任务（支持 `input_files` 引用 `my-data` 文件 ID 或示例数据） | `compute_job` | `fba_run_tool` |
| `GET` | `/api/v1/sys/analysis-tools/tasks/{task_id}` | 查询单个工具任务状态、进度、错误信息与日志 | `read_only` | `fba_get_tool_task` |
| `GET` | `/api/v1/sys/analysis-tools/tasks/{task_id}/result-files` | 列出任务产物文件清单 | `read_only` | `fba_list_tool_results` |
| `GET` | `/api/v1/sys/analysis-tools/tasks/{task_id}/files/{file_path}` | 读取或下载指定任务产物文件（适合 Agent 读取 TSV/CSV 汇总表） | `read_only` | `fba_read_tool_result_file` |
| `GET` | `/api/v1/sys/analysis-tools/tasks/{task_id}/download-all` | 打包下载任务全部结果 ZIP | `read_only` | `fba_download_tool_results_zip` |
| `POST` | `/api/v1/sys/analysis-tools/tasks/{task_id}/save-to-mydata` | 将任务结果转存至用户“我的数据”目录 | `compute_job` | `fba_save_tool_results_to_mydata` |
| `POST` | `/api/v1/sys/analysis-tools/tasks/{task_id}/cancel` | 取消运行中/排队中的工具任务 | `compute_job` | `fba_cancel_tool_task` |
| `DELETE` | `/api/v1/sys/analysis-tools/tasks/{task_id}` | 删除历史分析任务及其产物目录 | `destructive` | `fba_delete_tool_task` |

---

### 3.3 个人网盘域（`myData`）

| HTTP | 路径 | 能力说明 | 风险级别 | 建议 MCP Tool |
| --- | --- | --- | --- | --- |
| `GET` | `/api/v1/sys/my-data/storage` | 查询当前用户已用空间与配额上限 | `read_only` | `fba_get_storage_usage` |
| `GET` | `/api/v1/sys/my-data/folders` | 获取个人网盘完整目录树 | `read_only` | `fba_list_mydata_folders` |
| `GET` | `/api/v1/sys/my-data/files` | 查询指定目录文件列表（支持关键词筛选） | `read_only` | `fba_list_mydata_files` |
| `GET` | `/api/v1/sys/my-data/{file_id}/preview` | 预览文本/表格文件前段内容（适合 Agent 检查表头、列名与分隔符） | `read_only` | `fba_preview_mydata_file` |
| `GET` | `/api/v1/sys/my-data/download/{file_id}` | 下载指定文件 | `read_only` | `fba_download_mydata_file` |
| `POST` | `/api/v1/sys/my-data/folders` | 创建新目录 | `compute_job` | `fba_create_mydata_folder` |
| `POST` | `/api/v1/sys/my-data/upload` | 上传文件到指定目录（支持配额原子记账） | `compute_job` | `fba_upload_mydata_file` |
| `PUT` | `/api/v1/sys/my-data/{file_id}/rename` | 重命名文件/目录（磁盘与 DB 原子回滚） | `compute_job` | `fba_rename_mydata_file` |
| `PUT` | `/api/v1/sys/my-data/{file_id}/move` | 移动文件/目录 | `compute_job` | `fba_move_mydata_file` |
| `DELETE` | `/api/v1/sys/my-data/{file_id}` | 删除文件/目录并释放配额 | `destructive` | `fba_delete_mydata_file` |

---

### 3.4 交互式单细胞分析流程域（`scPipeline`）

6 步标准流水线索引：`0=data_load`、`1=cell_filter`、`2=cluster`、`3=marker_gene`、`4=cell_annotation`、`5=report`。

| HTTP | 路径 | 能力说明 | 风险级别 | 建议 MCP Tool |
| --- | --- | --- | --- | --- |
| `GET` | `/api/v1/sc-pipeline/step-schemas` | **权威 Schema 入口**：返回 6 个步骤参数 Pydantic Schema、字段别名与可用 CellTypist 模型清单 | `read_only` | `fba_get_sc_step_schemas` |
| `GET` | `/api/v1/sc-pipeline/source-projects` | 搜索服务器上可用的 10x/C4/SeekSoul CellRanger 数据项目目录 | `read_only` | `fba_list_sc_source_projects` |
| `GET` | `/api/v1/sc-pipeline/source-projects/{project_id}` | 查看指定源项目的样本清单与目录完整性 | `read_only` | `fba_get_sc_source_project` |
| `GET` | `/api/v1/sc-pipeline/marker-dict` | 查询内置常见细胞类型 Marker 基因字典（用于辅助细胞注释推理） | `read_only` | `fba_get_marker_dict` |
| `GET` | `/api/v1/sc-pipeline` | 分页/多条件检索单细胞分析项目 | `read_only` | `fba_list_sc_pipelines` |
| `POST` | `/api/v1/sc-pipeline` | 创建新的单细胞分析项目 | `compute_job` | `fba_create_sc_pipeline` |
| `GET` | `/api/v1/sc-pipeline/{pipeline_id}` | 获取项目详情与各步骤最新结果摘要 | `read_only` | `fba_get_sc_pipeline` |
| `GET` | `/api/v1/sc-pipeline/{pipeline_id}/status` | 轻量级状态轮询（不返回大体积结果表格） | `read_only` | `fba_get_sc_pipeline_status` |
| `GET` | `/api/v1/sc-pipeline/{pipeline_id}/events` | SSE 实时事件流（含 `: ping` 心跳保活，适合流式 Agent 监听） | `read_only` | *(流式订阅)* |
| `GET` | `/api/v1/sc-pipeline/{pipeline_id}/step/{step_index}` | 获取单步骤完整结果（统计指标、图片路径、Marker 表、注释溯源） | `read_only` | `fba_get_sc_step_detail` |
| `POST` | `/api/v1/sc-pipeline/{pipeline_id}/step/{step_index}/run` | 按 Schema 参数提交指定步骤异步执行（含重算/聚类复用优化） | `compute_job` | `fba_run_sc_step` |
| `POST` | `/api/v1/sc-pipeline/{pipeline_id}/step/{step_index}/cancel` | 取消正在运行或排队中的步骤 | `compute_job` | `fba_cancel_sc_step` |
| `GET` | `/api/v1/sc-pipeline/{pipeline_id}/files-tree` | 浏览项目输出目录树 | `read_only` | `fba_list_sc_files` |
| `POST` | `/api/v1/sc-pipeline/{pipeline_id}/save-to-mydata` | 将指定单细胞结果文件（如 `.h5ad` / Marker 表）转存到“我的数据” | `compute_job` | `fba_save_sc_to_mydata` |
| `DELETE` | `/api/v1/sc-pipeline/{pipeline_id}` | 删除整个单细胞项目及其磁盘运行目录 | `destructive` | `fba_delete_sc_pipeline` |

---

### 3.5 自动化报告中心域（`reporting`）

| HTTP | 路径 | 能力说明 | 风险级别 | 建议 MCP Tool |
| --- | --- | --- | --- | --- |
| `GET` | `/api/v1/sys/reporting/jobs` | 分页查询报告任务列表 | `read_only` | `fba_list_report_jobs` |
| `GET` | `/api/v1/sys/reporting/jobs/{job_id}` | 查询报告任务详情（含单细胞 QC 分样本进度 `completed_samples/total_samples`） | `read_only` | `fba_get_report_job` |
| `POST` | `/api/v1/sys/reporting/jobs` | 创建常规组学报告任务（RNA-seq / 蛋白组 / 代谢组 / PTM） | `compute_job` | `fba_create_omics_report` |
| `GET` | `/api/v1/sys/reporting/single-cell/projects` | 搜索单细胞原始 FASTQ 数据项目 | `read_only` | `fba_list_sc_qc_projects` |
| `GET` | `/api/v1/sys/reporting/single-cell/projects/{main_project_no}/samples` | 扫描项目下可质控样本与 R1/R2 FASTQ 配对快照 | `read_only` | `fba_scan_sc_qc_samples` |
| `GET` | `/api/v1/sys/reporting/single-cell/report-numbers/{report_no}/available` | 校验单细胞质控报告编号是否可用 | `read_only` | `fba_check_report_no` |
| `POST` | `/api/v1/sys/reporting/single-cell/jobs` | 创建单细胞 FASTQ 质控报告任务 | `compute_job` | `fba_create_sc_qc_report` |
| `POST` | `/api/v1/sys/reporting/jobs/{job_id}/cancel` | 取消报告生成任务（单细胞 QC 支持 fastp 断点保留） | `compute_job` | `fba_cancel_report_job` |
| `POST` | `/api/v1/sys/reporting/jobs/{job_id}/retry` | 重试失败或取消的报告任务 | `compute_job` | `fba_retry_report_job` |
| `GET` | `/api/v1/sys/reporting/jobs/{job_id}/report.pdf` | 渲染/下载报告 PDF（带分布式锁与缓存） | `read_only` | `fba_download_report_pdf` |
| `DELETE` | `/api/v1/sys/reporting/jobs/{job_id}` | 删除报告任务与产出文件 | `destructive` | `fba_delete_report_job` |

---

### 3.6 LIMS 项目信息域（`projectInfo`）

| HTTP | 路径 | 能力说明 | 风险级别 | 建议 MCP Tool |
| --- | --- | --- | --- | --- |
| `GET` | `/api/v1/project-info/projects` | 按关键词/二级编码分页查询本地缓存的 LIMS 项目信息 | `read_only` | `fba_search_lims_projects` |
| `GET` | `/api/v1/project-info/projects/resolve` | 按数据项目编号精确/前缀匹配 LIMS 元数据（自动回填项目名/客户单位） | `read_only` | `fba_resolve_lims_project` |
| `GET` | `/api/v1/project-info/projects/resolve-main` | 合并解析主项目及关联子项目信息（含冲突字段检测） | `read_only` | `fba_resolve_lims_main_project` |
| `GET` | `/api/v1/project-info/projects/second-level-codes` | 获取全部可用二级编码选项 | `read_only` | `fba_list_lims_codes` |
| `GET` | `/api/v1/project-info/projects/sync-status` | 查询最近一次 LIMS 缓存同步状态、缓存条数与错误告警 | `read_only` | `fba_get_lims_sync_status` |
| `POST` | `/api/v1/project-info/projects/sync` | 手动触发 LIMS 全量增量同步（**仅管理员 `DependsSuperUser`**） | `destructive` | *(仅管理员运维调用)* |

---

## 4. AI Agent 典型编排范式

### 范式 A：端到端自主运行一个云端生信工具
1. **发现工具**：`fba_search_tools(keyword="差异分析")` → 选取 `tool_id`
2. **读取 Schema**：`fba_get_tool_schema(tool_id)` → 获取 `input_schema`（所需文件格式/列名）与 `param_schema`
3. **检查输入数据**：`fba_list_mydata_files()` + `fba_preview_mydata_file(file_id)`（或 `fba_preview_singlecell_file`）确认表头/细胞群存在
4. **预检（若工具配置了 `preflight_hook`）**：`fba_preflight_tool(tool_id, ...)`
5. **检查负载并提交**：`fba_get_platform_load()` → `fba_run_tool(tool_id, input_files, params)` → 获得 `task_id`
6. **跟踪状态**：周期调用 `fba_get_task_summary()` 或 `fba_get_tool_task(task_id)` 直到 `completed` / `failed`
7. **读取与解读结果**：`fba_list_tool_results(task_id)` → `fba_read_tool_result_file(task_id, "summary.tsv")` 输出生物学解读，必要时执行 `fba_save_tool_results_to_mydata(task_id)`

### 范式 B：交互式单细胞分析助手
1. `fba_get_sc_step_schemas()` 获取权威参数边界与本地可用 CellTypist 模型
2. `fba_list_sc_source_projects(keyword)` + `fba_resolve_lims_project(project_id)` 自动补全项目元信息
3. `fba_create_sc_pipeline(...)` → 依次调用 `fba_run_sc_step(pipeline_id, 0..5, params)`
4. 每步完成后调用 `fba_get_sc_step_detail(pipeline_id, step_index)` 读取 QC 指标 / Cluster 分布 / Top Marker 表，结合 `fba_get_marker_dict()` 生成细胞类型注释建议并交由用户确认后再提交修订与报告生成

---

## 5. 二期落地建议（MCP Server 最小实现）

建议在独立仓库或 `mcp_server/` 子目录使用 Python `mcp` SDK（FastMCP）按以下 3 个阶段平滑上线：
1. **M1（纯只读 Copilot）**：仅暴露所有 `read_only` 工具（统一任务查询、网盘/RDS 预览、单细胞步骤结果解读、LIMS 检索），零副作用即可上线赋能生信解读。
2. **M2（受控计算执行）**：开放 `compute_job` 类工具，结合 `fba_get_platform_load()` 与用户并发配额，实现自然语言驱动参数校验与任务提交。
3. **M3（多步自主工作流）**：结合 SSE `/events` 与统一任务中心回调，支持单细胞 6 步半自动调参与报告质控闭环，`destructive` 操作始终保留人工确认门禁。
