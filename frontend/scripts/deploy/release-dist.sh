#!/usr/bin/env bash
set -euo pipefail

# 前端零中断发布脚本：
# 1. 先构建到隔离目录 dist-staging，避免直接清空 fba_ui 正在挂载的 dist/；
# 2. 构建成功后用 rsync --delete-after 同步进 dist/（保持 bind-mount 目录 inode 不变，
#    先写入新哈希资源再清理旧文件，消除 ~40s 构建空窗）。

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
FRONTEND_DIR="$(cd "${SCRIPT_DIR}/../.." && pwd)"
APP_DIR="${FRONTEND_DIR}/apps/web-antdv-next"
STAGING_DIR="${APP_DIR}/dist-staging"
TARGET_DIR="${APP_DIR}/dist"

cleanup() {
  rm -rf "${STAGING_DIR}"
}
trap cleanup EXIT

echo "[1/3] 构建前端产物到隔离目录 ${STAGING_DIR}..."
rm -rf "${STAGING_DIR}"
cd "${FRONTEND_DIR}"
NODE_OPTIONS=--max-old-space-size=8192 pnpm --filter @vben/web-antdv-next exec vite build --mode production --outDir dist-staging

if [ ! -f "${STAGING_DIR}/index.html" ]; then
  echo "[ERROR] 构建产物缺少 index.html，已中止发布" >&2
  exit 1
fi

echo "[2/3] 同步新产物至 ${TARGET_DIR}（保持容器挂载 inode 不变）..."
mkdir -p "${TARGET_DIR}"
if command -v rsync >/dev/null 2>&1; then
  rsync -a --delete-after "${STAGING_DIR}/" "${TARGET_DIR}/"
else
  cp -a "${STAGING_DIR}/." "${TARGET_DIR}/"
fi

echo "[3/3] 前端发布完成，最新入口："
grep -o 'index-index-[^"'\'']*\.js' "${TARGET_DIR}/index.html" || true
