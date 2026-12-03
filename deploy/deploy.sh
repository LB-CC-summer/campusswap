#!/usr/bin/env bash
# =============================================================================
# 校易集 CampusSwap —— 一键部署脚本
# -----------------------------------------------------------------------------
# 作者：廖炳程（3124004429）
# 用法（在仓库根目录、以 root 执行）：
#   sudo bash deploy/deploy.sh                 # 全量：装依赖 + 建库 + 构建前端 + 配 nginx + 起服务
#   sudo bash deploy/deploy.sh --skip-db       # 跳过建库（库里已有数据，不想被覆盖）
#   sudo bash deploy/deploy.sh --skip-web      # 跳过前端构建（服务器没 Node 时用）
#   sudo bash deploy/deploy.sh --http-only     # 只挂 HTTP，不上 HTTPS（备案/证书未就绪时用）
#
# 设计取舍：
#   1. 不用 Docker。仓库里已提交的 deploy/nginx.conf 是宿主机写法
#      （proxy_pass 127.0.0.1:8080、root /var/www/campusswap），
#      再引入 Compose 会变成两套部署路径，答辩时讲不清。宿主机直装更短。
#   2. uvicorn 固定 --workers 1。设计约束见 README「部署约定」第 3 条：
#      智能体会话与限频计数落在表里，但多 worker 会让排查变复杂，本期不起多进程。
#   3. 本脚本只做「能重复跑」的事：任何一步失败，修完重跑即可，不会产生半截状态。
# =============================================================================
set -euo pipefail

# ---------------------------------------------------------------- 常量
APP_USER="${APP_USER:-campusswap}"
APP_ROOT="${APP_ROOT:-/opt/campusswap}"
WEB_ROOT="${WEB_ROOT:-/var/www/campusswap}"
SERVICE="campusswap"
PORT="${APP_PORT:-8080}"
DOMAIN="${DOMAIN:-_}"          # 有域名就 DOMAIN=swap.example.com bash deploy/deploy.sh

SKIP_DB=0
SKIP_WEB=0
HTTP_ONLY=0

for arg in "$@"; do
  case "$arg" in
    --skip-db)   SKIP_DB=1 ;;
    --skip-web)  SKIP_WEB=1 ;;
    --http-only) HTTP_ONLY=1 ;;
    *) echo "[错误] 未知参数：$arg" >&2; exit 2 ;;
  esac
done

# ---------------------------------------------------------------- 输出工具
step()  { echo; echo "==> $*"; }
info()  { echo "    $*"; }
warn()  { echo "    [警告] $*" >&2; }
die()   { echo "[失败] $*" >&2; exit 1; }

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

# =============================================================================
# 0. 前置检查：这四项缺一个，后面每一步都会莫名其妙地失败，所以先查
# =============================================================================
step "0/8 前置检查"

[ "$(id -u)" -eq 0 ] || die "请用 root 执行：sudo bash deploy/deploy.sh"

for bin in python3 nginx mysql curl; do
  command -v "$bin" >/dev/null 2>&1 || die "未安装 $bin。Ubuntu: apt install -y $bin"
done

PY_VER="$(python3 -c 'import sys;print("%d.%d"%sys.version_info[:2])')"
info "python3 $PY_VER"
case "$PY_VER" in
  3.10|3.11|3.12) ;;
  *) warn "本项目在 3.10 上验证过，当前是 $PY_VER，若后面报语法错请装 3.10" ;;
esac

# MySQL 8.0.16 是硬门槛：低于此版本不支持「生成列 + 函数索引」，
# 而交易并发唯一性正是靠它承担的（见 docs/07）。建表时才会炸，所以提前拦。
if command -v mysql >/dev/null 2>&1; then
  MYSQL_VER="$(mysql --version | grep -oE '[0-9]+\.[0-9]+\.[0-9]+' | head -1)"
  info "mysql $MYSQL_VER"
  MYSQL_MAJOR_MINOR="$(echo "$MYSQL_VER" | cut -d. -f1,2)"
  if [ "$MYSQL_MAJOR_MINOR" = "8.0" ]; then
    MICRO="$(echo "$MYSQL_VER" | cut -d. -f3)"
    [ "$MICRO" -ge 16 ] || die "MySQL $MYSQL_VER 不支持生成列上的函数索引，需 8.0.16+"
  fi
fi

info "仓库根目录：$REPO_ROOT"

# =============================================================================
# 1. 运行账号与目录
# =============================================================================
step "1/8 准备运行账号与目录"

if ! id "$APP_USER" >/dev/null 2>&1; then
  useradd --system --create-home --shell /usr/sbin/nologin "$APP_USER"
  info "已创建系统账号 $APP_USER"
else
  info "账号 $APP_USER 已存在"
fi

mkdir -p "$APP_ROOT" "$WEB_ROOT"
info "$APP_ROOT  ← 后端代码与 venv"
info "$WEB_ROOT  ← 前端静态产物"

# =============================================================================
# 2. 同步代码到 /opt
# =============================================================================
step "2/8 同步代码"

# 用 rsync 而不是 git clone：服务器上可能没有仓库凭据，
# 也可能就是在这台机器上开发的。排除 venv 与产物，避免覆盖。
if command -v rsync >/dev/null 2>&1; then
  rsync -a --delete \
    --exclude '.git' --exclude 'venv' --exclude 'node_modules' \
    --exclude 'web/dist' --exclude 'server/uploads' --exclude '__pycache__' \
    "$REPO_ROOT/server/" "$APP_ROOT/server/"
  info "server/ 已同步（rsync）"
else
  cp -r "$REPO_ROOT/server/." "$APP_ROOT/server/" 2>/dev/null || {
    mkdir -p "$APP_ROOT/server"; cp -r "$REPO_ROOT/server/." "$APP_ROOT/server/";
  }
  warn "未安装 rsync，改用 cp；多次部署可能残留旧文件。建议 apt install -y rsync"
fi

# =============================================================================
# 3. Python 虚拟环境与依赖
# =============================================================================
step "3/8 安装后端依赖"

if [ ! -d "$APP_ROOT/venv" ]; then
  python3 -m venv "$APP_ROOT/venv"
  info "已创建 venv"
fi

"$APP_ROOT/venv/bin/pip" install --quiet --upgrade pip
"$APP_ROOT/venv/bin/pip" install --quiet -r "$APP_ROOT/server/requirements.txt"
info "依赖安装完成（$( "$APP_ROOT/venv/bin/pip" list --format=freeze | wc -l ) 个包）"

# =============================================================================
# 4. 环境变量
# =============================================================================
step "4/8 检查环境变量"

ENV_FILE="$APP_ROOT/server/.env"
if [ ! -f "$ENV_FILE" ]; then
  cp "$APP_ROOT/server/.env.example" "$ENV_FILE"
  # JWT 密钥必须是随机值。用默认的 change-me 上线，等于所有人的 token 都能被伪造。
  SECRET="$(python3 -c 'import secrets;print(secrets.token_urlsafe(48))')"
  sed -i "s|^JWT_SECRET=.*|JWT_SECRET=$SECRET|" "$ENV_FILE"
  warn "首次部署：已生成 .env 并写入随机 JWT_SECRET"
  warn "请立即核对 $ENV_FILE 里的数据库账号密码，改完再重跑本脚本"
else
  info ".env 已存在，保持不动"
fi

# 上线后前端走同源反向代理，不再需要 localhost:5173；
# 但开发期本地调试还要用，所以两个都留着。
if ! grep -q "CORS_ORIGINS=.*http" "$ENV_FILE" 2>/dev/null; then
  echo "CORS_ORIGINS=http://localhost:5173,https://$DOMAIN" >> "$ENV_FILE"
fi

chown -R "$APP_USER:$APP_USER" "$APP_ROOT"

# =============================================================================
# 5. 建库与种子数据
# =============================================================================
step "5/8 初始化数据库"

if [ "$SKIP_DB" -eq 1 ]; then
  info "已跳过（--skip-db）"
else
  # 依赖 .env 里的口令。这里的 DB_* 从 .env 读，读不到就用默认值。
  set -a
  # shellcheck disable=SC1090
  . "$ENV_FILE"
  set +a

  DB_HOST="${DB_HOST:-127.0.0.1}"
  DB_PORT="${DB_PORT:-3306}"
  DB_USER="${DB_USER:-root}"
  DB_PASSWORD="${DB_PASSWORD:-}"
  DB_NAME="${DB_NAME:-campusswap}"

  # 用数组而不是 ${VAR:+-p"$VAR"}：后者会被词分割，口令含空格或特殊字符就断
  MYSQL_AUTH=(-h "$DB_HOST" -P "$DB_PORT" -u "$DB_USER")
  [ -n "$DB_PASSWORD" ] && MYSQL_AUTH+=(-p"$DB_PASSWORD")

  if mysql "${MYSQL_AUTH[@]}" -e "SELECT 1" >/dev/null 2>&1; then
    DB_HOST="$DB_HOST" DB_PORT="$DB_PORT" DB_USER="$DB_USER" \
    DB_PASSWORD="$DB_PASSWORD" DB_NAME="$DB_NAME" \
      bash "$REPO_ROOT/deploy/init-db.sh"
  else
    warn "连不上 MySQL（$DB_USER@$DB_HOST:$DB_PORT）。请核对 $ENV_FILE 后执行："
    warn "  bash deploy/init-db.sh"
  fi
fi

# =============================================================================
# 6. 构建前端并投放
# =============================================================================
step "6/8 构建前端"

if [ "$SKIP_WEB" -eq 1 ]; then
  info "已跳过（--skip-web）。请确保 $WEB_ROOT 里已有旧产物"
else
  if command -v node >/dev/null 2>&1; then
    bash "$REPO_ROOT/deploy/build-web.sh"
    # 构建在仓库目录里跑，产物直接同步到 nginx root，避免 cp 到一半
    if [ -d "$REPO_ROOT/web/dist" ]; then
      rm -rf "${WEB_ROOT:?}/"*
      cp -r "$REPO_ROOT/web/dist/." "$WEB_ROOT/"
      chown -R "$APP_USER:$APP_USER" "$WEB_ROOT"
      info "产物已投放至 $WEB_ROOT"
    else
      die "构建结束但 web/dist 不存在"
    fi
  else
    warn "服务器未安装 Node，无法在本机构建前端。两条路："
    warn "  A) 本地跑 bash deploy/build-web.sh，再 scp -r web/dist/* root@服务器:$WEB_ROOT/"
    warn "  B) 服务器装 Node 20 后重跑本脚本：curl -fsSL https://deb.nodesource.com/setup_20.x | bash - && apt install -y nodejs"
    if [ -z "$(ls -A "$WEB_ROOT" 2>/dev/null)" ]; then
      die "$WEB_ROOT 为空且无法构建前端，部署中止（否则打开是 404）"
    fi
  fi
fi

# =============================================================================
# 7. Nginx 与 systemd
# =============================================================================
step "7/8 配置 Nginx 与后端服务"

# 域名占位替换：nginx.conf 里默认 server_name _（纯 IP 访问）
INSTALLED_CONF=/etc/nginx/conf.d/campusswap.conf
sed "s|server_name _;|server_name ${DOMAIN};|" "$REPO_ROOT/deploy/nginx.conf" > "$INSTALLED_CONF"
info "已写入 $INSTALLED_CONF（server_name ${DOMAIN}）"

# 关掉发行版自带的默认站点，否则它会抢 80 端口的 default_server
if [ -e /etc/nginx/sites-enabled/default ]; then
  rm -f /etc/nginx/sites-enabled/default
  info "已停用 nginx 默认站点"
fi

nginx -t || die "nginx 配置语法错误，请检查 $INSTALLED_CONF"
systemctl reload nginx
info "nginx 已重载"

# systemd 单元：uvicorn 单进程，仅监听 127.0.0.1，外网只能经 nginx 进来
cat > "/etc/systemd/system/$SERVICE.service" <<EOF
[Unit]
Description=CampusSwap API (uvicorn)
Documentation=https://github.com/LB-CC-summer/campusswap
After=network.target mysql.service

[Service]
Type=simple
User=$APP_USER
Group=$APP_USER
WorkingDirectory=$APP_ROOT/server
Environment="PATH=$APP_ROOT/venv/bin"
# --workers 1 是设计约束，不是随手写的：见 README 部署约定第 3 条
ExecStart=$APP_ROOT/venv/bin/uvicorn main:app --host 127.0.0.1 --port $PORT --workers 1
Restart=always
RestartSec=3
StandardOutput=journal
StandardError=journal
SyslogIdentifier=campusswap

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable "$SERVICE" >/dev/null 2>&1 || true
systemctl restart "$SERVICE"
sleep 2
info "服务已启动：systemctl status $SERVICE"

# =============================================================================
# 8. 自检
# =============================================================================
step "8/8 部署自检"

FAILED=0

health_ok=0
for i in 1 2 3 4 5; do
  BODY="$(curl -s -m 3 "http://127.0.0.1:$PORT/health" || true)"
  if echo "$BODY" | grep -q '"status"'; then
    info "后端 /health：$BODY"
    health_ok=1
    break
  fi
  sleep 1
done
[ "$health_ok" -eq 1 ] || { warn "后端 /health 无响应，看日志：journalctl -u $SERVICE -n 50"; FAILED=1; }

if echo "${BODY:-}" | grep -q '"db":"ok"'; then
  info "数据库连通：ok"
elif echo "${BODY:-}" | grep -q '"db":"degraded"'; then
  warn "数据库连通失败（degraded）。接口能开，但登录、列表都会报错。检查 $ENV_FILE 的 DB_*"
  FAILED=1
fi

if [ -f "$WEB_ROOT/index.html" ]; then
  info "前端产物：存在"
else
  warn "前端产物缺失：$WEB_ROOT/index.html"
  FAILED=1
fi

CODE="$(curl -s -o /dev/null -w '%{http_code}' -m 5 "http://127.0.0.1/" || true)"
info "Nginx 首页 HTTP 状态：$CODE"
[ "$CODE" = "200" ] || { warn "首页非 200，多为 nginx root 指向不对"; FAILED=1; }

API_CODE="$(curl -s -o /dev/null -w '%{http_code}' -m 5 "http://127.0.0.1/api/campuses" || true)"
info "/api/campuses 状态：$API_CODE"
[ "$API_CODE" = "200" ] || { warn "接口代理不通，检查 nginx.conf 的 proxy_pass"; FAILED=1; }

echo
if [ "$FAILED" -eq 0 ]; then
  # 显示用的地址：没指定域名时提示用服务器 IP
  if [ "$DOMAIN" = "_" ]; then
    SHOW_HOST="<服务器IP>"
  else
    SHOW_HOST="$DOMAIN"
  fi

  echo "================ 部署成功 ================"
  echo "  站点： http://${SHOW_HOST}/"
  echo "  接口： http://${SHOW_HOST}/api/campuses"
  echo "  日志： journalctl -u $SERVICE -f"
  echo
  echo "  下一步（不要省）："
  echo "    1) 浏览器打开站点，走一遍 登录 → 集市 → 详情"
  echo "    2) 配 HTTPS：DOMAIN=你的域名 bash deploy/apply-cert.sh"
  echo "    3) 跑冒烟：python3 tools/smoke_test.py --base http://127.0.0.1"
  if [ "$HTTP_ONLY" -eq 0 ] && [ "$DOMAIN" = "_" ]; then
    echo
    echo "  注意：本次没有指定域名（DOMAIN=_），只挂了 IP 访问，未申请证书。"
  fi
  echo "=========================================="
else
  echo "================ 部署未完全成功 ================"
  echo "  按上面的 [警告] 逐条排查，修完直接重跑本脚本即可。"
  echo "==============================================="
  exit 1
fi
