# 后端自动化单元测试说明

> beta 新增。alpha 阶段明确不引入 pytest（见 alpha 博客「未采用 pytest 的原因」），
> 代价是「改一处不知道影响哪几条」。beta 按作业要求补上这一层，先测纯函数，再谈覆盖率。

## 一、跑法与门槛

```bash
cd server
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt -r requirements-dev.txt
.venv/Scripts/python.exe -m pytest
```

CI 已接入（`.github/workflows/ci.yml` 的「单元测试」一步），推 develop 自动跑，
排在起 MySQL 之前——**先证明逻辑对，再证明装配对**。

实测（CI `ffcf3d3`，2026-12-19）：**346 条用例、15 个文件，4.05 秒跑完**（`346 passed, 5 warnings in 4.05s`；5 条 warning 均为第三方库提示：1 条 starlette TestClient / anyio 弃用，4 条 pydantic 字段 alias 写法提示，与用例断言无关）。12/15 PR #16 合入时为 271 条 / 4.55 秒，其后 PR #22 合入运维脚本用例 25 条，PR #26 合入卖家下架接口用例 30 条；PR #32 合入 S-1/S-2 我的发布/收藏口径收窄用例 13 条（`test_mine_favorites_scope.py`），至 346 条 / 15 个文件；CI 条数门禁实测通过 346。
PR #16 合入前 develop 为 210 条 / 12 个文件（柯燕纯本机 7.67 秒）。不需要 MySQL，不需要模型 Key，
换任何一台装了 Python 的机器都能复现。

## 二、测了什么

| 文件 | 被测对象 | 拦的是什么错 |
| --- | --- | --- |
| `test_agent_parse.py` | `_extract_price`、`parse_query` | 价格六种写法抽错、价格数字混进关键词、噪音词没剔干净 |
| `test_agent_filter.py` | `escape_like`、`_base_where` | LIKE 通配符未转义、下架商品被带进结果、用字符串拼 SQL |
| `test_agent_merge.py` | `merge_conditions`、`build_cards`、`_json_safe` | 多轮「不提就沿用」被覆盖成空、missingFields 越界、Decimal 序列化失败 |
| `test_llm_validate.py` | `_extract_json`、`_validate` | 模型带 markdown 围栏、编造校区 id、给反价格区间、输出夹带 SQL |
| `test_privacy.py` | `contains_contact` | 手机号/微信/QQ 漏判（会公开到列表页），或误判（正常商品发不出去） |
| `test_product_schema.py` | `_to_price`、`ListingDraftIn` | 价格类型不统一、负数与三位小数、非法状态、图片超 9 张 |
| `test_security.py` | `hash_password`、`verify_password`、`create_token`、鉴权收口 | 明文落库、错误口令通过、伪造签名；缺 `exp`、禁用账号返 401、`Bearer` 大小写误判 |
| `test_condition.py` | 六档枚举、别名归一、三键兼容 | 「95新」「9.5成新」没归到六档；旧键 `成色` 读不到 |
| `test_pricing.py` | `percentile`、`summarize`、`choose_comparable` | 用均值代替中位数、区间颠倒、0/负价混进样本、降级链标志缺失 |
| `test_error_registry.py` | `ERROR_REGISTRY`、429/403 外壳 | 错误的业务码没登记（落成 500）、429 没带 `Retry-After` |
| `test_ratelimit.py` | 滑动窗口、计数键、429 依赖 | 窗口不滑动、跨键串额度、`Remaining` 变负、同名不同额度 |
| `test_agent_copy.py` | 文案入参、`prefill.condition`、模板降级、模型输出校验 | 表单已选成色被 `prefill` 覆盖、原文成色回填非法档位、模型编造成色或履约、禁售与联系方式未拦、模型不可用时不降级 |
| `test_tools_ops.py` | 运维脚本（条数门禁、巡检、压测参数） | 门禁算错条数、巡检假 PASS、脚本参数越界 |
| `test_product_remove.py` | 卖家下架 `on_sale → removed`：schema、路由与列表/详情/我的三处口径（PR #26，30 条；PR #32 按 S-1 更新其中 1 条断言，条数不变；SQLite 内存库跑真实路由与 SQL） | 非卖家越权下架、`removed` 终态回滚或改售出、重复下架、并发抢先改状态、带图片/改字段 payload 绕过 |
| `test_mine_favorites_scope.py` | S-1 我的发布只回 `draft`/`on_sale`、`reserved`/`sold`/`removed` 传 status 返 400；S-2 收藏列表只展示 `on_sale`/`reserved`，`sold`/`removed`/`draft` 被过滤但 favorite 行保留、`total` 按过滤后计（PR #32，13 条） | 已预订/已售出/已下架冒进「我的发布」、下架商品仍挂在「我的收藏」、过滤时顺手删了收藏记录、`total` 没跟着过滤 |

合计 **346 条**（在 333 条基础上，PR #32 新增 `test_mine_favorites_scope.py` 13 条；其中 `test_agent_copy.py` 61 条、PR #22 的运维脚本 25 条、PR #26 的下架接口 30 条；`test_agent_copy.py` 含 25 个函数参数化展开），
全部不依赖数据库、不连网络、不调真实模型（`test_ratelimit` 用假时钟与假请求，文案部分用 monkeypatch 替掉模型调用）。

## 三、用例不是凑数的：一次变异验证

写完把 `_base_where` 的硬过滤从 `p.status = 'on_sale'` 故意改成 `p.status != 'on_sale'`，
再跑一遍：

```
FAILED tests/test_agent_filter.py::test_base_where_always_filters_on_sale
FAILED tests/test_agent_filter.py::test_base_where_keeps_on_sale_even_when_other_conditions_present
2 failed, 121 passed in 2.84s
```

改回来即恢复全绿。这一步的意义是：**用例确实盯着「只查在售」这条线**，
不是写一排恒真的断言。硬过滤是检索的唯一安全边界，它被绕过时，模型抽错条件就能把下架商品带出来。

**第二次变异（12/15，柯燕纯）**：把限频判断的 `>=` 故意改成 `>`，再跑：

```
12 failed, 198 passed, 1 warning in 3.89s
```

12 条全在 `test_ratelimit.py`。说相同一件事：这批用例能抓住「边界差一」的错误。`1 warning` 是 starlette TestClient 的弃用提示，与用例无关。

## 四、没测的部分（不当作已完成）

- **数据库相关**：`search_products` 的 SQL 拼装结果、分页与排序，需要真库，留给冒烟与压测覆盖。
- **路由层**：`router.py` 里只有参数校验与组装，异常分支靠 10 条冒烟兜。
- **前端**：仍无自动化测试，靠 `vue-tsc` 类型检查与 11 页走查清单。
- **模型真实输出**：单测只覆盖「模型输出不合法时怎么办」，模型本身抽得准不准由
  `docs/alpha/agent-search-test.md` 的四类手工抽测负责。

## 五、截图清单（含已入库）

| 图 | 文件 | 内容 |
| --- | --- | --- |
| 图 1 | `docs/beta/img/test-01-pytest-346.png` | 全绿：`346 passed, 5 warnings in 7.18s`（12/19 21:36 本机 Windows 实跑，develop `ffcf3d3`；同一提交 CI Linux 为 `346 passed, 5 warnings in 4.05s`；原始输出见 `test-01-pytest-346.log`） |
| 图 2 | `docs/beta/img/test-02-mutation-12-failed.png` | 变异：`12 failed, 198 passed in 3.89s` |
| 图 3 | `docs/beta/img/test-03-ratelimit-429.png` | 限频连发 62 次：60×200，第 61、62 次 429 |

另有 GitHub Actions「单元测试」一步变绿的记录待截（CI 侧动态截图，本机截不了）。已知结果：run `49585918206`（`c411afc`）后端 17 步全绿，日志为 `271 passed, 1 warning in 4.55s`。
