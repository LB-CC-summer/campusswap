# 定价与文案 · 接口契约（12/09 冻结）

> 状态：**已冻结**。此后字段增删须在群内同步，并同时通知廖颖欣（前端）与叶浚轩（提示词）。
> 上游：`docs/beta/ui-copy-template.md`（胡俐伶，文案模板与拦截规则）。两份冲突时**以本文为准**，模板文改，契约不动。
> 落点：`server/modules/products/router.py`（定价）、`server/modules/agent/router.py`（文案）。

---

## 一、总览

| 接口 | 方法 | 谁做 | 干什么 | 落库 |
| --- | --- | --- | --- | --- |
| `/api/products/pricing-suggest` | GET | 赖声雄 | 按类目与校区的历史成交价给一个建议价 | 否 |
| `/api/ai/copy` | POST | 叶浚轩 | 一句话生成标题与描述草稿 | 否 |

两条都**只读**，不写任何表。存草稿与发布继续用现成的 `POST /api/listing-drafts` 与 `POST /api/products`，一行不改。

两条都要求登录（`get_current_user`），与 `/api/ai/search` 一致。发布页本来就要登录，不给匿名开。

**共同的硬约束**：定价或文案失败，**都不能让发布失败**。前端拿不到建议就正常填表，这是体验底线。

---

## 二、定价接口

### 2.1 请求

```
GET /api/products/pricing-suggest?categoryId=3&campusId=2
```

| 参数 | 必填 | 说明 |
| --- | --- | --- |
| `categoryId` | 是 | 二级类目 id。传一级返回 `400 INVALID_PARAM`，不自动下钻 |
| `campusId` | 是 | 校区 id |

用 GET 不用 POST：纯查询、无副作用、可缓存，省掉一个请求体校验。

### 2.2 样本池口径

这一段答辩会被追问，先写死：

| 项 | 口径 |
| --- | --- |
| 状态 | `status IN ('on_sale', 'sold')`。**含在售与已售**，`reserved` / `removed` / `draft` 排除 |
| 类目 | `category_id = ?` 精确匹配，不做跨类目 |
| 校区 | `campus_id = ?`；样本不足时退回全校区，见 2.4 |
| 价格 | `price > 0`，排除异常值 |
| 时间 | **不限时间**。beta 期间数据量小，限 30 天会把样本砍到个位数 |

**取中位数，不取平均值。** 二手价分布长尾，一件 5000 的笔记本能把均价拉到荒唐的位置。P25 与 P75 作区间，不用 min/max——极值对用户没有参考价值，只会让建议看起来不靠谱。

### 2.3 成功响应

```json
{
  "code": 200,
  "msg": "success",
  "data": {
    "suggested": 300,
    "low": 240,
    "high": 380,
    "sampleSize": 12,
    "scope": "campus",
    "comparable": [
      {"productId": 18, "title": "罗技 M185 无线鼠标", "price": 25, "status": "sold"},
      {"productId": 42, "title": "宿舍台灯 可调光", "price": 30, "status": "on_sale"}
    ]
  },
  "bizCode": null,
  "traceId": "..."
}
```

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `suggested` | int 或 null | 建议价，单位元，四舍五入到整数。样本不足为 `null` |
| `low` / `high` | int 或 null | P25 与 P75，同为整数 |
| `sampleSize` | int | 实际参与计算的条数，**如实返回，不凑数** |
| `scope` | string | `campus`（同校区）或 `global`（退回全校） |
| `comparable` | array | 最多 3 条参照，按价格接近 `suggested` 排序。前端展示为「同类在售」 |
| `reason` | string | 仅在 `suggested` 为 `null` 时出现，取值见 2.4 |

### 2.4 样本不足

**不报错，返回 200 + `suggested: null`。** 定价失败不该让用户看到红字。

| 情况 | scope | reason |
| --- | --- | --- |
| 同校区样本 < 5，全校区 ≥ 5 | `global` | 不出 `reason`，正常给价，前端加一句「参考全校同类」 |
| 全校区样本 < 5 | `global` | `SAMPLE_TOO_SMALL` |
| 查询异常（SQL 执行失败） | `campus` | `UNAVAILABLE` |

`UNAVAILABLE` 要写日志，不要静默吞掉。发布会当天如果有人发现建议价一直不出，日志是唯一线索。

### 2.5 前端行为（廖颖欣）

- `suggested` 非空：在价格输入框下方显示「同类成交价约 ¥300（240–380，12 条样本）」，附一个「用这个价」的小按钮，点了才填进去。**不自动填**——自动填会覆盖用户已经输入的数字。
- `suggested` 为 null：整块不显示。不显示「暂无数据」，那是无意义的信息。
- `scope == "global"`：文案改成「参考全校同类」，把范围说清楚，别让用户以为按本校区算的。

### 2.6 不做的事（本期）

- 按型号关键词加权（「iPad 9」与「iPad 6」不该同价）。需要标题分词与型号库，beta 不做。
- 按成色分层。成色在仓库代码里还没有，见模板文 0.3 第 2 条。
- 卖家信用加权。没有历史成交率数据。

这三条写进博客的「未来改进方向」，发布会可以讲，但别承诺本期有。

---

## 三、文案接口

### 3.1 请求

```json
POST /api/ai/copy
{
  "text": "毕业出台灯25块，东风路校区，仅面交",
  "categoryId": 3,
  "campusId": 2,
  "attributes": {"成色": "八成新"}
}
```

| 字段 | 必填 | 说明 |
| --- | --- | --- |
| `text` | 是 | 用户原话，1–200 字，前后去空白 |
| `categoryId` | 是 | 二级类目 id |
| `campusId` | 否 | 已选校区。**新增字段**，模板文 2.8 没有，用于 `prefill` 兜底 |
| `attributes` | 否 | 表单已有的属性，直接进提示词，不回显成追问 |

`campusId` 是我在这份契约里补的：用户在发布页可能已经选了校区，再从 `text` 里抽是浪费，也容易抽错。

### 3.2 成功响应

```json
{
  "code": 200,
  "msg": "success",
  "data": {
    "title": "宿舍台灯 八成新 可调光 仅面交",
    "description": "东风路校区自提，宿舍用了一年，灯罩无划痕。亮度三档可调，线长够用。",
    "prefill": {"price": 25, "campus": "东风路校区", "supportMail": false},
    "asks": ["model", "usage"],
    "degraded": false
  },
  "bizCode": null,
  "traceId": "..."
}
```

| 字段 | 说明 |
| --- | --- |
| `title` | 4–28 字，公式见模板文第五节 |
| `description` | 1–3 段，合计 ≤75 字，不换行超三行 |
| `prefill` | 只含识别到的键，识别不到就不返回该键。**不返回的键前端不要清空已填值** |
| `asks` | 要追问的项，取值 `model` / `usage` / `defect` / `accessory`，最多 3 个，按序渲染 |
| `degraded` | `true` 表示走的模板兜底，不是模型输出。前端提示「已生成简版，可手动补充」 |

`degraded` 的语义与 `/api/ai/search` 一致，同一个标记名，前端不必分别处理。

### 3.3 拦截（不生成）

```json
{
  "code": 400,
  "msg": "别只写类目，说说具体是什么",
  "data": {"blocking": ["item"]},
  "bizCode": "INPUT_TOO_VAGUE",
  "traceId": "..."
}
```

`blocking` 取值 `item` / `contact` / `prohibited`，与模板文 2.2 的 H1–H3 三条一一对应。前端拿到 400 就把 `msg` 原样贴到输入框下方，不再自己拼提示——**判定只做一份，在服务端**。

**要登记错误码**：`core/errors.py` 的 `ERROR_REGISTRY[400]` 目前只有 `INVALID_PARAM` 与 `CAMPUS_DISABLED`，需加 `INPUT_TOO_VAGUE`，否则这个 bizCode 在表里查不到。这条是柯燕纯的活，别漏。

联系方式（手机号、微信、QQ）命中时用 `400 INVALID_PARAM`，复用现成的 `core/privacy.py`，不新造码。

### 3.4 降级顺序

1. 有 Key，模型正常 → 正常输出，`degraded: false`
2. 无 Key / 超时 / 返回非法 JSON → 规则拼装：`物品名 + 成色 + 履约`，描述直接放用户原句，`degraded: true`
3. 连物品名都抽不出（`text` 只有"出个东西"）→ 不走 2，直接 `400 INPUT_TOO_VAGUE`。**降级不等于放行**

判定复用 `modules/agent/service.py` 里的抽取函数，不重新写一套。叶浚轩做这块时先看 `parse_query`，能复用就复用。

### 3.5 前端行为（廖颖欣）

- 生成的内容填进表单，但**不自动提交**，用户可见可改。
- `asks` 非空 → 展开「发布助手」卡片，按 `asks` 顺序追问，答完再调一次生成本接口（带 `attributes`），不落库。
- `prefill` 只填用户留空的字段。已有值不覆盖——这是体验事故的高发点。
- `web/src/api/index.ts` 里还没有 `listing-drafts` 的封装，顺手一起加。

---

## 四、限频

两个接口都要过柯燕纯的限频中间件：

| 接口 | 单用户额度 | 理由 |
| --- | --- | --- |
| `GET /api/products/pricing-suggest` | 60 次/分钟 | 纯 SQL，成本低 |
| `POST /api/ai/copy` | 5 次/分钟 | 调模型，有真金白银成本 |

超限返回 `429 RATE_LIMITED`，错误码表里已有，不用新增。

---

## 五、验收判据

| # | 判据 | 怎么验 |
| --- | --- | --- |
| 1 | 定价有数据时给整数建议价，区间 low ≤ suggested ≤ high | 线上取 3 个类目各调一次 |
| 2 | 样本 < 5 时返回 200 且 `suggested` 为 null，不是 5xx | 临时传一个冷门类目 |
| 3 | 定价接口异常时发布页正常可用 | 停掉数据库连接测一次 |
| 4 | `text` 只有类目时返回 400 `INPUT_TOO_VAGUE` | 传「出一本书」 |
| 5 | 无 Key 时 `degraded` 为 true 且标题不为空 | 清空 `AI_API_KEY` 重启 |
| 6 | 生成内容不回写数据库 | 调完接口查 `product` 表条数不变 |
| 7 | 两个接口未登录返回 401 | 清 token 调一次 |

第 3 条和后端单测一起补，别只手工点。

---

## 六、需要谁做什么

| 人 | 事 | 截止 |
| --- | --- | --- |
| 叶浚轩 | `/api/ai/copy` 实现、提示词骨架（模板文第十五节）、降级拼装 | 12/12 |
| 赖声雄 | `/api/products/pricing-suggest` 实现、`P25/P50/P75` 聚合 SQL | 12/12 |
| 柯燕纯 | `ERROR_REGISTRY[400]` 加 `INPUT_TOO_VAGUE`、两个接口挂限频 | 12/10 |
| 廖颖欣 | 发布页接入两个接口、`api/index.ts` 补封装、`asks` 卡片 | 12/14 |
| 胡俐伶 | 建议价展示文案、追问卡片文案定稿 | 12/13 |
| 翁佳华 | 本契约维护、验收第 1–7 条逐条打勾 | 12/14 |

**廖颖欣今天就能开工**：两个接口的响应结构已定死，用 mock 数据先做界面，后端上线后只换数据源，不动组件。

---

## 七、与模板文的关系

`ui-copy-template.md` 里 0.3 列的三个待拍板项，本文一并定了：

| 模板文待定 | 本文结论 |
| --- | --- |
| 1. 生成接口放哪 | `POST /api/ai/copy`，与 `/api/ai/search` 同级。不塞 mode 参数 |
| 2. 成色做不做 | **本期不做**。仓库没有 `category_schema.py`，`Publish.vue` 也没有成色控件，为它单开一套配置会拖到 12/16 之后。模板文里带成色的例子保留为「未来形态」，但提示词不依赖它 |
| 3. 属性模板谁配 | 本期都不配。`attributes` 由前端按需传，后端不校验（现状），文案侧只把它当提示词素材 |

第 2 条是缩减，不是遗漏。发布会被人问「为什么定价不看成色」，答案就是这一条：先跑通链路，成色留到有类目 schema 之后。
