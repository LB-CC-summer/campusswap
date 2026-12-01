#!/usr/bin/env bash
# 初始化数据库：建库 + 导入 schema.sql + 可选导入 seed.sql
# 用法：在仓库根目录执行  bash deploy/init-db.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SCHEMA="${SCHEMA_PATH:-$ROOT/db/schema.sql}"
SEED="${SEED_PATH:-$ROOT/db/seed.sql}"

DB_HOST="${DB_HOST:-127.0.0.1}"
DB_PORT="${DB_PORT:-3306}"
DB_USER="${DB_USER:-root}"
DB_NAME="${DB_NAME:-campusswap}"
MYSQL_PWD="${DB_PASSWORD:-}"

if [ ! -f "$SCHEMA" ]; then
  echo "未找到建表脚本：$SCHEMA" >&2
  exit 1
fi

MYSQL_CMD=(mysql -h "$DB_HOST" -P "$DB_PORT" -u "$DB_USER")
if [ -n "$MYSQL_PWD" ]; then
  MYSQL_CMD+=(-p"$MYSQL_PWD")
fi

"${MYSQL_CMD[@]}" -e "CREATE DATABASE IF NOT EXISTS \`$DB_NAME\` DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;"
"${MYSQL_CMD[@]}" "$DB_NAME" < "$SCHEMA"

if [ -f "$SEED" ]; then
  "${MYSQL_CMD[@]}" "$DB_NAME" < "$SEED"
  echo "种子数据已导入：$SEED"
else
  echo "未找到种子脚本，跳过：$SEED"
fi

echo "数据库 $DB_NAME 初始化完成"
