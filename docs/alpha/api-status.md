# 接口实现状态对照（api-status）

> 用途：把《03-核心接口设计说明书》§3 的接口清单，逐条对照**代码里真实存在的路由**，标出「已实现 / 未实现」。
> 判据只有一条：**后端 `server/modules/` 里有对应路由且能返回统一外壳**。文档写了代码没做，算未实现。
> 更新方式：每次合并到 `main` 前重跑一遍下方命令，不凭记忆改。

```bash
# 抽取当前代码的全部路由
for m in auth users campus category products upload search agent trade message contact report admin; do
  echo "--- $m ---"; grep -hE "@router\.(get|post|put|patch|delete)" server/modules/$m/router.py 2>/dev/null
done
```

核对时间：**2026-12-04 17:40**，基线 `main@9168a7c`。

---

## 一、总览

| 项 | 数 |
|---|---|
| 文档 §3 声明的端点数 | 18 |
| 按行展开实际端点数（#6、#9、#13 各含两个动作） | **19** |
| 已实现 | **9** |
| 未实现 | **10** |
| 代码有、文档未定义 | **2**（类目、上传） |

> §3 写「共 16 项、18 个端点」，但把 #6（cancel/complete）、#9（accept/close）、#13（建草稿/上架）各按两个端点展开后是 19 个。**建议把 §3 的计数改成 19**，或把 #13 拆成两行，否则答辩对着文档数会数不平。

---

## 二、逐条状态

### 已实现（9 个端点 / 8 项）

| # | 接口 | 方法 路径 | 状态 | 代码位置 |
|---|---|---|---|---|
| 0a | 注册 | `POST /api/auth/register` | ✅ | `server/modules/auth/router.py` |
| 0b | 登录 | `POST /api/auth/login` | ✅ | `server/modules/auth/router.py` |
| 0c | 当前用户 | `GET /api/users/me` | ✅ | `server/modules/users/router.py` |
| 1 | 校区列表 | `GET /api/campus/list` | ✅ | `server/modules/campus/router.py` |
| 2 | 商品列表 | `GET /api/product/list` | ✅ | `server/modules/products/router.py` |
| 3 | 商品详情 | `GET /api/product/{productId}` | ✅ | `server/modules/products/router.py` |
| 13a | 创建草稿 | `POST /api/listing-drafts` | ✅ | `server/modules/products/router.py` |
| 13b | 草稿转在售 | `PATCH /api/products/{productId}` | ✅ | `server/modules/products/router.py` |
| 4 | 智能检索 | `POST /api/ai/search` | ✅ | `server/modules/agent/router.py`（12/05 合入，含 SQL 降级） |

补充说明：

- 校区与类目各有**两套路径并存**（`/api/campus/list` 与 `/api/campuses`、`/api/category/list` 与 `/api/categories`），这是 C-03 裁决「MVP 保留动词式、资源式并行」的落地结果，两套都通，不是重复定义。
- 商品列表与详情同样支持两套（`/api/product/list` 与 `/api/products`、`/api/product/{id}` 与 `/api/products/{id}`），前端当前走资源式。
- 草稿接口按图 2-6 拆成「建草稿」与「PATCH 转在售」两个动作，与 §4.11 一致；后端要求上架必须有图片，无图时 `PATCH` 会被拒。

### 未实现（10 个端点 / 7 项）

| # | 接口 | 方法 路径 | 状态 | 阻塞点 |
|---|---|---|---|---|
| 5 | 立即购买 | `POST /api/trade/apply` | ❌ | 交易域未开工，本期列入「不做」 |
| 6a | 取消交易 | `POST /api/trade/{tradeId}/cancel` | ❌ | 同上 |
| 6b | 完成交易 | `POST /api/trade/{tradeId}/complete` | ❌ | 同上 |
| 7 | 消息列表 | `GET /api/message/list` | ❌ | 聊天域未开工，前端 `Chat.vue` 为静态页 |
| 8 | 联系方式申请 | `POST /api/contact/apply` | ❌ | 依赖会话，随聊天域一起推 |
| 9a | 联系方式同意 | `POST /api/contact/{exchangeId}/accept` | ❌ | 同上 |
| 9b | 联系方式关闭 | `POST /api/contact/{exchangeId}/close` | ❌ | 同上 |
| 10 | 举报 | `POST /api/report/create` | ❌ | 后台域未开工，前端举报按钮为提示占位 |
| 11 | 后台查看聊天申请 | `POST /api/admin/chat-access/apply` | ❌ | 后台管理五页本期不做 |
| 12 | 后台读取聊天片段 | `GET /api/admin/message/list` | ❌ | 同上 |

### 代码有、文档未定义（2 个）

| 接口 | 方法 路径 | 状态 | 处理建议 |
|---|---|---|---|
| 类目列表 | `GET /api/categories`、`/api/category/list` | ⚠️ 已实现 | 补进 §3，编号 1b；发布页与集市筛选都依赖它 |
| 图片上传 | `POST /api/upload` | ⚠️ 已实现 | 补进 §3，编号 14；限 5MB，返回 URL |

> 这两条目前只在《01》的行文里提到，`03` 没有正式定义。答辩若被问「上传接口的入参与限制」，只能翻代码，建议补一节 §4.12。

---

## 三、按验收标准（AC）反查

只列本期能演示的部分，避免答辩被追问时找不到落点：

| AC | 内容 | 支撑接口 | 当前状态 |
|---|---|---|---|
| AC-01 | 浏览与筛选商品 | #2、#3 | ✅ 可演示 |
| AC-07 | 发布商品 | #13a、#13b、`/api/upload` | ✅ 可演示 |
| AC-14 | 注册登录与鉴权 | #0a、#0b、#0c | ✅ 可演示 |
| AC-02 / AC-04 / AC-13 / AC-16 | 智能找物、多轮条件、降级、无结果提示 | #4 | ✅ 已实现，四类场景留证见 `docs/alpha/agent-search-test.md` |
| AC-10 / AC-11 / AC-15 | 交易、消息、联系方式 | #5–#9 | ❌ 未实现，列为 beta |

---

## 四、这张表怎么用

1. **12/04 功能冻结前**：拿这张表点名，未实现的 11 个端点里，只有 #4 还能救，其余如实写进「不足」。
2. **12/06 冲刺总结**：`是否实现了冲刺计划中的改进` 一节直接引用本表数字，不另编。
3. **答辩 PPT 架构页**：讲「13 项核心 + 支撑接口，本期落地 7 项」比讲「全部完成」安全——被点开看代码时不会翻车。
