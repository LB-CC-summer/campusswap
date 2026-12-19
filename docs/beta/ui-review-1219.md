# beta 走查 · 12/19

**核对对象**：`develop` `1b976d8`（= `v0.4.1` + 12/19 文档同步）· 线上已投放前端（首页 `assets/index-DUgbfcw1.js` 及 `MyPublish` / `MyFavorites` / `ProductDetail` 分片）
**记录人**：胡俐伶
**依据**：`docs/beta/scope-decisions.md`（12/16 22:40 补充裁决）、`docs/beta/ui-copy-1217.md`、`docs/beta/ui-copy-1216.md`（W-4 / W-3 / 基础文案）

> **怎么读**：第一节是未对上 / 要 PM 定口径的 3 条；第二节是通过项；第三节是备注。
> **不计入问题**：前端自加且不违反口径的文案（列表页「← 返回」、两句空态说明、收藏卡「取消收藏 / 处理中…」、列表错误态「内容没能加载出来 / 请检查网络后重试。/ 重试」）；详情页 `reserved` 说明条里的「有疑问可以先咨询卖家」未限定站内渠道，不算问题。

## 一、未对上 / 待定口径

> **PM 裁决（12/19 20:50，翁佳华）**：S-1 **收紧**（后端 `my_products` 默认只回 `draft / on_sale`，`status` 只收这两个）；S-2 **同口径收紧**（`list_favorites` 只返回 `on_sale / reserved`，对齐集市 `LISTABLE`，DB `favorite` 行保留）；S-3 **不改**（既有行为，列已知边界）。「界面里也不出现」的精确范围：**「已预订」不进入「我的发布」；「已售出 / 已下架」不进入「我的发布」「我的收藏」；「我的收藏」保留已预订并照常显示「已预订」标签**（与集市一致）。口径原文、理由与分工见 `docs/beta/scope-decisions.md` 第五节。**前端不改**；截至 20:50，S-1 / S-2 的后端过滤与单测待赖声雄 PR 合入后生效，生效前本节 S-1 仍为线上现状。

| 编号 | 级别 | 位置 | 要改成什么 | 怎么验收 |
|---|---|---|---|---|
| S-1 | P0 · 已定：收紧 | 我的发布 · 列表状态 | 只返回并展示「在售」「草稿」；「已预订 / 已售出 / 已下架」不出现（后端 `my_products` 默认过滤；`status` 只收 `draft` / `on_sale`，其余 400） | 账号下有 `reserved / sold / removed` 商品时，「我的发布」不显示它们也不出现对应状态文字；下架后的商品不再回到列表 |
| S-2 | 已定：同口径收紧 | 我的收藏 · 列表状态 | 只返回 `on_sale` / `reserved`（对齐集市 `LISTABLE`）；收藏的商品变 `sold` / `removed` 后从列表过滤（`total` 同减），DB `favorite` 行保留不删 | 收藏 `sold` / `removed` 商品后 `GET /api/favorites` 不返回、`total` 减 1；`reserved` 保留；库中 `favorite` 行仍在 |
| S-3 | 已定：不改（已知边界） | 集市 / 详情页 · 既有状态展示 | 不改既有行为：详情页展示真实 `status` 属《04》T06 要求；集市 2 条 `reserved` 为种子既有，冻结日后不动 | 集市 `total=21`、详情页状态标签与说明条不变 |

### S-1 「我的发布」会把「已预订 / 已售出 / 已下架」显示出来

**位置**：`/me/publish`（`web/src/views/MyPublish.vue`）→ `GET /api/products/mine`

**现状**
- 后端 `server/modules/products/router.py:371-384` 的 `my_products`：`allowed = ("draft", "on_sale", "reserved", "sold", "removed")`，**不传 `status` 时完全不按状态过滤**，返回该卖家全部商品。
- 前端 `web/src/views/MyPublish.vue:22` 只传 `{ page: 1, pageSize: 50 }`，没传状态；且接口 `status` 只收单值，前端拿不到「草稿 + 在售」两种。
- 商品卡 `web/src/components/ProductCard.vue:51-57, 73-75, 89` 对非 `on_sale` 状态照常渲染「已预订 / 已售出 / 已下架」角标与信息行。

**依据**
- `scope-decisions.md` §三 W-1 后端验收原文：「按当前登录用户过滤的『我的发布』列表（`product.seller_id = 当前用户`，**含 `draft` / `on_sale`**，按更新时间倒序）」。
- 同节「本期不做、界面里也不出现」原文列出：「发布五态里的『已预订 / 已售出 / 已下架』（没有流程走到）」。
- `ui-copy-1217.md` §二：「状态文字只出现『在售』『草稿』；后三种状态（已预订 / 已售出 / 已下架）不显示。」
- 需注意：`scope-decisions.md` §四 另有一句「……不展示，**列表按现有真实状态给**」，可被读成允许列表按真实状态展示。该句与 §三 W-1「含 `draft` / `on_sale`」及其「界面里也不出现」相冲突，请 PM 择一，并写明以哪句为准。

**影响**
- 不是理论情况：`db/seed.sql` 本身有 `reserved`（id 1002 等）和 `sold` 商品（`db/seed.sql:134,138,180`），对应卖家账号登录会在「我的发布」看到。
- PR #26 已合入卖家下架（`on_sale → removed`，`PATCH /api/products/{id}`）；下架一次后该商品会**重新出现在「我的发布」并显示「已下架」**。

**建议**：后端 `my_products` 不传 `status` 时默认限定 `Product.status.in_(("draft", "on_sale"))`；前端不必改（当前就是不传）。若 PM 认可按真实状态展示，请在 `scope-decisions.md` 改口径，不要只在群里说。

**验收**：用种子里的 `reserved / sold` 卖家账号进「我的发布」，列表条数与页面文字里均无「已预订 / 已售出 / 已下架」；把一件在售商品下架后，它不再出现在「我的发布」。

### S-2 「我的收藏」同样不按状态过滤

- 后端 `server/modules/favorites/router.py:83-104` 的 `list_favorites` 只按 `Favorite.user_id` 取收藏并 join `Product`，不看 `Product.status`；收藏的商品变成 `sold` / `removed` 后仍留在列表，`ProductCard` 照常显示「已售出 / 已下架」。
- PM 的 W-2 验收只写「返回商品卡字段」，1217 §三 也没限制收藏状态，因此**不判为不符**；只提请 PM 顺带定口径：与 S-1 一样过滤，还是收藏夹允许保留（已结束商品仍展示状态标签）。

### S-3 集市与详情页的既有状态展示（非本轮改动）

- 集市 `GET /api/products` 默认 `LISTABLE = ("on_sale", "reserved")`（`server/modules/products/router.py:36, 236-244`）。线上 12/19 实测 21 条里 2 条 `reserved`（1016、1002），`ProductCard` 会显示「已预订」。
- 直接打开 `reserved / sold / removed` 的详情页时，仍显示对应状态标签与说明条（`web/src/views/ProductDetail.vue:47-56, 247-248, 277`）。
- 两处都在 12/17–12/19 改动之前就有，不在 W-1 / W-2 范围内；这里只列事实：若 PM 的「界面里也不出现」只指「我的发布」，本条不成立；若按全站字面，需另立条目由 PM 定。

## 二、通过项

**入口与路由**
- `Me.vue:45-53`：三个入口「我的发布」「我的收藏」「安全提示」，顺序正确，无求购 / 三项设置 / 统计四格。
- `router/index.ts:73-82, 130-131`：`/me/publish`、`/me/favorites` 均为 `requiresAuth`，未登录落 `/login?redirect=<fullPath>`；`Login.vue:115-116` 登录后按 `redirect` 跳回。
- 页面标题 `我的发布 · 校易集`、`我的收藏 · 校易集`、`我的 · 校易集`、`安全提示 · 校易集`。

**W-1 我的发布**
- 后端 `GET /api/products/mine` 按 `seller_id` 过滤、`updated_at` 倒序、未登录 401（线上实测 401）；只能看到本人商品。
- `MyPublish.vue`：标题「我的发布」；空态标题「还没有发布过闲置」+ 按钮「去发布」进发布页；列表商品卡 `actions="view"`，沿用集市卡。

**W-2 我的收藏**
- 后端 `POST /api/favorites`（body `{ productId }`）、`DELETE /api/favorites/{productId}`、`GET /api/favorites` 路径与 `api/index.ts:237-285` 预留一致；重复收藏 / 取消幂等；未登录 401（线上实测）。
- `MyFavorites.vue`：标题「我的收藏」；空态「还没有收藏的闲置」+「去集市看看」；取消成功提示 `已取消收藏`，该条从列表移除，空了出空态；失败兜底 `操作失败，请重试`。

**详情页 6.1~6.3**
- 6.1：`api/index.ts:242` `FAVORITE_READY = true`；`ProductDetail.vue:133-151, 294-343`——收藏按钮仅非本人显示（`v-if="!isOwner"`），显示「收藏 / 已收藏」与 ☆/★，无置灰、无 `title` 旧句；未登录 `goLogin()` 带 `redirect` 回商品；成功 `已收藏，可在「我的」里查看`、取消 `已取消收藏`、失败回滚并提示错误；收藏态取后端 `isFavorited`。
- 6.2：`ProductDetail.vue:323-324` 与 1217 逐字一致：标题「当面验货，再付款」；正文「不公开手机号、微信号或精确到门牌号的地址；面交选校内公共区域，跨校区建议邮寄。」
- 6.3：真实模式（`REPORT_READY = false`）下右上「举报」不渲染（`ProductDetail.vue:294`）；「咨询卖家」「立即购买」及 `consultHint` 已移除；非本人底栏只留「收藏」一个按钮（`ProductDetail.vue:332-343`），本人商品无底栏按钮。

**禁用词与既有 W-4 / W-3**
- `web/src` 源码全量检索、线上全部 JS 分片检索：「暂未开放」均为 **0 处**；`reportProduct` 报错已改为「举报入口当前不可用」（`api/index.ts:312`）；「beta 阶段开放」等旧句已清。
- 底部第四个 tab「我的」存在；`Safety.vue` 五段文案未改动，与 1216 一致。

**线上投放**
- 首页已从 `index-OGJQrY8W.js` 切到 `index-DUgbfcw1.js`，含 `MyPublish` / `MyFavorites` 分片及上述收藏、安全提示文案；`/health` 200。
- v0.4.1 属性映射 `web/src/utils/attributes.ts` 已合入，线上可见「版次 / 有笔记 / 无笔记」，不属 1217 文案范围。

## 三、备注

- 两个列表均为 `pageSize: 50` 写死、无翻页；超过 50 条看不到，不影响本次最小验收。
- 非界面残留：未挂路由的 `web/src/views/Messages.vue:45` 仍有「咨询卖家」旧句，但 `/messages*` 已重定向回首页，不进页面；`web/README.md`、`tokens.css`、`router/index.ts` 旧注释里的 beta 阶段说法不是界面文案。
- `ProductDetail.vue:52` 的 `reserved` 说明条仍写「有疑问可以先咨询卖家」，未限定站内渠道，按可接受处理，不列为问题。

## 四、口径落地跟踪（12/19 20:50，翁佳华补）

- **S-1 / S-2**：赖声雄已提 PR #32（3 提交，5 文件），12/19 21:29 合入 `develop`（`ffcf3d3`，CI 前端/后端双绿）。改动：`my_products` 默认只回 `draft / on_sale`，`status` 只收这两个，其余 400 `INVALID_PARAM`；`list_favorites` join 后过滤 `Product.status.in_(("on_sale","reserved"))`，`total` 按过滤后计，favorite 行不删；新增 `server/tests/test_mine_favorites_scope.py` 13 条，并按 S-1 更新 `test_product_remove.py` 1 条断言；`Favorite.id` 补 `BigInteger().with_variant(Integer, "sqlite")`（仅测试库自增，MySQL 仍 BIGINT）。翁佳华本地复跑 `346 passed, 5 warnings in 7.18s`，CI 同提交 `346 passed, 5 warnings in 4.05s`、条数门禁通过 346。**余下**：廖炳程拉 `develop` 重启后端（前端不用重建），按 `scope-decisions.md` §五 四条验收并在本文件回填线上结果。
- **S-3**：不改；集市 `LISTABLE` 含 `reserved`、详情页显示真实 `status` 写入博客 / 讲稿「已知边界」。
- **前端**：`MyPublish.vue` / `MyFavorites.vue` 不改；口径已同步廖颖欣，其代码无需变更。
- **数字同步**：✅ 12/19 21:40 已完成。单测 333 → **346 条 / 15 文件**，CI `ffcf3d3` 实测 `346 passed, 5 warnings in 4.05s`，本地 Windows `346 passed, 5 warnings in 7.18s`。已同步博客（B-01、完成情况、遗留表、5.1 表加 `test_mine_favorites_scope.py`、图 1 与图注）、讲稿（P05、Q4）、PPT（slide2 目录「303→346」、slide5 测试页 346/15/4.05s、slide7 遗留页）、`docs/beta/unit-test.md`，图 1 换为 `docs/beta/img/test-01-pytest-346.png`（原始输出 `test-01-pytest-346.log`；旧 333 图与日志保留）。
