#!/usr/bin/env bash
set -euo pipefail

# CWMDA MySQL 定时逻辑备份脚本（安全读取 .env 配置，支持校验与按天清理）
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
BACKEND_DIR="$(cd "${SCRIPT_DIR}/../.." && pwd)"
CONDA_PATH="${FBA_CONDA_PATH:-${HOME}/mambaforge}"
CONDA_ENV="${FBA_CONDA_ENV:-fba}"
PYTHON_BIN="${FBA_PYTHON_BIN:-${CONDA_PATH}/envs/${CONDA_ENV}/bin/python3.11}"

CONTAINER_NAME="${CWMDA_MYSQL_CONTAINER:-fba_mysql}"
BACKUP_DIR="${CWMDA_BACKUP_DIR:-/home/ztt/development/cwmda-backups}"
RETENTION_DAYS="${CWMDA_BACKUP_RETENTION_DAYS:-14}"
TIMESTAMP="$(date +%Y%m%d_%H%M%S)"

mkdir -p "${BACKUP_DIR}"

read -r DB_USER DB_PASSWORD DB_NAME < <(
  cd "${BACKEND_DIR}" && PYTHONPATH="${BACKEND_DIR}${PYTHONPATH:+:${PYTHONPATH}}" "${PYTHON_BIN}" -c \
    'from backend.core.conf import settings; print(settings.DATABASE_USER, settings.DATABASE_PASSWORD, settings.DATABASE_SCHEMA)'
)

TARGET_FILE="${BACKUP_DIR}/${DB_NAME}_${TIMESTAMP}.sql.gz"
TMP_FILE="${TARGET_FILE}.tmp"

cleanup_tmp() {
  rm -f "${TMP_FILE}"
}
trap cleanup_tmp EXIT

echo "[$(date '+%F %T')] Starting MySQL backup: container=${CONTAINER_NAME}, db=${DB_NAME}"

docker exec -e "MYSQL_PWD=${DB_PASSWORD}" "${CONTAINER_NAME}" \
  mysqldump -u"${DB_USER}" \
    --single-transaction \
    --quick \
    --routines \
    --triggers \
    --events \
    "${DB_NAME}" \
  | gzip -c > "${TMP_FILE}"

gzip -t "${TMP_FILE}"
mv "${TMP_FILE}" "${TARGET_FILE}"
chmod 600 "${TARGET_FILE}"

SIZE="$(du -h "${TARGET_FILE}" | awk '{print $1}')"
echo "[$(date '+%F %T')] Backup succeeded: ${TARGET_FILE} (${SIZE})"

if [[ "${RETENTION_DAYS}" =~ ^[0-9]+$ ]] && [ "${RETENTION_DAYS}" -gt 0 ]; then
  find "${BACKUP_DIR}" -maxdepth 1 -type f -name "${DB_NAME}_*.sql.gz" -mtime "+${RETENTION_DAYS}" -delete
fi
