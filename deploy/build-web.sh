#!/usr/bin/env bash
# 校易集 CampusSwap —— 前端构建脚本
# -----------------------------------------------------------------------------
# 用法（在仓库根目录执行）：
#   bash deploy/build-web.sh
#
# 产物：web/dist/   交给 nginx 的 root 指向它即可（见 deploy/nginx.conf）
#
# 说明：
#   - 用 npm ci 而不是 npm install：严格按 package-lock.json 装，构建结果可复现。
#   - .env.production 里 VITE_USE_MOCK=0，所以产物一定连真实后端，不会把 Mock 带上线。
#   - 服务器上没有 Node 的话，在本地跑完本脚本，再把 web/dist 整个传上去：
#       scp -r web/dist/* user@服务器:/var/www/campusswap/
# -----------------------------------------------------------------------------
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WEB="$ROOT/web"

if [ ! -d "$WEB" ]; then
  echo "[错误] 没找到 $WEB，请确认在仓库根目录执行本脚本" >&2
  exit 1
fi

if ! command -v node >/dev/null 2>&1; then
  echo "[错误] 未安装 Node.js。前端要求 Node 18+（本地验证过 22）。" >&2
  echo "       服务器上不装 Node 也行：本地构建后把 web/dist 传上去。" >&2
  exit 1
fi

echo "== 环境 =="
echo "node $(node -v) / npm $(npm -v)"
echo "工作目录：$WEB"
echo

cd "$WEB"

echo "== 安装依赖（npm ci）=="
npm ci

echo
echo "== 生产构建 =="
npm run build

if [ ! -f "$WEB/dist/index.html" ]; then
  echo "[错误] 构建结束但 dist/index.html 不存在，检查 vite build 的输出" >&2
  exit 1
fi

# 兜底自检：生产产物里如果还残留 Mock 的演示账号，说明 Mock 被打进包了
if grep -rq "3224004307@mail2.gdut.edu.cn" "$WEB/dist" 2>/dev/null; then
  echo "[警告] dist 里出现了 Mock 演示账号，VITE_USE_MOCK 可能没关掉，上线前请核对" >&2
fi

echo
echo "== 完成 =="
echo "产物目录：$WEB/dist"
du -sh "$WEB/dist" 2>/dev/null || true
echo
echo "下一步："
echo "  1) 把 dist 的内容放到 nginx 的 root（默认 /var/www/campusswap）"
echo "  2) 确认后端已在 8080 跑起来，且 nginx 已按 deploy/nginx.conf 配置"
echo "  3) 浏览器打开站点，先试登录，再试集市列表——这两个通了，链路基本就通"
