# 定价与文案 · 接口契约（12/09 冻结）

> 状态：**已冻结**。此后字段增删须在群内同步，并同时通知廖颖欣（前端）与叶浚轩（提示词）。
> 上游：`docs/beta/ui-copy-template.md`（胡俐伶，文案模板与拦截规则）。两份冲突时**以本文为准**，模板文改，契约不动。
> 落点：`server/modules/products/router.py`（定价）、`server/modules/agent/router.py`（文案）。
> 修订：**15:20 成色纳入本期**（原定不做，PM 决策推翻）。新增 `condition` 入参与六档枚举（2.2.1）、定价三级降级链（2.4）、文案第 5 个追问项 `condition`。不改这两条的人可以只读本节和对应小节。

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
| `condition` | 否 | 成色，取 2.2.1 的六档中文值。不传或传空就按全部成色算 |

用 GET 不用 POST：纯查询、无副作用、可缓存，省掉一个请求体校验。

`condition` 传了非法值（不在六档、也不在别名表里）按 `400 INVALID_PARAM` 处理，不静默忽略——静默会让前端以为按成色算了，实际没算。

### 2.2 样本池口径

这一段答辩会被追问，先写死：

| 项 | 口径 |
| --- | --- |
| 状态 | `status IN ('on_sale', 'sold')`。**含在售与已售**，`reserved` / `removed` / `draft` 排除 |
| 类目 | `category_id = ?` 精确匹配，不做跨类目 |
| 校区 | `campus_id = ?`；样本不足时退回全校区，见 2.4 |
| 成色 | 传了 `condition` 就按 2.2.1 的三键兼容表达式匹配；样本不足退回全部成色，见 2.4 |
| 价格 | `price > 0`，排除异常值 |
| 时间 | **不限时间**。beta 期间数据量小，限 30 天会把样本砍到个位数 |

**取中位数，不取平均值。** 二手价分布长尾，一件 5000 的笔记本能把均价拉到荒唐的位置。P25 与 P75 作区间，不用 min/max——极值对用户没有参考价值，只会让建议看起来不靠谱。

### 2.2.1 成色六档

存进 `product.attributes.condition`，字符串，中文值。**只认这六个，不接受自由填写**，否则聚合时同义词会散成十几组，等于没分。

| 值 | 别名（入参时归一） |
| --- | --- |
| `全新` | 全新未拆、未拆封、10 成新、全新未使用 |
| `几乎全新` | 95 新、9.5 成新、只用过几次 |
| `九成新` | 9 成新、90 新 |
| `八成新` | 8 成新、80 新 |
| `七成新` | 7 成新、70 新 |
| `有使用痕迹` | 6 成新、六成新及以下、有划痕、磨损 |

归一函数放 `server/modules/products/condition.py`，定价、文案、发布三处共用一份，不允许各写各的。`95新` 与 `9.5成新` 归到同一档，是因为校园二手交易里这两个说法指的是同一件事，分成两档只会让样本对半劈。

`attributes` 后端目前不校验键，成色也一样——由前端下拉框限制取值，后端只在定价入参处做归一。**不新开 `category_schema.py`**：成色对九个类目语义一致，为它开一套类目配置，成本远大于收益，这一点与模板文 0.3 第 2 条的设想不同，以本文为准。

### 2.2.2 存量数据的键不一致，读的时候必须兼容

这一条是查种子文件时发现的，不改会直接导致功能「做了但没效果」。

| 位置 | 实际用的键 |
| --- | --- |
| `db/seed.sql` 第 1001 条（AOC 显示器） | `"condition": "九成新"`，**英文键** |
| 模板文 2.8 的示例 | `"attributes": {"成色": "八成新"}`，**中文键** |
| 详情接口 `_missing_fields` | 三种都认：`成色` / `condition` / `condition_description` |

**写入统一用 `condition`**，与种子数据、与详情接口已有的判断保持一致。**读取兼容三种**，SQL 一律写成：

```sql
COALESCE(
  JSON_UNQUOTE(JSON_EXTRACT(attributes, '$."成色"')),
  JSON_UNQUOTE(JSON_EXTRACT(attributes, '$.condition')),
  JSON_UNQUOTE(JSON_EXTRACT(attributes, '$.condition_description'))
)
```

所以文案接口的入参也改成 `{"condition": "八成新"}`，不再用中文键。前端按 `condition` 传，别照模板文示例写 `成色`——那样后端读不到，用户选了成色等于没选。

### 2.2.3 存量数据要回填，否则演示不出来

种子 22 条商品里只有 1001 一条带成色，其余为空；线上数据同样。不回填的后果很具体：成色维度永远 0 条样本，定价每次都落到降级链第 2 级，发布会现场想演「按成色出价」根本演不出来。

| 谁 | 做什么 | 截止 |
| --- | --- | --- |
| 赖声雄 | 给 `db/seed.sql` 的 22 条补成色，按类目给合理值（教材多八成新、数码多九成新、生活用品七成新） | 12/10 |
| 翁佳华 | 线上已有商品按标题人工判断回填一次，一条 UPDATE 搞定 | 12/11 |

验收时先跑一句：

```sql
SELECT COUNT(*) AS total,
       COUNT(JSON_UNQUOTE(JSON_EXTRACT(attributes, '$.condition'))) AS with_condition
FROM product WHERE status IN ('on_sale', 'sold');
```

`with_condition` 要接近 `total`。差得多就说明回填没做完，演示会退化成「各成色合并统计」。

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
    "condition": "八成新",
    "conditionFallback": false,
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
| `condition` | string 或 null | 实际参与计算的成色。未传 `condition` 时为 null |
| `conditionFallback` | bool | `true` 表示成色维度样本不够，退回了全部成色。前端要说清 |
| `comparable` | array | 最多 3 条参照，按价格接近 `suggested` 排序。前端展示为「同类在售」 |
| `reason` | string | 仅在 `suggested` 为 `null` 时出现，取值见 2.4 |

### 2.4 样本不足与降级链

**不报错，返回 200 + `suggested: null`。** 定价失败不该让用户看到红字。

按顺序往下退，退到够用就停：

| 顺序 | 样本池 | 最少条数 | 命中后返回 |
| --- | --- | --- | --- |
| 1 | 类目 + 校区 + 成色 | 3 | `scope=campus`，`conditionFallback=false` |
| 2 | 类目 + 校区（全部成色） | 5 | `scope=campus`，`conditionFallback=true` |
| 3 | 类目（全校区、全部成色） | 5 | `scope=global`，`conditionFallback=true` |
| 4 | 都不够 | — | `suggested=null`，`reason=SAMPLE_TOO_SMALL` |

两个阈值不一样是有原因的：成色维度只取 3 条，因为三元交叉后样本本来就碎，卡 5 条会让绝大多数类目直接掉到第 2 级，成色这个维度等于白加；校区维度卡 5 条，是因为 3 条的中位数太容易被动。

**这两个数是经验值，不是统计结论。** 答辩如果被问「为什么是 5」，如实回答：数据量不够做阈值标定，先取一个能跑通又能挡住极端情况的值，真实流量上来后应该按样本方差重新定。

| 情况 | scope | reason |
| --- | --- | --- |
| 查询异常（SQL 执行失败） | `campus` | `UNAVAILABLE` |

`UNAVAILABLE` 要写日志，不要静默吞掉。发布会当天如果有人发现建议价一直不出，日志是唯一线索。

### 2.5 前端行为（廖颖欣）

- `suggested` 非空：在价格输入框下方显示「同类成交价约 ¥300（240–380，12 条样本）」，附一个「用这个价」的小按钮，点了才填进去。**不自动填**——自动填会覆盖用户已经输入的数字。
- `suggested` 为 null：整块不显示。不显示「暂无数据」，那是无意义的信息。
- `scope == "global"`：文案改成「参考全校同类」，把范围说清楚，别让用户以为按本校区算的。
- `conditionFallback == true` 且传了成色：加一句「同类各成色合并统计」，别让用户以为这是八成新的专属价。
- **成色下拉变化要重新请求**，不要沿用上一个成色的结果。切换后到响应回来之前，先把建议价隐藏——旧价格挂在新的成色下面，比不显示更误导。

### 2.6 不做的事（本期）

- 按型号关键词加权（「iPad 9」与「iPad 6」不该同价）。需要标题分词与型号库，beta 不做。
- 成色的连续折价曲线。现在只按六档分层统计，没有「每降一档折几个点」的回归。样本量不够拟合，硬写系数等于编数据。
- 卖家信用加权。没有历史成交率数据。

这几条写进博客的「未来改进方向」，发布会可以讲，但别承诺本期有。

---

## 三、文案接口

### 3.1 请求

```json
POST /api/ai/copy
{
  "text": "毕业出台灯25块，东风路校区，仅面交",
  "categoryId": 3,
  "campusId": 2,
  "attributes": {"condition": "八成新"}
}
```

| 字段 | 必填 | 说明 |
| --- | --- | --- |
| `text` | 是 | 用户原话，1–200 字，前后去空白 |
| `categoryId` | 是 | 二级类目 id |
| `campusId` | 否 | 已选校区。**新增字段**，模板文 2.8 没有，用于 `prefill` 兜底 |
| `attributes` | 否 | 表单已有的属性，直接进提示词，不回显成追问。`attributes.condition` 必须是 2.2.1 的六档之一，传别名由后端归一（键名用 `condition`，见 2.2.2） |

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
| `asks` | 要追问的项，取值 `condition` / `model` / `usage` / `defect` / `accessory`，最多 3 个，按序渲染。成色缺失时 `condition` 排第一 |
| `degraded` | `true` 表示走的模板兜底，不是模型输出。前端提示「已生成简版，可手动补充」 |

`condition` 是本轮新增的第 5 个追问项。`attributes` 里没带成色时必须追，因为标题公式含成色，缺了它生成的标题就是残的（见模板文第五节）。追问回来的值落进 `attributes.condition`，再调一次本接口重生成。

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
| 8 | 传 `condition=九成新` 时响应回显该成色，样本不足时 `conditionFallback` 为 true | 分别传冷门与热门类目各一次 |
| 9 | 别名归一：传 `95新` 与 `9.5成新` 命中同一个成色分组 | 看两条响应里的 `condition` 是否都为 `几乎全新` |

第 3 条和第 9 条和后端单测一起补，别只手工点。归一函数是纯函数，最好写进 `server/tests/`，`95新`/`9 成新`/`九成新` 这几种写法各一条用例。

---

## 六、需要谁做什么

| 人 | 事 | 截止 |
| --- | --- | --- |
| 赖声雄 | 定价接口实现、`P25/P50/P75` 聚合 SQL、**新建 `server/modules/products/condition.py`（六档枚举与别名归一）**、**给 `db/seed.sql` 22 条补成色** | 12/12（seed 12/10） |
| 叶浚轩 | `/api/ai/copy` 实现、提示词骨架（模板文第十五节）、降级拼装、`condition` 追问项 | 12/12 |
| 柯燕纯 | `ERROR_REGISTRY[400]` 加 `INPUT_TOO_VAGUE`、两个接口挂限频 | 12/10 |
| 廖颖欣 | 发布页接入两个接口、**成色下拉框（六档，必填提示但不拦截）**、`api/index.ts` 补封装、`asks` 卡片支持 5 个项 | 12/14 |
| 胡俐伶 | 建议价展示文案、追问卡片文案、**成色六档的界面用词与缺失提示** | 12/13 |
| 翁佳华 | 本契约维护、验收第 1–9 条逐条打勾 | 12/14 |

**成色下拉不设成必填**，缺了只提示不断提交。理由：加必填会挡住已经填完其他字段的用户，而 `_missing_fields` 已经把它算作缺失项，详情页会催。堵在发布那一步比催一次更让人烦。

**廖颖欣今天就能开工**：两个接口的响应结构已定死，用 mock 数据先做界面，后端上线后只换数据源，不动组件。

---

## 七、与模板文的关系

`ui-copy-template.md` 里 0.3 列的三个待拍板项，本文一并定了：

| 模板文待定 | 本文结论 |
| --- | --- |
| 1. 生成接口放哪 | `POST /api/ai/copy`，与 `/api/ai/search` 同级。不塞 mode 参数 |
| 2. 成色做不做 | **做**。改走全局六档枚举（2.2.1），不开 `category_schema.py`：成色对九个类目语义一致，为它开一套类目配置成本大于收益。发布页补一个下拉，定价按成色分层统计，文案把成色写进标题 |
| 3. 属性模板谁配 | 本期都不配。`attributes` 由前端按需传，后端不校验（现状），文案侧只把它当提示词素材 |

第 2 条与模板文的设想有一处不同：模板文想在 `category_schema.py` 里给类目挂成色键，本文改成全局六档、不做类目级配置。两者的共同点是都要一个成色控件与一套归一函数，区别只是配置放哪里。**选全局六档的理由**：九个类目的成色语义没有实质差异，教材与数码都认「九成新」，按类目分开配只会产生九份几乎相同的表。

成色进入本期后，定价与文案的联动是：用户在发布页选了成色 → 定价按同成色出价 → 文案把它写进标题。三处共用 `condition.py` 的归一函数，别各写一份。
