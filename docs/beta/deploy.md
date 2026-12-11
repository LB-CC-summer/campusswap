# 部署记录 · v0.4.0

> 归属：廖炳程｜文件边界：`deploy/`、`.github/workflows/`、`tools/`
> 状态：**骨架已就绪，实测列留空待填**。填法见文末「怎么填」。

---

## 一、这一版要证明什么

beta 的完成标准第 1 条：**线上 v0.4.0 可访问，五步主链路不中断，新增功能可当场演示**。
对应三个新增能力：

| 能力 | 谁实现 | 部署时要确认的事 |
| --- | --- | --- |
| 智能定价 | 赖声雄（`modules/products/pricing.py`） | 路由挂在 `products/router.py`，随主服务一起起，无独立进程 |
| 一键生成文案 | 叶浚轩（`modules/agent/`） | 无模型 Key 时必须降级不报错（`degraded: true`） |
| 成色六档 | 赖声雄（`condition.py`）+ 廖颖欣（发布页） | `attributes.condition` 英文键；存量中文键读取兼容 |

> 部署本身**没有新增基础设施**：仍是 alpha 那台华为云 `t6.large.2` / Ubuntu 22.04 / 宿主机直装。
> 这也是分工文件把运维占比从 10% 下调到 8% 的理由，记录里要能自证这一点。

---

## 二、alpha 遗留项：必须先落地，再谈 v0.4.0

alpha 结束时有三处修复**只在服务器上做过、没进仓库**（见 `Alpha冲刺-运维与测试全过程记录.md` §9.3）。
其中两处已经随 beta 的提交补进仓库，一处仍待确认。**部署前逐条打勾**：

| # | 遗留项 | 仓库现状 | 处置 |
| --- | --- | --- | --- |
| 1 | `deploy/nginx.conf` 缺 `location = /health` | ✅ 已补（本次提交） | 部署即生效，巡检第 1 项验证 |
| 2 | 详情页英文键名（`attributes.ts` 映射表） | ✅ 已在 `web/src/types/api.ts` 的 `attributeLabel` 里落地 | 随前端构建生效 |
| 3 | 发布页缺成色字段 | ✅ 已随成色纳入本期补齐（`Publish.vue` 六档下拉） | 随前端构建生效 |
| 4 | 服务器上那三个修复的**原始副本** | ⚠️ 仍只在关机机器的系统盘上 | 见下 |

**第 4 条的处置**：开机后 `scp` 拉回、与仓库版本逐行比对，
确认仓库版本不弱于服务器版本后，**服务器上的手工改动就可以废止**——
从此唯一副本在 GitHub，不再有「只在机器上」的修复。这一步做完要在本文记一行「已归零」。

> 为什么这条重要：alpha 的教训是「备份早于修复，所以备份里也没有」。
> beta 不能再出现「改在机器上、忘了提交」。

---

## 三、部署步骤（照做，别跳）

```bash
# 0) 前置：确认目标机器与分支
ssh root@159.138.9.165
cd /opt/campusswap && git fetch --all && git log --oneline -1 origin/main

# 1) 同步代码（alpha 踩过坑：部署时拉的是旧 main，落后 130 个提交）
git reset --hard origin/main

# 2) 后端依赖（requirements.txt 有变化时才需要）
cd server && .venv/bin/pip install -r requirements.txt

# 3) 数据库：本期新增成色，检查存量覆盖
mysql campusswap -e "
SELECT COUNT(*) AS total,
       COUNT(JSON_UNQUOTE(JSON_EXTRACT(attributes,'\$.condition'))) AS with_condition
FROM product WHERE status IN ('on_sale','sold');"

# 4) 前端构建（注意 .env.production 里 VITE_USE_MOCK=0）
cd ../web && npm ci && npm run build

# 5) 投放（nginx root 指向 /var/www/campusswap）
rsync -a --delete dist/ /var/www/campusswap/

# 6) nginx 配置：本次改了 /health 反代，必须先 -t 再 reload
nginx -t && systemctl reload nginx

# 7) 重启后端
systemctl restart campusswap && sleep 2 && systemctl is-active campusswap

# 8) 自检（两个脚本都要跑，职责不同）
python3 tools/checkup.py --base http://127.0.0.1          # 只读体检，8 项
python3 tools/smoke_test.py --base http://127.0.0.1 --md  # 主链路 10 条（会写一条商品）
```

**第 6 步单独说明**：`nginx -t` 不过就 reload，nginx 会拒绝加载新配置但**旧配置仍在跑**，
站点不会挂——alpha 期就是这样躲过一次。不要因为「站点还好好的」就以为配置生效了，必须看 `-t` 的输出。

---

## 四、部署后必须留下的证据（博客要求 5 用）

| # | 证据 | 怎么取 | 状态 |
| --- | --- | --- | --- |
| 1 | `v0.4.0` tag 与 Release 页 | `git tag -a v0.4.0 -m "..."` → push → GitHub Release | 待做 |
| 2 | `/health` 返回 JSON 的截图 | `curl -s http://159.138.9.165/health` | 待做 |
| 3 | 巡检 8 项全 PASS 的截图 | `tools/checkup.py --md` | 待做 |
| 4 | 冒烟 10/10 的截图 | `tools/smoke_test.py --md` | 待做 |
| 5 | CI 里「单元测试条数门禁」变绿的截图 | GitHub Actions 页面 | 待做 |
| 6 | 三条写路径压测数据 | 见 `docs/beta/perf.md` | 待做 |

---

## 五、这次部署改了什么（代码层面，可复查）

| 文件 | 改动 | 归属 |
| --- | --- | --- |
| `deploy/nginx.conf` | 新增 `location = /health` 精确匹配反代，`access_log off` | 廖炳程 |
| `.github/workflows/ci.yml` | 在 pytest 之后加「条数门禁 ≥165」一步 | 廖炳程 |
| `tools/check_test_count.py` | 新增：条数门禁，skip 单独计数 | 廖炳程 |
| `tools/load_test_write.py` | 新增：三条写路径压测（发布/上传/登录） | 廖炳程 |
| `tools/checkup.py` | 新增：只读巡检 8 项 | 廖炳程 |
| `server/tests/test_tools_ops.py` | 新增：上述脚本的配套用例 25 条 | 廖炳程 |
| `server/modules/products/{condition,pricing}.py` | 从仓库根目录归位（原提交误传到根，服务加载不到） | 赖声雄的文件，廖炳程做的搬迁 |
| `server/modules/products/router.py` | 归位到模块内，含定价接口与成色归一接线 | 赖声雄 |
| `server/tests/test_{condition,pricing}.py` | 从仓库根目录归位 | 赖声雄 |

> 搬迁那条要写清楚，不然查提交记录时看起来像运维动了商品域。
> 事实是：`8852272` 把 5 个文件传到了仓库根目录，`from modules.products.condition import ...`
> 直接导不进来，服务起不来、CI 也红。搬迁只动路径，**没有改一行业务逻辑**。

---

## 六、回滚

```bash
# 代码
cd /opt/campusswap && git reset --hard <上一个 tag>
systemctl restart campusswap

# 前端
rsync -a --delete /opt/campusswap-backup/dist/ /var/www/campusswap/

# nginx 配置（改坏了）
nginx -t || cp /etc/nginx/conf.d/campusswap.conf.bak /etc/nginx/conf.d/campusswap.conf
systemctl reload nginx
```

**部署前先把旧配置备份成 `.bak`**，这条在 alpha 救过一次。

---

## 七、怎么填这篇

留空的都是**实测值**，不许估算：
- 时间点写到分钟（几点几分上线、几点几分自检通过）
- 失败也要记，写清「现象 → 判断依据 → 处置」，alpha 的两个真问题就是这么留下来的
- 数字只填跑出来的，跑不出来就写「未执行」并说明原因

> 评分看的不是「部署顺利」，是「知道自己在做什么」。
