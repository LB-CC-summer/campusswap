# 限频（beta）

> 归属：柯燕纯（`server/core/*`）｜落地：2026-12-09｜契约：`docs/beta/api-pricing-copy.md` 第四节、《03》4.4 ③

## 一、做了什么

`server/core/ratelimit.py` 提供进程内滑动窗口限频，并把它做成 **FastAPI 路由依赖**，不是中间件。

为什么不是中间件：额度是按接口定的（定价 60 次/分、文案 5 次/分、检索 3 次/10 秒）。中间件只拿得到 path，得在里面维护一张 path→额度的匹配表，改一个额度要翻第二个文件；挂成依赖，额度就写在路由声明边上，评审看路由就能对上契约。

为什么不是装饰器：依赖注入能先跑 `get_current_user` 再计数。装饰器要在函数体里自己解析 `Authorization` 头，等于把鉴权抄一遍，抄错就是越权。

## 二、额度表

| 接口 | 限频器名 | 额度 | 理由 |
| --- | --- | --- | --- |
| `POST /api/ai/search` | `ai:search` | 3 次 / 10 秒 | 《03》4.4 ③ 原文；防刷模型 |
| `GET /api/products/pricing-suggest` | `pricing:suggest` | 60 次 / 分钟 | 纯 SQL，成本低 |
| `POST /api/ai/copy` | `ai:copy` | 5 次 / 分钟 | 调模型，有真金白银成本 |

计数键是登录用户 id（`user:{id}`），不是 IP：校园网大量出口 IP 相同，按 IP 会把整个宿舍楼算成一个人。未登录请求在计数之前就被 `get_current_user` 以 401 拦下，不会占额度。

## 三、挂载现状

已完成：

```python
# server/modules/agent/router.py
from core.ratelimit import rate_limit

_AI_SEARCH_LIMIT = rate_limit("ai:search", limit=3, window_seconds=10)

@router.post("/search", dependencies=[Depends(_AI_SEARCH_LIMIT)])
```

待接口合入后补（**各加一行，不改函数体**）：

```python
# server/modules/products/router.py —— 赖声雄的 pricing 路由上
@router.get("/api/products/pricing-suggest",
            dependencies=[Depends(rate_limit("pricing:suggest", 60, 60))])

# 生成文案路由（叶浚轩，/api/ai/copy）上
@router.post("/api/ai/copy",
             dependencies=[Depends(rate_limit("ai:copy", 5, 60))])
```

> 12/09 时 `pricing-suggest` 与 `/api/ai/copy` 尚未合入 develop（`pricing.py` / `condition.py` 还被误传在仓库根目录，见每日留痕），所以这两行由对应负责人合入时带上，或由柯燕纯在接口落地后的当天补。

## 四、超限响应

```json
{
  "code": 429,
  "msg": "操作太频繁，请 7 秒后再试",
  "data": null,
  "bizCode": "RATE_LIMITED",
  "traceId": "..."
}
```

响应头额外带 `Retry-After`（整数秒，向上取整）：前端拦截器与压测脚本不必解析中文文案。这是 `core/errors.py` 里给 `BizError.retry_after` 写头的唯一落点，其他错误码不受影响。

前端处理：拦到 429 按 `bizCode === "RATE_LIMITED"` 提示，按 `Retry-After` 秒数把按钮置灰倒计时，不要自动重试——自动重试会把额度一直打满。

## 五、为什么用单调钟

窗口时间用 `time.monotonic()`，不用 `time.time()`。机器对时会让 wall clock 往回跳，窗口一倒退，旧记录永远滑不出去，等于把用户永久封死。测试里通过 `now` 参数注入假时钟，不 sleep。

窗口左闭右开：正好满 `window` 秒的记录算过期。

## 六、局限与升级路径

- **单进程有效**：uvicorn 单 worker 够用；多 worker / 多实例各算各的，实际额度 = 配置额度 × 进程数。发布会是单实例，不影响演示。
- **升级**：上多实例时把 `SlidingWindowLimiter` 的 `_hits` 换成 Redis 计数（`INCR` + `EXPIRE` 或 `ZADD` 滑窗），调用方只依赖 `check(key)` 一个方法，路由侧零改动。
- **进程重启清零**：这是期望行为，不是缺陷——重启后不该继续封着用户。

## 七、验收怎么点

1. 起服务、登录取 token，连发 4 次检索：

```bash
for i in 1 2 3 4; do
  curl -s -o /tmp/r.json -w "%{http_code}\n" \
    -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
    -d '{"query":"台灯"}' http://127.0.0.1:8080/api/ai/search
done
```

预期：`200 200 200 429`，第 4 次响应里 `bizCode` 为 `RATE_LIMITED`，响应头有 `Retry-After`。

2. 等 10 秒再发一次，恢复 200。
3. 换另一个账号的 token，立即发，应为 200：证明按用户计数，不按 IP。

## 八、单元测试

`server/tests/test_ratelimit.py`，22 条，纯函数级、假时钟、毫秒跑完：

| 分组 | 条数 | 盯的错 |
| --- | --- | --- |
| 计数器 | 12 | 额度内放行、超限拒绝、窗口滑过恢复、多 key 隔离、`remaining` 不为负、`reset` 只清指定 key、非法额度参数被拒 |
| 注册表 | 4 | 同名同额度返回同一实例（重复 import 不重置计数）、同名不同额度报错 |
| 依赖 | 6 | 429 的 `bizCode`、文案秒数 ≥1、`retry_after` 元数据、自定义文案、IP 维度隔离、非法 key 类型被拒 |
