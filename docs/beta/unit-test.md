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

实测：123 条用例、7 个文件、2.68 秒跑完。不需要 MySQL，不需要模型 Key，
换任何一台装了 Python 的机器都能复现。

## 二、测了什么

| 文件 | 用例 | 被测对象 | 拦的是什么错 |
| --- | --- | --- | --- |
| `test_agent_parse.py` | 23 | `_extract_price`、`parse_query` | 价格六种写法抽错、价格数字混进关键词、噪音词没剔干净 |
| `test_agent_filter.py` | 14 | `escape_like`、`_base_where` | LIKE 通配符未转义、下架商品被带进结果、用字符串拼 SQL |
| `test_agent_merge.py` | 18 | `merge_conditions`、`build_cards`、`_json_safe` | 多轮「不提就沿用」被覆盖成空、missingFields 越界、Decimal 序列化失败 |
| `test_llm_validate.py` | 20 | `_extract_json`、`_validate` | 模型带 markdown 围栏、编造校区 id、给反价格区间、输出夹带 SQL |
| `test_privacy.py` | 15 | `contains_contact` | 手机号/微信/QQ 漏判（会公开到列表页），或误判（正常商品发不出去） |
| `test_product_schema.py` | 24 | `_to_price`、`ListingDraftIn` | 价格类型不统一、负数与三位小数、非法状态、图片超 9 张 |
| `test_security.py` | 9 | `hash_password`、`verify_password`、`create_token` | 明文落库、错误口令通过、伪造签名与过期令牌被放行 |

合计 **123 条**，全部是纯函数级，无数据库、无网络、无模型调用。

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

## 四、没测的部分（不当作已完成）

- **数据库相关**：`search_products` 的 SQL 拼装结果、分页与排序，需要真库，留给冒烟与压测覆盖。
- **路由层**：`router.py` 里只有参数校验与组装，异常分支靠 10 条冒烟兜。
- **前端**：仍无自动化测试，靠 `vue-tsc` 类型检查与 11 页走查清单。
- **模型真实输出**：单测只覆盖「模型输出不合法时怎么办」，模型本身抽得准不准由
  `docs/alpha/agent-search-test.md` 的四类手工抽测负责。

## 五、截图清单（交给博客用）

1. 终端执行 `python -m pytest` 的完整输出，含 `123 passed` 那一行。
2. 上面的变异验证输出（`2 failed, 121 passed`）。
3. GitHub Actions 里「单元测试」这一步变绿的记录。

三张图放在博客「自动化单元测试」一节，按顺序对应：规模、有效性、接入门禁。
