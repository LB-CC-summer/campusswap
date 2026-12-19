# 部署记录 · v0.4.0

> 归属：廖炳程｜文件边界：`deploy/`、`.github/workflows/`、`tools/`
> 状态：**骨架已就绪，实测列留空待填**。填法见文末「怎么填」。

> **2026-12-17 更新**：服务器已开机并完成一次 develop 部署 + 自检，实测记录见文末 §八。
> 证据表（§四）第 6 项已由实跑填入；其余截图类证据与 `v0.4.0` tag 仍待 12/19 冻结时补。
>
> **2026-12-19 更新（冻结日）**：服务器同步 `origin/main`（`1c2076a`）→ 前端重新构建投放（13:55:12）→ 后端重启（13:55:20）；`/health` 200、巡检 8/8、冒烟 10/10。证据表六项已补（截图见 §四，另附 11 张前端走查图）。**`v0.4.0` tag 与 GitHub Release 已于 14:43 打出**：标注 tag 指向 `71dbb16`，Release 设为 Latest（见 §四 #1、§九 待办）。alpha 遗留第 4 条对账结果见 §二。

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
| 1 | `deploy/nginx.conf` 缺 `location = /health` | ✅ 已补（`927a99b`，仓库 `deploy/nginx.conf` 含精确匹配反代） | 部署即生效，巡检第 1 项验证 |
| 2 | 详情页英文键名（`attributes.ts` 映射表） | ⚠️→✅ **12/19 对账发现仓库版弱于服务器，已补回**：服务器原件有 `utils/attributes.ts`（30+ 键 + `attributeValue` 布尔/数组/空值处理）；仓库此前只在 `types/api.ts` 放了两键 `attributeLabel` 且值走 `String(v)`。已按原件恢复，见 PR #27（`fix/web-attributes-restore`） | 以服务器原件为准补进仓库；PR 待评审合入后随前端投放 |
| 3 | 发布页缺成色字段 | ✅ 已随成色纳入本期补齐（`Publish.vue` 六档下拉，118 行处 `CONDITION_LEVELS` 六档） | 随前端构建生效 |
| 4 | 服务器上那三个修复的**原始副本** | ✅ **已归零**（2026-12-19 冻结日对账） | 见下 |

**第 4 条的处置**：开机后 `scp` 拉回、与仓库版本逐行比对，
确认仓库版本不弱于服务器版本后，**服务器上的手工改动就可以废止**——
从此唯一副本在 GitHub，不再有「只在机器上」的修复。这一步做完要在本文记一行「已归零」。

> **2026-12-19 对账记录（已归零）**：从服务器 `/root/backup-hotfix-20261217/` 用 `scp` 拉回三份原件到本地 `work/lbc-work/alpha-hotfix-pull/`（`attributes.ts` 2500B / `index.ts` 19960B / `ProductDetail.vue` 25477B / `Publish.vue` 15582B，共 4 个文件、对应表里的 3 处修复），统一换行后与 `origin/develop`（`4960885`）逐文件 diff：
> - ① `/health` 反代：**该修复在 nginx 配置里，不在这三份前端原件里**；仓库 `deploy/nginx.conf` 已有 `location = /health`（精确匹配反代 `127.0.0.1:8080`），线上 `/etc/nginx/conf.d/campusswap.conf` 第 85-90 行也有（`access_log off` 在 90 行），`curl /health` 返回 200 JSON，**仓库 ≥ 服务器**；
> - ③ `Publish.vue` 成色六档：仓库已重写为 `CONDITION_LEVELS` 六档，**仓库 ≥ 服务器**（仓库 927 行 vs 原件 498 行，整页重写过）；
> - ② `attributes.ts` 属性映射：**仓库弱于服务器，未归零**——仓库把映射缩成 `types/api.ts` 里两键 `attributeLabel`（`condition` / `condition_description`），`ProductDetail.vue` 里值是 `String(v)`：`edition`、`book_name`、`has_notes` 等键仍露英文，`true`/`false` 直出成字符串。已按服务器原件恢复并扩到对比页，见 PR #27（`fix/web-attributes-restore`，`ed247e5`，4 files +90/−17）；`vue-tsc --noEmit` 通过、`npm run build` 成功、11 条属性断言全过。
> - 另 `api/index.ts`：仓库 542 行 vs 原件 488 行，原件独有的 7 行是「成色纳入前」的旧写法（`attributes: Record<string, unknown>`），仓库为其超集（多出定价建议、`AttributeValue` 类型等 61 行），**仓库 ≥ 服务器**。
>
> 结论：三处修复里两处仓库已覆盖，一处（属性映射）已补回仓库；服务器 `/root/backup-hotfix-20261217/` 里的手工改动**自此可废止**，唯一副本在 GitHub。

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
| 1 | `v0.4.0` tag 与 Release 页 | `git tag -a v0.4.0 -m "..."` → push → GitHub Release | ✅ 2026-12-19 14:43 已打：标注 tag `v0.4.0` 指向 `71dbb16`（`develop` 顶端，含 `origin/main` `4960885`；代码与线上 `1c2076a` 零差异）；Release `v0.4.0 — beta 定版` 设为 Latest：<https://github.com/LB-CC-summer/campusswap/releases/tag/v0.4.0> |
| 2 | `/health` 返回 JSON 的截图 | `curl -s http://159.138.9.165/health` | ✅ 2026-12-19 13:59 落图：`img/ops-04-health-1219.png` |
| 3 | 巡检 8 项全 PASS 的截图 | `tools/checkup.py --md` | ✅ 2026-12-19 13:59 落图：`img/ops-05-checkup-1219.png`（8/8，总耗时 334ms） |
| 4 | 冒烟 10/10 的截图 | `tools/smoke_test.py --md` | ✅ 2026-12-19 13:59 落图：`img/ops-06-smoke-1219.png`（10/10 全绿） |
| 5 | CI 里「单元测试条数门禁」变绿的截图 | GitHub Actions 页面 | ✅ 2026-12-19 13:59 落图：`img/ops-07-ci-gate-1219.png`（run `50450163255`，`develop @ 1c2076a`，303 passed / 门禁 ≥165 OK / 冒烟 10/10 / vue-tsc 与构建 success） |
| 6 | 三条写路径压测数据 | 见 `docs/beta/perf.md` | ✅ 2026-12-17 00:41 线上实跑，三路径各 50 条 / 5 并发全 200，已回填 |

> **图示说明**：上表 2~5 的图是把当天真实命令输出 / Actions 日志按终端排版渲染成的图片（图内底部均有「本图为实际命令输出/日志的排版渲染图」标注），不是终端原始截屏；原始文本存于 `work/lbc-evidence/*-1219.txt`。当天实跑时间 13:56:57（巡检）、13:57:01（冒烟）、13:57（`/health` 本机复测）；CI 那轮为 12/19 05:41:07Z 的 `develop @ 1c2076a`。
>
> ![health 200](img/ops-04-health-1219.png)
>
> ![巡检 8/8](img/ops-05-checkup-1219.png)
>
> ![冒烟 10/10](img/ops-06-smoke-1219.png)
>
> ![CI 门禁](img/ops-07-ci-gate-1219.png)
>
> 另附 11 张 12/19 前端走查实拍图（真实浏览器 1440×900 截图），见 §九。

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

---

## 八、2026-12-17 线上实跑记录（实测，不补写）

> 12/16 关机时线上曾返回 502；12/17 开机后按第六节/第三节口径完成一轮部署与自检。以下都是实际命令输出，时间 CST。

| 时间 | 事项 | 结果 |
| --- | --- | --- |
| 00:22 | 数据库补丁：10 个二级类目 + 存量商品补 `attributes.condition`（赖声雄 `db/beta-1216-online-patch.sql`） | 执行成功，备份 `/root/campusswap-backup-pre-patch-1216.sql`（文件 mtime 00:22） |
| 00:25:55 | 同步 `origin/develop`（`560e1a8`）到 `/opt/campusswap`，重启后端；nginx 重新加载（`ActiveEnterTimestamp` nginx 为 00:22:07） | `systemctl show campusswap -p ActiveEnterTimestamp` = 2026-12-17 00:25:55 CST；旧前端备份 `/root/backup-dist-20261217.tgz` 与旧手工补丁 `/root/backup-hotfix-20261217/` |
| 00:30 左右 | 首次试跑写压测（10 条）并发现残留 | 清理测试数据：备份 `/root/backup-20261217-loadtest/tables.sql` |
| 00:42:45 / 00:43:36 | `tools/checkup.py`（只读 8 项，`--md`，第二次带临时登录账号） | 第一次无账号 5 PASS/3 WARN；修脚本后 **8/8 PASS，0 WARN，结论「可演示」** |
| 00:44:08 | `tools/smoke_test.py --md` 对 `http://127.0.0.1` | **10/10 通过，全绿**（注册→登录→上传→发布→列表→详情→未授权 401；本次产生 userId=43、商品 id=1107） |
| 00:41:37–00:41:49 | `tools/load_test_write.py --allow-remote --count 50 --concurrency 5 --accounts 5 --probe-cost --md` 对 `http://159.138.9.165` | login/upload/publish 各 50 条、5 并发、全部 200、429=0、失败=0；数据已写入 `perf.md` 第六节 |
| 00:41 后 | 清理压测与冒烟残留（SQL 备份 `/root/backup-20261217-loadtest3/`、`/root/backup-20261217-smoke/`） | `products_test=0`、`lt_accounts=0`、`products_total=22`（21 on_sale + 1 draft）、`users_total=13`、uploads 仅剩 2 张 12/04–12/05 历史文件；`/api/products` 首页前 8 条均为真实商品 |

**这一轮部署暴露并已修的脚本缺陷**（都在 `fix/ops-beta-infra`，已推、CI 待刷新）：

1. `tools/load_test_write.py --probe-cost`：在 `seed_login_accounts()` 之前调用 → `SEED_ACCOUNTS` 为空 → `ZeroDivisionError: integer modulo by zero`（`probe_bcrypt_cost → do_login`）。已调换顺序并在 `probe_bcrypt_cost` 加空保护（`0be9605`）。
2. `tools/load_test_write.py --cleanup`：对 `on_sale` 商品 PATCH `{"status":"removed"}`，后端参数校验只认 `draft/on_sale` → HTTP 400「参数不合法」，脚本原先只打印「已软删 0 条」并退出 0。已改为逐条统计、打印原因与服务端清理 SQL，失败以退出码 4 结束；`do_upload` 记录后端 uuid 文件名（`0be9605`）。
3. `tools/checkup.py` 的 5/8 项此前**永远假 WARN**：`check_pricing` 请求没带 token；`check_uploads` 读 `images/imageUrls` 而列表接口字段是 `coverUrl`。已改为先登录再查定价并带 token、图片项读 `coverUrl`（`74ca029`）。修复后线上 **8/8 PASS，0 WARN，结论「可演示」**。
4. 测试：`server/tests` 全量 **303 passed**（`test_tools_ops.py` 32 条；新增 7 条离线用例覆盖上述缺陷）。

**遗留待办（记给商品域归属人）**

- `PATCH /api/products/{id}` 只实现「草稿→上架」，无卖家下架/删商品接口；`removed` 状态只存在于枚举和「我的发布」查询白名单。压测脚本的 `--cleanup` 要恢复自动清理，需商品域补一个 `on_sale → removed` 的接口（走 patch 提给赖声雄）。
- ~~`v0.4.0` tag 与 GitHub Release 属 12/19 冻结动作，今天未打。~~ → 12/19 14:43 已打（标注 tag `v0.4.0` → `71dbb16`，Release 已发布并设为 Latest），见 §四 #1。
- 证据表 2/3/4 的截图需手工补；文本结果已在本节。
- alpha 遗留第 4 条（开机拉回三个手工修复并比对归零）本轮未做——需先确认那三个修复对应哪几个文件，再做 `scp` 比对，不凭记忆宣称已归零。

**备注（防止误读）**：上表时间取自服务器文件 mtime、`systemctl show -p ActiveEnterTimestamp` 和脚本输出；巡检脚本在没有账号时第 5/6/8 项为 WARN 属正常（需要 `--account` 才能验登录态接口），带账号并修好脚本后 8/8 全 PASS。`/health` 最终复核（00:44:20 左右）返回 `200 {"code":200,"msg":"success","data":{"status":"ok","db":"ok"}}`；首页 `/api/products` total=21，前 5 条为 1023 软件工程二手课本、1021 台灯替换灯泡套装、1004 宿舍台灯（可调光）、1015 桌面小风扇、1019 简易鞋架，均 on_sale。

---

## 九、2026-12-19 冻结日线上记录（实测，CST）

> 主机 `159.138.9.165`，目录 `/opt/campusswap`。以下时间取自 `systemctl show -p ActiveEnterTimestamp`、服务器文件 mtime 与脚本输出。
>
> **14:34 复核**：`curl http://159.138.9.165/health` → 200 JSON（同上）；`GET /api/products` total=21；`systemctl is-active campusswap nginx` 均为 active；服务器仍为 `1c2076a`、工作区干净。

| 时间 | 事项 | 结果 |
| --- | --- | --- |
| 13:54:21 | 备份旧前端 `dist` → `/root/backup-dist-20261219-135421.tgz` | 成功（下线前快照） |
| 13:55:12 | 前端重新构建并投放 `/var/www/campusswap`（`rsync dist/`） | `index.html` 574B、mtime 13:55:12；assets 全部同分钟（`index-*.js` 190639B 等） |
| 13:55:20 | `systemctl restart campusswap`（代码已同步至 `1c2076a`，即 `origin/main` 当时最新） | `ActiveEnterTimestamp` = 13:55:20；nginx 未 reload（上次仍是 12-17 00:22:07，配置无变更） |
| 13:56:57 | `python3 tools/checkup.py --base http://127.0.0.1 --md`（只读 8 项，带临时校验账号） | **8/8 PASS，0 WARN，0 FAIL，结论「可演示」，总耗时 334ms**；`/health` db=ok 2ms；定价 `suggested=null`（`SAMPLE_TOO_SMALL`，属正常）；登录 275ms；图片反代可取得 `image/png` |
| 13:57:01 | `python3 tools/smoke_test.py --base http://127.0.0.1 --md` | **10/10 通过，全绿**（本次注册 userId=46、发布商品 id=1108；全部 200，无 token 的 `/api/users/me` 返回 401 `UNAUTHORIZED`） |
| 13:57 | 本机 `curl -s http://159.138.9.165/health` | `200 {"code":200,"msg":"success","data":{"status":"ok","db":"ok"},"bizCode":null,"traceId":null}` |
| 13:59 | 四张运维证据图落盘到 `docs/beta/img/`（`ops-04..07-1219.png`） | 见 §四 |
| 14:00–14:03 | 真实浏览器走查线上前端（1440×900，11 张截图） | 首页（未登录）/ 详情（未登录可看）/ 登录成功 / 发布表单 / 发布成功详情页 / 找物 / 智能 agent 回复 / 我的 等，见下 |
| 14:02 | 清理走查产生的测试商品 1109、临时账号 45 与其上传图（备份 `/root/backup-20261219-uitest/tables.sql`） | 清理后 `products_total=22`、`users_total=14`，上传目录只剩 2 张 12/04–12/05 历史文件；今日冒烟账号 46/47 与商品 1108/1109 复查均已不在库中 |
| 14:31–14:33 | alpha 遗留第 4 条对账 + 属性映射补回（PR #27 `ed247e5`） | 见 §二 对账记录；本地 `vue-tsc --noEmit` 通过、`npm run build` 成功 |

**前端走查截图（真实页面）**：

| 图 | 拍的是什么 |
| --- | --- |
| `ui-home-1219.png` | 首页未登录：集市 + 顶部 hero + 底部 Tab |
| `ui-home-loggedin-1219.png` | 登录后首页（右上角显示「巡检临时」） |
| `ui-detail-1219.png` | 商品详情页（未登录可看，含价格、状态、卖家、属性） |
| `ui-login-1219.png` | 登录页表单 |
| `ui-publish-1219.png` / `ui-publish-form-1219.png` | 发布页入口 / 点「直接填写」后的表单 |
| `ui-publish-filled-1219.png` | 发布表单已填：标题「演示商品-1219流程验证」、价格 12.5、分类/校区/交易方式/成色已选 |
| `ui-publish-done-1219.png` | 发布成功后的详情页：¥12.50 在售、灯具 · 大学城校区 · 仅面交 · 八成新 |
| `ui-finder-1219.png` | 找物页 |
| `ui-agent-reply-1219.png` | 智能 agent 对「200 以内的台灯」的回复 |
| `ui-me-1219.png` | 我的页（已登录） |

> 注意：走查中发布的那条商品（id=1109）与临时账号（id=45）当天已清理，**线上不保留演示数据**；`ui-publish-done-1219.png` 是清理前拍的。

**遗留待办的 12/19 更新**

- ✅ ~~无卖家下架/删商品接口~~ → 已由 `fix/products-removed` 分支补：`PATCH /api/products/{id}` 接受 `on_sale → removed`（仅卖家本人、带并发保护），并加测试；PR #26（`e3199d5`，CI 绿）待商品域归属人评审。压测脚本 `--cleanup` 的自动软删即可恢复。
- ✅ `v0.4.0` tag 与 GitHub Release 已打（12/19 14:43 CST，BaiTi）：标注 tag 指向定版提交 `71dbb16`（`develop` 顶端）并 push；GitHub Release `v0.4.0 — beta 定版` 正文六节（版本定位 / 与 v0.3.0 的差别 / 本版包含 / 验证记录 / 已知边界 / 未含版本），设为 Latest。链接：<https://github.com/LB-CC-summer/campusswap/releases/tag/v0.4.0>。边界：PR #26（`e3199d5`）、PR #27（`ed247e5`）仍在评审，未含在本 tag。
- ✅ ~~证据表 2/3/4 的截图需手工补~~ → 12/19 已落图（§四，排版渲染图 4 张，原文见 `work/lbc-evidence`）。
- ✅ ~~alpha 遗留第 4 条未做~~ → 12/19 已对账归零，并发现/补回属性映射缺口（§二，PR #27）。