# CWMDA 部署与运维手册

本文档记录 CWMDA 平台（`/home/ztt/development/CWMDA`）当前的生产部署架构、发版流程与安全运维规范。

## 1. 部署拓扑

| 层级 | 运行方式 | 关键文件 | 说明 |
| --- | --- | --- | --- |
| **前端入口 (`fba_ui`)** | Docker (`nginx:latest`, `5173:80`) | `frontend/docker-compose.yml`<br>`frontend/scripts/deploy/nginx.conf` | 接入 `fba_network` 外部网络，托管静态 `dist/` 并反代 `/api/v1/`、`/singlecell-lab/`、`/ws/socket.io/`、`/static` 到宿主机 `:8001` |
| **后端 API 与异步队列** | 宿主机 Conda (`fba`) | `backend/fba-ctl.sh`<br>`backend/deploy/systemd/*.service` | Granian ASGI (`:8001`) + 4 队列 Celery Worker（`celery` / `analysis` / `sc_pipeline` / `single_cell_qc`）+ Celery Beat |
| **中间件 (`fba_mysql` / `fba_redis`)** | Docker Compose | `backend/docker-compose.dev.yml` | 仅绑定 `127.0.0.1:13306` 与 `127.0.0.1:6379`，使用外部命名卷 `fba_mysql_data`、`fba_redis`（防 `down -v` 误删） |

## 2. 日常发版

### 前端零中断发版
```bash
bash frontend/scripts/deploy/release-dist.sh
```
脚本先构建到隔离目录 `dist-staging`，校验通过后通过 `rsync --delete-after` 同步到 `apps/web-antdv-next/dist`，保持 `fba_ui` 挂载 inode 不变且消除构建期 404 窗口。

### 后端重启（不影响 MySQL / Redis）
```bash
cd backend
./fba-ctl.sh restart          # 仅重启 API Server
./fba-ctl.sh restart-celery   # 仅重启 4 个 Celery Worker（需先确认无正在运行的长任务）
./fba-ctl.sh status
```
> **注意**：严禁在有活跃计算任务时执行 `stop-all` / `restart-all`（会停止 Docker 数据库与 Redis）。

## 3. 自动备份与日志轮转

已通过当前用户 `crontab` 配置两项每日自动维护任务：
- **日志轮转（每日 `03:15`）**：使用 `backend/deploy/logrotate/cwmda.conf` 切割 `fba-server.log` 与各 `fba-celery*.log`（单文件最大 100 MB，压缩保留 14 天；`fba_access.log`/`fba_error.log` 由 Loguru 自行轮转）。
- **MySQL 自动备份（每日 `03:30`）**：执行 `backend/deploy/ops/backup-mysql.sh`，导出并通过 `gzip -t` 校验后存放至 `/home/ztt/development/cwmda-backups/`（默认保留 14 天）。

手动触发一次备份：
```bash
bash backend/deploy/ops/backup-mysql.sh
```

## 4. 切换为 systemd 托管（崩溃自拉起 + 开机自启）

宿主机 `ztt` 用户的 `systemd --user` 当前未开启 `Linger`，因此推荐安装为系统级服务单元（需 root 权限一次性执行，且需避开运行中的长任务）：

```bash
# 1. 确认无活跃生信计算任务后，停止旧脚本拉起的进程（不动 Docker 中间件）
cd /home/ztt/development/CWMDA/backend
./fba-ctl.sh stop && ./fba-ctl.sh stop-beat && ./fba-ctl.sh stop-celery

# 2. 安装并启用 systemd 单元
sudo cp /home/ztt/development/CWMDA/backend/deploy/systemd/cwmda*.service \
        /home/ztt/development/CWMDA/backend/deploy/systemd/cwmda.target \
        /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now cwmda.target

# 3. 查看状态与日志
systemctl status cwmda-api cwmda-celery-general cwmda-celery-analysis \
                 cwmda-celery-sc-pipeline cwmda-celery-sc-qc cwmda-celery-beat
journalctl -u cwmda-api -f
```

## 5. 中间件本地绑定生效（空闲窗口执行）

`backend/docker-compose.dev.yml` 已将 MySQL (`13306`) 和 Redis (`6379`) 收紧为仅监听 `127.0.0.1`。如当前容器仍监听 `0.0.0.0`，可在无活跃计算任务时短暂重建容器生效：

```bash
cd /home/ztt/development/CWMDA/backend
docker exec fba_redis redis-cli SAVE
./fba-ctl.sh stop && ./fba-ctl.sh stop-beat && ./fba-ctl.sh stop-celery
docker compose -f docker-compose.dev.yml up -d --force-recreate fba_mysql fba_redis
./fba-ctl.sh start && ./fba-ctl.sh start-celery && ./fba-ctl.sh start-beat
```
