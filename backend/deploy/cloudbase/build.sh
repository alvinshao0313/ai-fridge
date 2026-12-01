#!/usr/bin/env bash
# 在 Linux / macOS 或 Linux 容器中构建 CloudBase HTTP 云函数部署包。
# 注意：依赖必须与 CloudBase Python 3.11 运行时及 Linux 架构兼容。
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
BUILD_DIR="${ROOT_DIR}/.cloudbase-build"
PACKAGE_DIR="${BUILD_DIR}/package"
PYTHON_BIN="${PYTHON_BIN:-python3.11}"

rm -rf "${BUILD_DIR}"
mkdir -p "${PACKAGE_DIR}/third_party"

"${PYTHON_BIN}" -m pip install --upgrade pip
"${PYTHON_BIN}" -m pip install -r "${ROOT_DIR}/requirements-cloudbase.txt" -t "${PACKAGE_DIR}/third_party"

cp -R "${ROOT_DIR}/app" "${PACKAGE_DIR}/app"
cp "${ROOT_DIR}/scf_bootstrap" "${PACKAGE_DIR}/scf_bootstrap"
chmod +x "${PACKAGE_DIR}/scf_bootstrap"

# 迁移脚本不在每次云函数启动时执行；保留在包内，供后续独立迁移任务使用。
cp "${ROOT_DIR}/alembic.ini" "${PACKAGE_DIR}/alembic.ini"
cp -R "${ROOT_DIR}/migrations" "${PACKAGE_DIR}/migrations"

cd "${PACKAGE_DIR}"
zip -qr "${BUILD_DIR}/ai-fridge-http-function.zip" .
echo "部署包已生成：${BUILD_DIR}/ai-fridge-http-function.zip"
echo "请在 CloudBase 控制台上传该 ZIP；不要将 .env 或数据库密码打入部署包。"
