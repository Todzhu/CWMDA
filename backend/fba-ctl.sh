#!/bin/bash
# ============================================================
# FBA Backend 进程管理脚本（含 Docker 中间件）
# 用法: ./fba-ctl.sh {start-all|stop-all|restart-all|status|...}
# ============================================================

set -e

# ----- 配置 -----
BASE_DIR="$(cd "$(dirname "$0")" && pwd)"
# Console scripts may be installed from a different checkout in the shared conda environment.
export PYTHONPATH="${BASE_DIR}${PYTHONPATH:+:${PYTHONPATH}}"
CONDA_ENV="${FBA_CONDA_ENV:-fba}"
CONDA_PATH="${FBA_CONDA_PATH:-${HOME}/mambaforge}"
FBA_BIN="${FBA_BIN:-${CONDA_PATH}/envs/${CONDA_ENV}/bin/fba}"
PYTHON_BIN="${FBA_PYTHON_BIN:-${CONDA_PATH}/envs/${CONDA_ENV}/bin/python3.11}"
CELERY_BIN="${FBA_CELERY_BIN:-${CONDA_PATH}/envs/${CONDA_ENV}/bin/celery}"
export PATH="${CONDA_PATH}/envs/${CONDA_ENV}/bin:${PATH}"

HOST="${FBA_HOST:-0.0.0.0}"
PORT="${FBA_PORT:-8001}"

COMPOSE_FILE="${BASE_DIR}/docker-compose.dev.yml"
if docker compose version >/dev/null 2>&1; then
    COMPOSE_CMD=(docker compose)
else
    COMPOSE_CMD=(docker-compose)
fi

RUN_DIR="${BASE_DIR}/run"
LOG_DIR="${BASE_DIR}/backend/log"

PID_FILE="${RUN_DIR}/fba-server.pid"
CELERY_PID_FILE="${RUN_DIR}/fba-celery.pid"
ANALYSIS_CELERY_PID_FILE="${RUN_DIR}/fba-analysis.pid"
PIPELINE_CELERY_PID_FILE="${RUN_DIR}/fba-sc-pipeline.pid"
SC_QC_CELERY_PID_FILE="${RUN_DIR}/fba-single-cell-qc.pid"
CELERY_BEAT_PID_FILE="${RUN_DIR}/fba-celery-beat.pid"
LOG_FILE="${LOG_DIR}/fba-server.log"
CELERY_LOG_FILE="${LOG_DIR}/fba-celery.log"
ANALYSIS_CELERY_LOG_FILE="${LOG_DIR}/fba-analysis.log"
PIPELINE_CELERY_LOG_FILE="${LOG_DIR}/fba-sc-pipeline.log"
SC_QC_CELERY_LOG_FILE="${LOG_DIR}/fba-single-cell-qc.log"
CELERY_BEAT_LOG_FILE="${LOG_DIR}/fba-celery-beat.log"

# ----- 初始化目录 -----
mkdir -p "${RUN_DIR}" "${LOG_DIR}"

# ----- 颜色 -----
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

# ----- 辅助函数 -----
log_info()  { echo -e "${GREEN}[INFO]${NC} $*"; }
log_warn()  { echo -e "${YELLOW}[WARN]${NC} $*"; }
log_error() { echo -e "${RED}[ERROR]${NC} $*"; }

is_running() {
    local pid_file="$1"
    if [ -f "$pid_file" ]; then
        local pid=$(cat "$pid_file")
        if kill -0 "$pid" 2>/dev/null; then
            return 0
        fi
        rm -f "$pid_file"
    fi
    return 1
}

get_port_listener() {
    if command -v ss >/dev/null 2>&1; then
        ss -ltnp 2>/dev/null | grep ":${PORT} " || true
    else
        netstat -tlnp 2>/dev/null | grep ":${PORT} " || true
    fi
}

wait_for_stop() {
    local pid="$1"
    local timeout="${2:-5}"
    local count=0
    while kill -0 "$pid" 2>/dev/null && [ $count -lt $timeout ]; do
        sleep 1
        count=$((count + 1))
    done
    if kill -0 "$pid" 2>/dev/null; then
        return 1
    fi
    return 0
}

# ----- Docker 中间件 -----
get_celery_broker() {
    (cd "$BASE_DIR" && "$PYTHON_BIN" -c 'from backend.core.conf import settings; print(settings.CELERY_BROKER)' 2>/dev/null) || echo "redis"
}

start_docker() {
    local broker
    broker=$(get_celery_broker)
    if [ "$broker" = "rabbitmq" ]; then
        log_info "启动 Docker 中间件 (MySQL/Redis/RabbitMQ)..."
        "${COMPOSE_CMD[@]}" -f "${COMPOSE_FILE}" --profile rabbitmq up -d
    else
        log_info "启动 Docker 中间件 (MySQL/Redis)..."
        "${COMPOSE_CMD[@]}" -f "${COMPOSE_FILE}" up -d
    fi

    # 等待 Redis 就绪
    log_info "等待中间件就绪..."
    local retries=0
    while ! docker exec fba_redis redis-cli ping >/dev/null 2>&1; do
        retries=$((retries + 1))
        if [ $retries -ge 30 ]; then
            log_error "Redis 启动超时"
            return 1
        fi
        sleep 1
    done
    log_info "Redis 就绪"

    # 等待 MySQL 就绪
    retries=0
    while ! docker exec fba_mysql sh -c 'mysqladmin -uroot -p"$MYSQL_ROOT_PASSWORD" ping --silent' >/dev/null 2>&1; do
        retries=$((retries + 1))
        if [ $retries -ge 60 ]; then
            log_error "MySQL 启动超时"
            return 1
        fi
        sleep 1
    done
    log_info "MySQL 就绪"

    if [ "$broker" = "rabbitmq" ]; then
        retries=0
        while ! docker exec fba_rabbitmq rabbitmq-diagnostics -q ping >/dev/null 2>&1; do
            retries=$((retries + 1))
            if [ $retries -ge 60 ]; then
                log_error "RabbitMQ 启动超时"
                return 1
            fi
            sleep 1
        done
        log_info "RabbitMQ 就绪"
    fi

    log_info "所有中间件已就绪"
}

stop_docker() {
    log_info "停止 Docker 中间件..."
    "${COMPOSE_CMD[@]}" -f "${COMPOSE_FILE}" --profile rabbitmq down
    log_info "Docker 中间件已停止"
}

show_docker_status() {
    echo ""
    echo " Docker 中间件:"
    local broker
    broker=$(get_celery_broker)
    local containers=("fba_mysql" "fba_redis")
    if [ "$broker" = "rabbitmq" ]; then
        containers+=("fba_rabbitmq")
    fi
    for c in "${containers[@]}"; do
        local state=$(docker inspect -f '{{.State.Status}}' "$c" 2>/dev/null || echo "not found")
        if [ "$state" = "running" ]; then
            echo -e "   $c:  ${GREEN}运行中${NC}"
        else
            echo -e "   $c:  ${RED}${state}${NC}"
        fi
    done
}

# ----- API 服务 -----
start_server() {
    if is_running "$PID_FILE"; then
        local pid=$(cat "$PID_FILE")
        log_warn "FBA Server 已在运行 (PID: $pid)"
        return 0
    fi

    local port_pid=$(get_port_listener | sed -n 's/.*pid=\([0-9][0-9]*\).*/\1/p' | head -1)
    if [ -n "$port_pid" ]; then
        log_error "端口 ${PORT} 已被占用 (PID: ${port_pid})"
        log_error "请先执行: ./fba-ctl.sh stop 或手动 kill ${port_pid}"
        return 1
    fi

    log_info "启动 FBA Server (${HOST}:${PORT})..."

    cd "${BASE_DIR}"
    setsid "${PYTHON_BIN}" "${FBA_BIN}" run --host "${HOST}" --port "${PORT}" --no-reload \
        >> "${LOG_FILE}" 2>&1 < /dev/null &
    local main_pid=$!

    echo "$main_pid" > "$PID_FILE"

    sleep 2
    if kill -0 "$main_pid" 2>/dev/null; then
        log_info "FBA Server 启动成功 (PID: $main_pid)"
        log_info "日志: ${LOG_FILE}"
        log_info "API 文档: http://${HOST}:${PORT}/docs"
    else
        log_error "FBA Server 启动失败，请查看日志: ${LOG_FILE}"
        rm -f "$PID_FILE"
        tail -20 "${LOG_FILE}"
        return 1
    fi
}

stop_server() {
    if ! is_running "$PID_FILE"; then
        log_warn "FBA Server 未在运行"
        cleanup_orphans
        return 0
    fi

    local pid=$(cat "$PID_FILE")
    local command=$(ps -p "$pid" -o args=)
    if [[ "$(readlink "/proc/${pid}/cwd")" != "$BASE_DIR" || "$command" != *"${FBA_BIN} run --host"* ]]; then
        log_error "FBA Server PID 文件指向其他进程，未发送停止信号"
        return 1
    fi
    log_info "停止 FBA Server (PID: $pid)..."

    local children=$(pgrep -P "$pid" 2>/dev/null || true)

    kill "$pid" 2>/dev/null || true
    for child in $children; do
        kill "$child" 2>/dev/null || true
    done

    if wait_for_stop "$pid" 5; then
        log_info "FBA Server 已停止"
    else
        log_warn "SIGTERM 超时，强制终止..."
        kill -9 "$pid" 2>/dev/null || true
        for child in $children; do
            kill -9 "$child" 2>/dev/null || true
        done
        sleep 1
        log_info "FBA Server 已强制停止"
    fi

    rm -f "$PID_FILE"
}

# ----- Celery Workers -----
# Only manage this project's recorded worker PID; never scan for arbitrary workers.
is_worker_running() {
    local pid_file="$1" node="$2"
    is_running "$pid_file" || return 1
    local pid=$(cat "$pid_file")
    local command=$(ps -p "$pid" -o args=)
    [[ "$(readlink "/proc/${pid}/cwd")" == "$BASE_DIR" ]] || return 1
    [[ "$command" == *"${node}@"* ]] && return 0

    # Upgrade compatibility: the old general worker had no explicit hostname.
    # Its original PID file, project directory and exact launcher must all match.
    [[ "$node" == "fba-general" && "$pid_file" == "$CELERY_PID_FILE" ]] || return 1
    [[ "$command" != *" --hostname"* && "$command" != *" -n"* ]] || return 1
    command="${command#"$PYTHON_BIN "}"
    [[ "$command" == "${CELERY_BIN} -A backend.app.task.celery worker" ||
       "$command" == "${CELERY_BIN} -A backend.app.task.celery worker "* ||
       "$command" == "${FBA_BIN} celery worker" ||
       "$command" == "${FBA_BIN} celery worker "* ]]
}

start_celery_worker() {
    local pid_file="$1" log_file="$2" node="$3" pool="$4"
    shift 4
    if is_running "$pid_file"; then
        if is_worker_running "$pid_file" "$node"; then
            log_warn "$node 已在运行 (PID: $(cat "$pid_file"))"
            return 0
        fi
        log_error "$pid_file 指向其他进程，请先核对 PID 文件"
        return 1
    fi

    log_info "启动 $node..."
    cd "$BASE_DIR"
    setsid "$CELERY_BIN" -A backend.app.task.celery worker -l info -P "$pool" \
        --hostname "${node}@%h" "$@" >> "$log_file" 2>&1 < /dev/null &
    local pid=$!
    echo "$pid" > "$pid_file"
    sleep 2
    if is_worker_running "$pid_file" "$node"; then
        log_info "$node 启动成功 (PID: $pid)，日志: $log_file"
    else
        log_error "$node 启动失败，请查看日志: $log_file"
        tail -20 "$log_file"
        return 1
    fi
}

stop_celery_worker() {
    local pid_file="$1" node="$2"
    if ! is_running "$pid_file"; then
        log_warn "$node 未在运行"
        return 0
    fi
    if ! is_worker_running "$pid_file" "$node"; then
        log_error "$pid_file 指向其他进程，未发送停止信号"
        return 1
    fi
    local pid=$(cat "$pid_file")
    log_info "停止 $node (PID: $pid)，等待已领取任务完成..."
    kill -TERM "$pid"
    if ! wait_for_stop "$pid" 30; then
        log_warn "$node 仍在等待任务结束；稍后重试停止，暂不关闭中间件"
        return 1
    fi
    rm -f "$pid_file"
    log_info "$node 已停止"
}

start_celery() {
    start_celery_worker "$CELERY_PID_FILE" "$CELERY_LOG_FILE" "fba-general" "gevent" -Q celery
}

stop_celery() {
    stop_celery_worker "$CELERY_PID_FILE" "fba-general"
}

start_analysis_celery() {
    local configuration queue concurrency
    configuration=$(cd "$BASE_DIR" && "$PYTHON_BIN" -c \
        'from backend.core.conf import settings; print(settings.ANALYSIS_CELERY_QUEUE, settings.ANALYSIS_CELERY_CONCURRENCY)')
    read -r queue concurrency <<< "$configuration"
    start_celery_worker "$ANALYSIS_CELERY_PID_FILE" "$ANALYSIS_CELERY_LOG_FILE" \
        "fba-analysis" "prefork" -Q "$queue" -c "$concurrency" --prefetch-multiplier=1
}

stop_analysis_celery() {
    stop_celery_worker "$ANALYSIS_CELERY_PID_FILE" "fba-analysis"
}

start_pipeline_celery() {
    # Read the same .env-backed settings as the API; never source .env as shell code.
    local configuration queue concurrency
    configuration=$(cd "$BASE_DIR" && "$PYTHON_BIN" -c \
        'from backend.core.conf import settings; print(settings.SC_PIPELINE_QUEUE, settings.SC_PIPELINE_CONCURRENCY)')
    read -r queue concurrency <<< "$configuration"
    start_celery_worker "$PIPELINE_CELERY_PID_FILE" "$PIPELINE_CELERY_LOG_FILE" \
        "fba-sc-pipeline" "prefork" -Q "$queue" -c "$concurrency" --prefetch-multiplier=1
}

stop_pipeline_celery() {
    stop_celery_worker "$PIPELINE_CELERY_PID_FILE" "fba-sc-pipeline"
}

start_sc_qc_celery() {
    local queue
    queue=$(cd "$BASE_DIR" && "$PYTHON_BIN" -c \
        'from backend.core.conf import settings; print(settings.SC_QC_CELERY_QUEUE)')
    start_celery_worker "$SC_QC_CELERY_PID_FILE" "$SC_QC_CELERY_LOG_FILE" \
        "fba-single-cell-qc" "prefork" -Q "$queue" -c 1 --prefetch-multiplier=1
}

stop_sc_qc_celery() {
    stop_celery_worker "$SC_QC_CELERY_PID_FILE" "fba-single-cell-qc"
}

# ----- Celery Beat -----
start_celery_beat() {
    if is_running "$CELERY_BEAT_PID_FILE"; then
        local pid=$(cat "$CELERY_BEAT_PID_FILE")
        log_warn "Celery Beat 已在运行 (PID: $pid)"
        return 0
    fi

    log_info "启动 Celery Beat..."

    cd "${BASE_DIR}"
    setsid "${CELERY_BIN}" -A backend.app.task.celery beat -l info \
        >> "${CELERY_BEAT_LOG_FILE}" 2>&1 < /dev/null &
    local pid=$!

    echo "$pid" > "$CELERY_BEAT_PID_FILE"

    sleep 2
    if kill -0 "$pid" 2>/dev/null; then
        log_info "Celery Beat 启动成功 (PID: $pid)"
        log_info "日志: ${CELERY_BEAT_LOG_FILE}"
    else
        log_error "Celery Beat 启动失败，请查看日志: ${CELERY_BEAT_LOG_FILE}"
        rm -f "$CELERY_BEAT_PID_FILE"
        tail -20 "${CELERY_BEAT_LOG_FILE}"
        return 1
    fi
}

stop_celery_beat() {
    if ! is_running "$CELERY_BEAT_PID_FILE"; then
        log_warn "Celery Beat 未在运行"
        return 0
    fi
    local pid=$(cat "$CELERY_BEAT_PID_FILE")
    local command=$(ps -p "$pid" -o args=)
    if [[ "$(readlink "/proc/${pid}/cwd")" != "$BASE_DIR" || "$command" != *"celery"*"beat"* ]]; then
        log_error "Celery Beat PID 文件指向其他进程，未发送停止信号"
        return 1
    fi
    log_info "停止 Celery Beat (PID: $pid)..."
    kill -TERM "$pid"
    if ! wait_for_stop "$pid" 10; then
        log_warn "Celery Beat 尚未停止，请稍后重试"
        return 1
    fi
    rm -f "$CELERY_BEAT_PID_FILE"
    log_info "Celery Beat 已停止"
}

# ----- 清理孤儿进程 -----
cleanup_orphans() {
    local candidates=$(ps aux | grep "[f]ba run --host" | grep "$(whoami)" | awk '{print $2}')
    local orphans=()
    for pid in $candidates; do
        if [[ "$(readlink "/proc/${pid}/cwd")" == "$BASE_DIR" ]]; then
            orphans+=("$pid")
        fi
    done
    if [ ${#orphans[@]} -gt 0 ]; then
        log_warn "发现残留 FBA 进程，正在清理..."
        for pid in "${orphans[@]}"; do
            log_info "  killing PID $pid"
            kill "$pid" 2>/dev/null || true
        done
        sleep 2
        for pid in "${orphans[@]}"; do
            kill -9 "$pid" 2>/dev/null || true
        done
        log_info "残留进程已清理"
    fi
}

# ----- 状态查看 -----
show_status() {
    echo "=============================="
    echo " FBA 服务状态"
    echo "=============================="

    # Docker 中间件
    show_docker_status

    echo ""

    # API Server
    if is_running "$PID_FILE"; then
        local pid=$(cat "$PID_FILE")
        echo -e " API Server:    ${GREEN}运行中${NC} (PID: $pid)"
    else
        echo -e " API Server:    ${RED}已停止${NC}"
    fi

    # Celery Worker
    if is_worker_running "$CELERY_PID_FILE" "fba-general"; then
        local pid=$(cat "$CELERY_PID_FILE")
        echo -e " Celery Worker: ${GREEN}运行中${NC} (PID: $pid)"
    else
        echo -e " Celery Worker: ${RED}已停止${NC}"
    fi

    # Dedicated analysis worker (cloudTools / mock reporting)
    if is_worker_running "$ANALYSIS_CELERY_PID_FILE" "fba-analysis"; then
        local pid=$(cat "$ANALYSIS_CELERY_PID_FILE")
        echo -e " Analysis:      ${GREEN}运行中${NC} (PID: $pid)"
    else
        echo -e " Analysis:      ${RED}已停止${NC}"
    fi

    # Dedicated scPipeline worker
    if is_worker_running "$PIPELINE_CELERY_PID_FILE" "fba-sc-pipeline"; then
        local pid=$(cat "$PIPELINE_CELERY_PID_FILE")
        echo -e " scPipeline:    ${GREEN}运行中${NC} (PID: $pid)"
    else
        echo -e " scPipeline:    ${RED}已停止${NC}"
    fi

    # Dedicated single_cell_qc worker
    if is_worker_running "$SC_QC_CELERY_PID_FILE" "fba-single-cell-qc"; then
        local pid=$(cat "$SC_QC_CELERY_PID_FILE")
        echo -e " singleCellQC:  ${GREEN}运行中${NC} (PID: $pid)"
    else
        echo -e " singleCellQC:  ${RED}已停止${NC}"
    fi

    # Celery Beat
    if is_running "$CELERY_BEAT_PID_FILE"; then
        local pid=$(cat "$CELERY_BEAT_PID_FILE")
        echo -e " Celery Beat:   ${GREEN}运行中${NC} (PID: $pid)"
    else
        echo -e " Celery Beat:   ${RED}已停止${NC}"
    fi

    # 端口检查
    local port_info=$(get_port_listener)
    if [ -n "$port_info" ]; then
        echo -e " 端口 ${PORT}:     ${GREEN}已监听${NC}"
    else
        echo -e " 端口 ${PORT}:     ${RED}未监听${NC}"
    fi

    echo ""
    echo "相关进程:"
    ps aux | grep -E "[f]ba (run|celery)" | grep "$(whoami)" || echo "  (无)"
    echo "=============================="
}

# ----- 日志查看 -----
show_logs() {
    if [ -f "$LOG_FILE" ]; then
        tail -50 "$LOG_FILE"
    else
        log_warn "日志文件不存在: $LOG_FILE"
    fi
}

show_celery_logs() {
    if [ -f "$CELERY_LOG_FILE" ]; then
        tail -50 "$CELERY_LOG_FILE"
    else
        log_warn "日志文件不存在: $CELERY_LOG_FILE"
    fi
}

show_celery_beat_logs() {
    if [ -f "$CELERY_BEAT_LOG_FILE" ]; then
        tail -50 "$CELERY_BEAT_LOG_FILE"
    else
        log_warn "日志文件不存在: $CELERY_BEAT_LOG_FILE"
    fi
}

# ----- 主入口 -----
case "${1:-}" in
    start)
        start_server
        ;;
    stop)
        stop_server
        ;;
    restart)
        stop_server
        sleep 1
        start_server
        ;;
    start-celery)
        start_celery
        start_analysis_celery
        start_pipeline_celery
        start_sc_qc_celery
        ;;
    stop-celery)
        stop_sc_qc_celery
        stop_pipeline_celery
        stop_analysis_celery
        stop_celery
        ;;
    restart-celery)
        stop_sc_qc_celery
        stop_pipeline_celery
        stop_analysis_celery
        stop_celery
        start_celery
        start_analysis_celery
        start_pipeline_celery
        start_sc_qc_celery
        ;;
    start-analysis-worker)
        start_analysis_celery
        ;;
    stop-analysis-worker)
        stop_analysis_celery
        ;;
    start-pipeline-worker)
        start_pipeline_celery
        ;;
    stop-pipeline-worker)
        stop_pipeline_celery
        ;;
    restart-pipeline-worker)
        stop_pipeline_celery
        start_pipeline_celery
        ;;
    start-sc-qc-worker)
        start_sc_qc_celery
        ;;
    stop-sc-qc-worker)
        stop_sc_qc_celery
        ;;
    start-beat)
        start_celery_beat
        ;;
    stop-beat)
        stop_celery_beat
        ;;
    start-docker)
        start_docker
        ;;
    stop-docker)
        stop_docker
        ;;
    start-all)
        start_docker
        start_server
        start_celery
        start_analysis_celery
        start_pipeline_celery
        start_sc_qc_celery
        start_celery_beat
        ;;
    stop-all)
        stop_server
        stop_celery_beat
        stop_sc_qc_celery
        stop_pipeline_celery
        stop_analysis_celery
        stop_celery
        stop_docker
        ;;
    restart-all)
        stop_server
        stop_celery_beat
        stop_sc_qc_celery
        stop_pipeline_celery
        stop_analysis_celery
        stop_celery
        stop_docker
        sleep 1
        start_docker
        start_server
        start_celery
        start_analysis_celery
        start_pipeline_celery
        start_sc_qc_celery
        start_celery_beat
        ;;
    status)
        show_status
        ;;
    logs)
        show_logs
        ;;
    logs-celery)
        show_celery_logs
        ;;
    logs-beat)
        show_celery_beat_logs
        ;;
    logs-pipeline-worker)
        if [ -f "$PIPELINE_CELERY_LOG_FILE" ]; then
            tail -50 "$PIPELINE_CELERY_LOG_FILE"
        else
            log_warn "日志文件不存在: $PIPELINE_CELERY_LOG_FILE"
        fi
        ;;
    cleanup)
        cleanup_orphans
        ;;
    *)
        echo "用法: $0 {start|stop|restart|status|logs|start-celery|stop-celery|restart-celery|start-pipeline-worker|stop-pipeline-worker|restart-pipeline-worker|logs-pipeline-worker|start-beat|stop-beat|start-docker|stop-docker|start-all|stop-all|restart-all|logs-celery|logs-beat|cleanup}"
        exit 1
        ;;
esac
