# 冒烟测试用例表（smoke）

> 负责人：**廖炳程（3124004429）**
> 执行方式：`python3 tools/smoke_test.py --base <站点地址> --md`
> 归档要求见 [`docs/alpha/README.md`](README.md)：「每天回归一次，字段为 编号 / 操作 / 预期 / 实际 / 结论」。

---

## 一、为什么只做 10 条

冒烟测试的目的是**判断"这一版还能不能演示"**，不是找 bug。所以用例只覆盖
「一条链路走不通就立刻暴露」的环节：

- 服务活着吗（1）
- 基础数据在吗（2、3）
- 能不能注册、登录、证明身份（4、5、6）
- 能不能发布、看到、点开（7、8、9）
- 未登录有没有被拦住（10）

**能一眼看出坏在哪**比**测得全**重要。功能细节归联调和验收用例，不归这里。

## 二、怎么定"通过"

三条硬标准，缺一条就算不通过：

1. **HTTP 状态码对**——不是"返回了东西"就算对。未登录必须 401，不能是 200 带空 data。
2. **统一返回壳完整**——`code / msg / data / bizCode / traceId` 五个字段在（见 `docs/03` §2.2）。前端靠这套壳统一报错，缺字段就得每页单独判。
3. **业务字段对得上**——`userId` 与注册时一致、`data.db` 是 `ok`、列表条数不为 0。

> 第三条最容易放水。接口返回 200 但 `items` 是空的，页面就是一片空白，
> 这比报错更难排查——报错至少知道坏了，空白会让人以为是没数据。

## 三、10 条用例

| # | 编号 | 操作 | 预期 | 实际 | 结论 |
|---|---|---|---|---|---|
| 1 | S-01 | `GET /health` | HTTP 200，`data.db = "ok"` | 待执行 | ☐ |
| 2 | S-02 | `GET /api/campuses` | HTTP 200，返回 5 个校区 | 待执行 | ☐ |
| 3 | S-03 | `GET /api/categories` | HTTP 200，至少 1 条 | 待执行 | ☐ |
| 4 | S-04 | `POST /api/auth/register` | HTTP 200，返回 `userId` | 待执行 | ☐ |
| 5 | S-05 | `POST /api/auth/login` | HTTP 200，返回 `token` | 待执行 | ☐ |
| 6 | S-06 | `GET /api/users/me`（带 token） | HTTP 200，`userId` 与注册一致，**不含 password** | 待执行 | ☐ |
| 7 | S-07 | `POST /api/products` | HTTP 200/201，返回商品 id | 待执行 | ☐ |
| 8 | S-08 | `GET /api/products?campusId=1&page=1&pageSize=10` | HTTP 200，`items` 非空 | 待执行 | ☐ |
| 9 | S-09 | `GET /api/products/{id}` | HTTP 200，含 `title` 与 `price` | 待执行 | ☐ |
| 10 | S-10 | `GET /api/users/me`（**不带 token**） | HTTP **401**，`bizCode = "UNAUTHORIZED"` | 待执行 | ☐ |

### 用例设计说明

| 用例 | 为什么必须单独立一条 |
|---|---|
| S-01 | `/health` 里 `db` 字段是 `degraded` 时，接口全都能开但全都不出数据——这条能把"服务活着但库断了"和"服务死了"区分开 |
| S-02 | 5 个校区是 AC-17 的前提，少一个说明种子数据没导全 |
| S-06 | 顺手验隐私：返回体里一旦出现 `password` 就是数据泄漏，必须当场发现 |
| S-08 | 返回 200 但 `items` 为空是最难排查的失败形态，所以把"非空"写成硬条件 |
| S-10 | 鉴权最容易被写成"先放行后面再补"。不带 token 能读到用户信息，上线即事故 |

## 四、回归记录

> 每次执行追加一行。**没执行就写"未执行"，不补填数字。**

| 日期 | 目标 | 通过/总数 | 失败项 | 执行人 |
|---|---|---|---|---|
| 2026-12-04 | CI（MySQL 8.0 + uvicorn，GitHub Actions） | **10/10** | 无 | 廖炳程（CI 自动执行） |

### 最近一次执行明细

> 执行环境：GitHub Actions，`ubuntu-latest` + `mysql:8.0` service container，
> 空库 + `db/seed.sql`，**不连线上库**。命令：`python tools/smoke_test.py --base http://127.0.0.1:8080 --md`
> 对应提交：`23bcfab`

| # | 用例 | 预期 | 实际 | 结论 | 备注 |
|---|---|---|---|---|---|
| 1 | GET /health | HTTP 200，外壳完整，data.db = "ok" | HTTP 200，db=ok | ✅ | — |
| 2 | GET /api/campuses | HTTP 200，返回 5 个校区 | HTTP 200，5 条 | ✅ | — |
| 3 | GET /api/categories | HTTP 200，至少 1 条 | HTTP 200，9 条 | ✅ | — |
| 4 | POST /api/auth/register | HTTP 200，返回 userId | HTTP 200，userId=7 | ✅ | — |
| 5 | POST /api/auth/login | HTTP 200，返回 token | HTTP 200，token 有 | ✅ | — |
| 6 | GET /api/users/me | HTTP 200，userId 与注册一致，且不含 password | HTTP 200，userId=7 | ✅ | — |
| 7 | POST /api/upload + POST /api/products | 上传返回 URL，发布返回商品 id | HTTP 200，id 已返回 | ✅ | 后端要求上架必须有图片 |
| 8 | GET /api/products（带校区筛选） | HTTP 200，items 非空 | HTTP 200，5 条 | ✅ | — |
| 9 | GET /api/products/{id} | HTTP 200，含 title 与 price | HTTP 200，字段齐全 | ✅ | — |
| 10 | GET /api/users/me（不带 token） | HTTP 401，bizCode = "UNAUTHORIZED" | HTTP 401，bizCode=UNAUTHORIZED | ✅ | — |

### 首轮失败记录（保留，说明冒烟确实在起作用）

第一次跑 CI 时是 **8/10**，两条失败，各暴露一个真问题：

| 失败项 | 现象 | 根因 | 处置 |
|---|---|---|---|
| 全部（服务起不来） | uvicorn 直接退出，`SettingsError: error parsing value for field "cors_origins"` | `server/.env.example` 里的 `CORS_ORIGINS=http://localhost:5173` 不是合法 JSON，而 pydantic-settings 2.x 会先把 `list[str]` 字段的 env 值当 JSON 解码，失败即抛错，且发生在 `import config` 那一刻 | **已修**（提交 `c5e54de`，加 `NoDecode`）。这是上线必炸的 bug，本地因为没写 `CORS_ORIGINS` 一直没暴露 |
| S-07 发布商品 | HTTP 400，`INVALID_PARAM` | **不是 bug**：后端规则是「上架必须至少 1 张图片」，我的用例没带图片 | **改用例**（提交 `23bcfab`），第 7 条改为「先上传再发布」 |

> 这两条都值得写进答辩：**冒烟的价值不在于它全绿，而在于它红的时候指向的是真问题。**
> 第一条是上线必炸的配置 bug，第二条是用例本身写错——冒烟两种都抓到了，且没有混淆。

<!-- 最近一次执行结果粘贴区（保持这个注释，方便找到） -->
| # | 用例 | 预期 | 实际 | 结论 | 备注 |
|---|---|---|---|---|---|

<!-- 粘贴区结束 -->

## 五、判定与处置

| 结果 | 处置 |
|---|---|
| 10/10 通过 | 这一版可以演示，打 release 前必须达到 |
| 1–3 条失败，且都在 4–9 范围内 | 可演示，但要在当日留痕里写明坏在哪 |
| **S-01 或 S-10 失败** | **不可演示**。前者是服务或数据库挂了，后者是鉴权漏洞，都必须先修 |
| S-02 / S-03 失败 | 种子数据问题，5 分钟能修，重导 `db/seed.sql` |

> S-01 与 S-10 是"红线用例"：这两条不过，后面 8 条全过也不代表能上线。

## 六、覆盖范围的诚实说明

这 10 条**没有**覆盖：

- 商品状态流转与越权（`PATCH /api/products/{id}` 改他人商品）——归验收用例
- 智能找物 `/api/ai/search` 及其降级——叶浚轩的场景抽测负责，见其 PR
- 分页边界、并发抢单——压测与并发用例负责
- 图片格式与体积边界（仅验了 1x1 PNG 能传通）——归联调用例

> 写在这里是为了答辩被问"你们测试做得怎么样"时能如实回答：
> **冒烟 10 条是准入检查，不是完整测试。** 完整测试的分层见
> [`docs/alpha/perf.md`](perf.md) 与答辩 PPT 的测试章节。

## 七、在 CI 里怎么跑

每次推送 `develop`、或对 `develop` / `main` 提 PR，GitHub Actions 会自动：

1. 起一个 `mysql:8.0` 服务容器
2. 导入 `db/schema.sql` 与 `db/seed.sql`
3. 启动 uvicorn
4. 跑本套冒烟（`--md` 模式）
5. 任一条失败 → job 变红，阻断合并

配置见 [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml)。
**这一步是硬门禁**，不是提示：红了就说明这一版不能演示。

### 本地先验一遍

改冒烟用例时不必等 CI，仓库里带了一个假后端：

```bash
# 终端 1：起假后端（只用于验证脚本逻辑，不是真接口）
python tools/fake_server.py 8765

# 终端 2：跑冒烟
python tools/smoke_test.py --base http://127.0.0.1:8765
```

假后端故意复刻了「上架必须有图片」这条规则，所以它能验证用例有没有写对。

---

*拾集小队 · 廖炳程 · 2026-12-04*
