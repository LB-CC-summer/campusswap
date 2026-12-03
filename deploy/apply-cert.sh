#!/usr/bin/env bash
# =============================================================================
# 校易集 CampusSwap —— HTTPS 证书申请与启用
# -----------------------------------------------------------------------------
# 作者：廖炳程（3124004429）
#
# 为什么单独一个脚本、不塞进 deploy.sh：
#   证书申请依赖「域名已解析到本机 + 80 端口能从公网访问」两个外部条件。
#   这两个条件什么时候满足不由我们决定（尤其备案），所以做成独立脚本，
#   证书一下来单独跑一次就行，不用重跑整个部署。
#
# 用法：
#   DOMAIN=swap.example.com bash deploy/apply-cert.sh
#   DOMAIN=swap.example.com EMAIL=you@example.com bash deploy/apply-cert.sh
#
# 备选（国内服务器没备案时）：
#   大陆机器 80/443 未备案会被拦。此时证书申请会失败在 HTTP-01 验证这一步。
#   出路是换 DNS-01 验证（不需要 80 端口），或改用海外/香港机器。
#   本脚本只做 HTTP-01；DNS-01 需要域名服务商的 API 凭据，见脚本末尾说明。
# =============================================================================
set -euo pipefail

DOMAIN="${DOMAIN:-}"
EMAIL="${EMAIL:-admin@${DOMAIN:-example.com}}"

step() { echo; echo "==> $*"; }
info() { echo "    $*"; }
die()  { echo "[失败] $*" >&2; exit 1; }

[ -n "$DOMAIN" ] && [ "$DOMAIN" != "_" ] || die "必须指定域名：DOMAIN=swap.example.com bash deploy/apply-cert.sh"
[ "$(id -u)" -eq 0 ] || die "请用 root 执行：sudo DOMAIN=$DOMAIN bash deploy/apply-cert.sh"

# =============================================================================
step "1/4 检查域名解析"

# 先自己查一遍，避免 certbot 跑了半天卡在验证上。
# 这一步失败不代表一定不行（CDN / 多 A 记录会有差异），所以只警告不中止。
RESOLVED="$(getent hosts "$DOMAIN" | awk '{print $1}' | head -1 || true)"
PUBLIC_IP="$(curl -s -m 5 https://api.ipify.org || true)"
info "域名解析到：${RESOLVED:-（查不到）}"
info "本机公网 IP：${PUBLIC_IP:-（查不到）}"

if [ -n "$RESOLVED" ] && [ -n "$PUBLIC_IP" ] && [ "$RESOLVED" != "$PUBLIC_IP" ]; then
  echo "    [警告] 两者不一致。若用了 CDN，证书应装在 CDN 侧而不是本机。"
  echo "    [警告] 若解析还没生效，等 10 分钟再跑，或继续看下面的失败提示。"
fi

# =============================================================================
step "2/4 安装 certbot"

if command -v certbot >/dev/null 2>&1; then
  info "certbot 已安装：$(certbot --version 2>&1)"
else
  if command -v apt >/dev/null 2>&1; then
    apt update -qq && apt install -y certbot python3-certbot-nginx
  elif command -v dnf >/dev/null 2>&1; then
    dnf install -y certbot python3-certbot-nginx
  elif command -v yum >/dev/null 2>&1; then
    yum install -y certbot python3-certbot-nginx
  else
    die "未知包管理器，请手动安装 certbot"
  fi
  info "certbot 安装完成"
fi

# =============================================================================
step "3/4 申请证书并改写 nginx"

# --nginx 插件会自动改 server 块、加 443、加 80 跳转，比手写稳妥。
# --redirect 是必须的：留在 80 上明文传 token，等于白上 HTTPS。
certbot --nginx \
  -d "$DOMAIN" \
  --non-interactive \
  --agree-tos \
  --email "$EMAIL" \
  --redirect

info "证书已签发并自动配置了 80 → 443 跳转"

# =============================================================================
step "4/4 验证"

nginx -t && systemctl reload nginx

echo
HTTP_CODE="$(curl -s -o /dev/null -w '%{http_code}' -m 8 "http://$DOMAIN/" || true)"
HTTPS_CODE="$(curl -s -o /dev/null -w '%{http_code}' -m 8 "https://$DOMAIN/" || true)"
CERT_DAYS="$(echo | openssl s_client -servername "$DOMAIN" -connect "$DOMAIN:443" 2>/dev/null \
  | openssl x509 -noout -enddate 2>/dev/null | cut -d= -f2 || true)"

info "http  → $HTTP_CODE （期望 301）"
info "https → $HTTPS_CODE （期望 200）"
info "证书到期：${CERT_DAYS:-取不到}"

echo
if [ "$HTTPS_CODE" = "200" ]; then
  echo "================ HTTPS 已启用 ================"
  echo "  https://$DOMAIN"
  echo
  echo "  还有三件事："
  echo "    1) 前端 .env.production 的 VITE_API_BASE 仍是 /api（同源），不用改"
  echo "    2) 更新 server/.env 的 CORS_ORIGINS，加 https://$DOMAIN"
  echo "    3) 续期自检：certbot renew --dry-run"
  echo "    4) 到 https://www.ssllabs.com/ssltest/ 跑一次，拿 A 级截图进答辩 PPT"
  echo "=============================================="
else
  echo "================ 证书已装但站点异常 ================"
  echo "  常见原因："
  echo "    - 备案未通过，大陆机器的 443 被运营商拦（此时本机 curl 通、外网不通）"
  echo "    - 安全组没放行 443"
  echo "  逐条排查："
  echo "    curl -I https://$DOMAIN          # 本机视角"
  echo "    ss -lntp | grep 443              # nginx 是否在听"
  echo "    journalctl -u nginx -n 30        # nginx 报错"
  echo "===================================================="
  exit 1
fi

# =============================================================================
# 附：备案未过、HTTP-01 走不通时的两条备选路
# -----------------------------------------------------------------------------
# A. DNS-01 验证（不需要 80 端口，因此绕过备案对 80/443 的拦截）
#    需要域名服务商 API 凭据，以阿里云为例：
#      pip install certbot-dns-aliyun
#      # 写入 ~/.secrets/aliyun.ini：
#      #   dns_aliyun_access_key = xxx
#      #   dns_aliyun_access_key_secret = xxx
#      chmod 600 ~/.secrets/aliyun.ini
#      certbot certonly --dns-aliyun \
#        --dns-aliyun-credentials ~/.secrets/aliyun.ini \
#        -d "$DOMAIN" --agree-tos -m "$EMAIL" --non-interactive
#    然后手动把证书路径填进 nginx（certbot 不会自动改）。
#
# B. 换机器（最快）
#    香港/海外机器不备案也能挂 80/443。代价是国内访问延迟略高。
#    如果答辩在即，这是最稳的一条。
# =============================================================================
