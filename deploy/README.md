# 运维 / 部署手册（deploy）

> 负责人：**廖炳程（3124004429）**　｜　最后更新：2026-12-04
> 面向：要从零把校易集跑起来的人、接手部署的人、答辩现场临时出问题时查的人。

---

## 一、这套东西的组成

| 文件 | 作用 | 什么时候用 |
|---|---|---|
| `deploy.sh` | 一键部署：装依赖、建库、构建前端、配 nginx、起服务、自检 | 首次上线；每次发版重跑 |
| `apply-cert.sh` | 申请 Let's Encrypt 证书并自动切 HTTPS + 80 跳转 | 域名解析生效之后单独跑一次 |
| `nginx.conf` | 宿主机 nginx 站点配置（静态站 + `/api` 反代 + SPA 回退） | 由 `deploy.sh` 自动安装 |
| `build-web.sh` | 前端生产构建（`npm ci` + `vite build`） | 由 `deploy.sh` 调用；也可单独在本地跑 |
| `init-db.sh` | 建库 + 导入 `schema.sql` + `seed.sql` | 由 `deploy.sh` 调用；也可单独跑 |

### 为什么是宿主机直装，不是 Docker Compose

README 里写的是 Compose，实际交付改成宿主机直装。理由：

1. 仓库里已提交的 `nginx.conf` 是宿主机写法（`proxy_pass 127.0.0.1:8080`、`root /var/www/campusswap`）。再引入 Compose 就是**两套部署路径**，答辩时讲不清哪套是真的。
2. 单机、单进程、三个组件，容器带来的隔离收益小于它增加的排查成本（网络、卷、环境变量三层转发）。
3. 6 天冲刺里，**能一条命令跑完并且出错能看懂**比架构漂亮重要。

> 如果之后要上容器，改动集中在 `deploy.sh` 的第 3、6、7 步，`nginx.conf` 只需把 `proxy_pass` 改成服务名。

---

## 二、首次部署（从零到能打开）

### 前置条件

| 项 | 要求 | 怎么查 |
|---|---|---|
| 操作系统 | Ubuntu 20.04+ / Debian 11+（CentOS 需把 `apt` 换成 `dnf`） | `cat /etc/os-release` |
| Python | 3.10+ | `python3 -V` |
| MySQL | **8.0.16+**（低于此版本不支持生成列上的函数索引） | `mysql --version` |
| Nginx | 任意稳定版 | `nginx -v` |
| Node.js | 18+（仅构建前端时需要） | `node -v` |
| 端口 | 80 已放行；上 HTTPS 还需 443 | 云控制台安全组 |

> **MySQL 版本是硬门槛**，不是建议。`db/schema.sql` 依赖 8.0.16 才支持的
> 生成列函数索引，而交易唯一性正是靠它承担的（见 `docs/07`）。
> 版本低了会在建表时炸，且报错信息（1064）看不出是这个原因。
> `deploy.sh` 第 0 步会提前拦下来。

### 三条命令

```bash
# 1. 把仓库拉到服务器（或直接在服务器上的仓库目录里执行）
git clone https://github.com/LB-CC-summer/campusswap.git
cd campusswap && git checkout develop

# 2. 一键部署（有域名就把 DOMAIN 换成你的）
sudo DOMAIN=swap.example.com bash deploy/deploy.sh

# 3. 证书（等域名解析生效后再跑，不要和上面同时）
sudo DOMAIN=swap.example.com bash deploy/apply-cert.sh
```

### 首次部署后必须手工做的两件事

**这两件事脚本做不了，但不做等于没部署完：**

1. **改数据库口令**
   `deploy.sh` 首次运行会从 `.env.example` 复制出 `server/.env`，并自动生成随机 `JWT_SECRET`，
   但 **`DB_PASSWORD` 是空的**。必须改成真实口令，然后：
   ```bash
   sudo systemctl restart campusswap
   ```

2. **重置种子账号密码**
   `db/seed.sql` 里的 `password_hash` 是占位值（`$2b$12$PLACEHOLDER_...`），**不可用于登录**。
   这是有意为之——不能把可用口令带进仓库。重置方式：
   ```bash
   cd /opt/campusswap/server
   sudo -u campusswap /opt/campusswap/venv/bin/python -c "
   from core.security import hash_password
   print(hash_password('你的新密码'))
   "
   # 把输出的哈希填进去：
   mysql -u root -p campusswap -e "UPDATE user SET password_hash='<上面输出的哈希>' WHERE email='3124004429@gdut.edu.cn';"
   ```

---

## 三、日常发版

```bash
cd ~/campusswap && git pull origin develop
sudo bash deploy/deploy.sh
```

`deploy.sh` 是**可重复执行**的：账号已存在就跳过、venv 已存在就复用、
`.env` 已存在就不覆盖。任何一步失败，修完直接重跑，不会留半截状态。

### 只改了前端

```bash
sudo bash deploy/deploy.sh --skip-db
```

### 只改了后端

```bash
sudo bash deploy/deploy.sh --skip-web
```

### 库里已有数据、不想被覆盖

```bash
sudo bash deploy/deploy.sh --skip-db
```

> ⚠️ `init-db.sh` 会重新导入 `seed.sql`，而 `seed.sql` 里是指定 id 的 `INSERT`。
> 重复导入会因主键冲突报错。**有数据之后一律加 `--skip-db`。**

---

## 四、目录与进程

| 路径 | 内容 |
|---|---|
| `/opt/campusswap/server` | 后端代码（从仓库 `server/` 同步） |
| `/opt/campusswap/venv` | Python 虚拟环境 |
| `/opt/campusswap/server/.env` | 环境变量（**不入库**） |
| `/opt/campusswap/server/uploads` | 用户上传的图片（**不入库**） |
| `/var/www/campusswap` | 前端静态产物（nginx root） |
| `/etc/nginx/conf.d/campusswap.conf` | nginx 站点配置 |
| `/etc/systemd/system/campusswap.service` | 后端进程守护 |

### 常用命令

```bash
sudo systemctl status campusswap      # 状态
sudo systemctl restart campusswap     # 重启
sudo journalctl -u campusswap -f      # 实时日志
sudo journalctl -u campusswap -n 100  # 最近 100 行
sudo nginx -t                         # nginx 语法检查
sudo systemctl reload nginx           # 重载 nginx
sudo tail -f /var/log/nginx/error.log # nginx 错误
```

---

## 五、部署自检（`deploy.sh` 第 8 步做的不够时，手工按这个顺序查）

按顺序查，**前面不通就不用往下看**：

| # | 检查 | 命令 | 期望 |
|---|---|---|---|
| 1 | 后端进程活着 | `systemctl is-active campusswap` | `active` |
| 2 | 后端能响应 | `curl -s http://127.0.0.1:8080/health` | `"status":"ok"` |
| 3 | 数据库连通 | 同上，看 `"db"` 字段 | `"db":"ok"`（不是 `degraded`） |
| 4 | nginx 转发通 | `curl -s http://127.0.0.1/api/campuses` | 返回 JSON，不是 502 |
| 5 | 前端产物在 | `ls /var/www/campusswap/index.html` | 文件存在 |
| 6 | 首页能开 | `curl -o /dev/null -w '%{http_code}' http://127.0.0.1/` | `200` |
| 7 | 外网能开 | 手机 4G 打开域名 | 页面出来 |
| 8 | 冒烟全绿 | `python3 tools/smoke_test.py --base https://域名` | 10/10 |

---

## 六、故障对照表

> 按"现象 → 最可能的原因 → 怎么确认 → 怎么修"组织。这张表是本手册最常被翻的一页。

### 6.1 打开站点相关

| 现象 | 最可能原因 | 确认方法 | 修法 |
|---|---|---|---|
| 浏览器转圈后超时 | 安全组没放行 80/443 | 云控制台看安全组规则 | 加规则：80、443 对 0.0.0.0/0 |
| 连接被重置（大陆机器） | **域名未备案**，运营商拦 80/443 | 用 IP 直接访问能开、用域名不能 → 就是备案 | 走备案 / 换海外机 / 先用 IP+端口演示 |
| 打开是 nginx 默认欢迎页 | 站点配置没生效，或默认站点抢占 | `ls /etc/nginx/sites-enabled/` 有没有 `default` | `rm /etc/nginx/sites-enabled/default && systemctl reload nginx` |
| 404 Not Found | nginx `root` 指向错，或产物没投放 | `ls /var/www/campusswap` | 重跑 `deploy.sh` 第 6 步 |
| **首页能开，刷新内页 404** | SPA history 回退没配 | `curl -o /dev/null -w '%{http_code}' http://站点/market` | 检查 `nginx.conf` 的 `try_files $uri $uri/ /index.html` |
| 白屏，控制台报 404 找 .js | 新版 index.html + 旧版 assets | 强刷（Ctrl+F5）能好 → 是缓存问题 | 已在 nginx 对 `index.html` 设 `no-store`；确认该 location 生效 |
| 页面出来了但样式全乱 | `assets/` 路径 404，或 base 路径不对 | 控制台看 CSS 是否 404 | 检查 `vite.config.ts` 的 `base`，应为 `/` |

### 6.2 接口相关

| 现象 | 最可能原因 | 确认方法 | 修法 |
|---|---|---|---|
| `/api/*` 返回 502 | 后端没起，或端口不对 | `curl 127.0.0.1:8080/health` | `systemctl restart campusswap`；看 `journalctl -u campusswap -n 50` |
| `/api/*` 返回 404 | nginx `proxy_pass` 把 `/api` 前缀 rewrite 掉了 | 对比 `nginx.conf` 的 location 与后端路由前缀 | 后端路由本身带 `/api`，`proxy_pass` **不要**加尾斜杠 |
| 接口 200 但 `data` 全是空 | 数据库不通（`/health` 的 `db` 是 `degraded`） | `curl 127.0.0.1:8080/health` | 查 `.env` 的 `DB_*`；`systemctl restart campusswap` |
| 登录报 500 | 密码哈希算法不兼容（bcrypt 版本） | `journalctl -u campusswap -n 50` 找 traceback | `pip install 'passlib[bcrypt]' bcrypt==4.0.1` |
| 前端报跨域 | 同源部署不该有跨域；出现说明前端打的是别的地址 | 浏览器 Network 看请求 URL | 确认 `web/.env.production` 里 `VITE_API_BASE=/api` |
| 上传图片报 413 | nginx `client_max_body_size` 太小（默认 1m） | `grep client_max_body_size` | 已设 20m；若被覆盖要重加 |
| 上传成功但图片 404 | `/uploads/` 没反代，或目录权限不对 | `curl 站点/uploads/xxx.jpg` | 检查 `nginx.conf` 的 `/uploads/` 段；`chown -R campusswap /opt/campusswap/server/uploads` |
| 中文乱码 | 数据库未用 utf8mb4 | `SHOW CREATE DATABASE campusswap;` | 建库时 `DEFAULT CHARSET utf8mb4`；连接串带 `?charset=utf8mb4` |

### 6.3 数据库相关

| 现象 | 最可能原因 | 确认方法 | 修法 |
|---|---|---|---|
| 建表报 1064 | MySQL < 8.0.16 | `mysql --version` | 升级 MySQL |
| 建表报 1062 重复 | `seed.sql` 重复导入 | 看报错的具体 id | 有数据后加 `--skip-db`；或先 `DROP DATABASE` 重建 |
| 连不上 3306 | 只监听 127.0.0.1 但配置写了别的地址，或口令错 | `mysql -h 127.0.0.1 -u 用户 -p` | 改 `.env`；MySQL 8 默认 `caching_sha2_password`，应用账号可用 `mysql_native_password` |

### 6.4 证书相关

| 现象 | 最可能原因 | 确认方法 | 修法 |
|---|---|---|---|
| certbot 卡在 HTTP-01 验证 | 域名没解析到本机 / 80 不通 / 未备案 | `curl -I http://域名/.well-known/acme-challenge/测试文件` | 见 `apply-cert.sh` 末尾的 DNS-01 与换机器两条备选 |
| 证书签了但外网还是打不开 | 备案拦截 443（本机 curl 通，外网不通） | 本机 `curl -I https://域名` 通、手机不通 → 就是备案 | 换海外机或走备案 |
| 浏览器仍提示不安全 | 有资源走 http，混合内容 | F12 Console 找 Mixed Content | 检查代码里写死的 `http://` 地址 |
| 证书 90 天后过期 | 续期定时任务没生效 | `systemctl list-timers | grep certbot` | `certbot renew --dry-run` 验证 |

---

## 七、上线前检查清单（打勾再发 release）

- [ ] `/health` 的 `db` 是 `ok`，不是 `degraded`
- [ ] 冒烟 10 条全绿（`tools/smoke_test.py`）
- [ ] `server/.env` 的 `JWT_SECRET` 不是默认值
- [ ] `server/.env` 的 `DB_PASSWORD` 不是空
- [ ] 种子账号密码已重置（占位哈希不能登录）
- [ ] `.env` 与 `server/uploads/` 没被提交进仓库（`git status` 确认）
- [ ] 手机用 4G 打开域名能进（证明不是只有内网能开）
- [ ] 登录 → 集市 → 详情 三页走一遍不报错
- [ ] HTTPS 已切，http 跳 https
- [ ] SSLLabs 评级截图存档（答辩 PPT 用）

---

## 八、遗留与已知不足（如实写）

| 项 | 现状 | 影响 | 后续 |
|---|---|---|---|
| 没有 Docker Compose | README 写的是 Compose，实际是宿主机直装 | 只能单机部署，不能横向扩 | 时间允许再补 `docker-compose.yml` |
| 单 worker | `--workers 1` | 并发能力有上限 | 设计约束（会话状态），不是配置疏漏 |
| 图片落本地盘 | `server/uploads/` | 换机器要一起搬，不能多机共享 | 配置 `OSS_*` 后可切对象存储 |
| 无自动化 CI | 靠 `deploy.sh` 自检 + 冒烟脚本 | 没有「提交即验证」 | 6 天冲刺内不做 |
| 无监控告警 | 只有 `journalctl` | 挂了要人发现 | 课程项目不做 |

---

*拾集小队 · 廖炳程 · 2026-12-04*
