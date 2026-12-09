# 鉴权收口（beta）

> 归属：柯燕纯（`server/core/security.py`、`server/modules/auth/*`）｜落地：2026-12-09

## 一、收了三处

| # | alpha 的写法 | 问题 | beta 的写法 |
| --- | --- | --- | --- |
| 1 | `jwt.decode(...)` 不要求 `exp` | 有人伪造一个不带 `exp` 的令牌，jose 就不校验过期，等于发了一张永不过期的通行证 | `options={"require_exp": True}`，缺 `exp` 直接 401 |
| 2 | 账号 `status != "active"` 返回 401 `UNAUTHORIZED` | 前端拦截器把 401 当「没登录」直接踢回登录页，用户看不到「账号已被禁用」 | 改为 403 `ACCOUNT_DISABLED`，文案「账号已禁用，请联系管理员」，与《03》2.3 错误码表一致 |
| 3 | `startswith("Bearer ")` 取令牌 | 大小写敏感（`bearer xxx` 被拒）、`BearerXXX` 无空格也被当合法 | 拆两段、scheme 忽略大小写、令牌段必须非空 |

另外两处顺手补的：

4. `sub` 缺失、非数字、非正数、布尔值，统一判令牌非法（原实现靠 `int()` 抛异常兜，`True` 会被转成 `1`）。
5. 角色以数据库为准，不信令牌里的 `role`：令牌签发后被降权，旧令牌里的 `admin` 不能继续用。

令牌格式与登录契约**没有变**：`sub`（用户 id 字符串）+ `role` + `exp`，有效期仍取 `jwt_expire_minutes`（720 分钟）。老令牌照常可用。

## 二、新增的两个依赖

```python
# 角色门禁：角色取库内值，不看令牌
@router.get("/api/admin/users", dependencies=[Depends(require_roles("admin", "super_admin"))])

# 公开接口的「有令牌就带身份」：令牌坏了按匿名处理，不抛错
def product_detail(current: User | None = Depends(get_optional_user)): ...
```

`get_optional_user` 原来在 `modules/products/router.py` 里有一份私有实现（`get_optional_user`，解析时也不要求 `exp`）。商品域下次改动时建议换成 `core.security.get_optional_user`，只留一份；本轮不动别人的文件。

## 三、错误码变化对前端的影响

| 场景 | alpha 返回 | beta 返回 | 前端要做的 |
| --- | --- | --- | --- |
| 未带令牌 / 令牌伪造 | 401 `UNAUTHORIZED` | 401 `UNAUTHORIZED`（不变） | 拦截器跳登录页 |
| 令牌过期 | 401 | 401 `UNAUTHORIZED`，`msg` 为「登录已过期，请重新登录」 | 同上，可按 `msg` 区分提示 |
| 令牌有效但账号被禁用 | 401 | **403 `ACCOUNT_DISABLED`** | 不要按 403 一律提示「无权限」，要按 `bizCode` 弹「账号已禁用」 |
| 角色不足（后台接口） | 无 | 403 `NO_PERMISSION` | 按钮按角色隐藏，后端仍是最终判定 |

这一条要同步给廖颖欣：拦截器里 403 的分支目前只认 `NO_PERMISSION` 语义，`ACCOUNT_DISABLED` 要单独一句提示。

## 四、改了哪些文件

| 文件 | 改动 |
| --- | --- |
| `server/core/security.py` | 新增 `decode_token` / `user_id_from_payload` / `_read_bearer` / `get_optional_user` / `require_roles`；`get_current_user` 三处收口 |
| `server/core/response.py` | `BizError` 增加可选 `retry_after`（429 写 `Retry-After` 头用） |
| `server/core/errors.py` | 429 响应写 `Retry-After`；登记 `INPUT_TOO_VAGUE`（400）、`NOT_FOUND`（404）、`INVALID_STATE`（409） |
| `server/modules/agent/router.py` | 检索挂限频依赖（一行 + 一个 import） |
| `server/tests/test_security.py` | 9 条 → 35 条 |
| `server/tests/test_ratelimit.py` | 新增 22 条 |
| `server/tests/test_error_registry.py` | 新增 10 条 |

## 五、测试口径

`test_security.py` 35 条按七组：

| 组 | 条数 | 盯的错 |
| --- | --- | --- |
| 口令 | 6 | 明文落库、成本因子被调低、同口令同盐、错误口令通过、空口令通过 |
| 签发 | 5 | 载荷字段跑偏（塞进邮箱/密码）、有效期不按配置、覆盖参数失效 |
| 解析 | 8 | 伪造签名、过期、缺 `exp`、换算法、改载荷、乱码串 |
| 载荷取 id | 4 | `sub` 缺失、非数字、负数 |
| 入站校验 | 7 | 缺头、错 scheme、无空格、小写 scheme、删号、禁用账号的 403、按库内角色 |
| 可选身份 | 2 | 匿名与坏令牌误抛 401 |
| 角色门禁 | 3 | 多角色列表中第二项失效 |

跑法：

```bash
cd server
.venv/Scripts/python.exe -m pytest -q
```

12/09 实测：**181 条全绿，8.76 秒**（本机 Python 3.12、无 MySQL、无模型 Key）。其中认证与入参相关 35 条，限频 22 条，错误码 10 条。

## 六、验收怎么点

1. 用旧令牌请求 `GET /api/users/me`，应 200（令牌格式未变）。
2. 把令牌最后一段改一个字符，应 401 `UNAUTHORIZED`。
3. 手签一个不带 `exp` 的令牌（用 `jose.jwt.encode({"sub": "1", "role": "user"}, secret)`），应 401——这是 alpha 的洞，收口后必被拒。
4. 把种子账号 `status` 改成 `disabled`，再用它的令牌请求 `/api/users/me`，应 **403 `ACCOUNT_DISABLED`**。
5. 恢复 `status='active'` 再请求，应 200。
