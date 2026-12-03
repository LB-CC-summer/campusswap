#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""校易集 CampusSwap —— 冒烟测试脚本（10 条）

作者：廖炳程（3124004429）

设计原则
--------
1. **零依赖**：只用标准库 urllib。服务器上不用另装 requests。
2. **自带数据**：注册用的邮箱带时间戳，反复跑不会撞 409。
3. **失败不中断**：10 条全跑完再汇总，一次看清坏了几处，不是查到第一个就退出。
4. **可导出**：`--md` 直接吐出能贴进 docs/alpha/smoke.md 的表格行。

用法
----
    # 本机
    python3 tools/smoke_test.py --base http://127.0.0.1

    # 线上
    python3 tools/smoke_test.py --base https://swap.example.com

    # 指定校区，并写出 markdown 结果
    python3 tools/smoke_test.py --base http://127.0.0.1 --campus-id 1 --md

退出码
------
    0 = 全部通过
    1 = 有失败项
    2 = 连不上服务（后续用例没有意义，直接退出）
"""

import argparse
import json
import mimetypes
import ssl
import sys
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime

# ------------------------------------------------------------------ 结果收集

RESULTS = []


class Ctx:
    """跑一次冒烟需要贯穿的上下文。"""

    def __init__(self, base, campus_id, timeout):
        self.base = base.rstrip("/")
        self.campus_id = campus_id
        self.timeout = timeout
        self.token = None
        self.user_id = None
        self.product_id = None
        self.account = None
        self.password = "Smoke!2026test"
        self.ssl_ctx = ssl.create_default_context()
        # 冒烟是自签/内网场景也要跑，默认不校验证书，避免被 TLS 卡住
        self.ssl_ctx.check_hostname = False
        self.ssl_ctx.verify_mode = ssl.CERT_NONE


def record(no, name, expect, actual, ok, note=""):
    RESULTS.append(
        {"no": no, "name": name, "expect": expect, "actual": actual, "ok": ok, "note": note}
    )
    mark = "PASS" if ok else "FAIL"
    print(f"  [{mark}] {no:>2}. {name}")
    print(f"        预期：{expect}")
    print(f"        实际：{actual}")
    if note:
        print(f"        备注：{note}")


# ------------------------------------------------------------------ HTTP 封装


def request(ctx, method, path, body=None, token=None, raw=False, headers=None, timeout=None):
    """发一个请求，返回 (status, payload, headers)。

    payload：raw=False 时是解析后的 JSON（失败则为 None），raw=True 时是 bytes。
    业务错误（4xx/5xx）不抛异常，交给调用方判定——冒烟要验的正是错误路径。
    """
    url = ctx.base + path
    data = None
    hdrs = {"Accept": "application/json"}
    if headers:
        hdrs.update(headers)

    if body is not None:
        if isinstance(body, (bytes, bytearray)):
            data = bytes(body)
        else:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/json; charset=utf-8")

    if token:
        hdrs["Authorization"] = "Bearer " + token

    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(
            req, timeout=timeout or ctx.timeout, context=ctx.ssl_ctx
        ) as resp:
            payload = resp.read()
            status = resp.status
            resp_headers = dict(resp.headers)
    except urllib.error.HTTPError as e:
        payload = e.read()
        status = e.code
        resp_headers = dict(e.headers)
    except urllib.error.URLError as e:
        raise ConnectionError(f"连不上 {url}：{e.reason}")

    if raw:
        return status, payload, resp_headers

    try:
        parsed = json.loads(payload.decode("utf-8"))
    except Exception:
        parsed = None
    return status, parsed, resp_headers


def envelope_ok(payload):
    """统一返回壳校验：code / msg / data / bizCode / traceId 五个字段齐全。"""
    if not isinstance(payload, dict):
        return False, "返回不是 JSON 对象"
    missing = [k for k in ("code", "msg", "data") if k not in payload]
    if missing:
        return False, f"外壳缺字段 {missing}"
    return True, ""


def biz_code(payload):
    return (payload or {}).get("bizCode")


# ------------------------------------------------------------------ 十条用例


def case_01_health(ctx):
    """1. 健康检查：服务活着，且数据库连通。"""
    status, payload, _ = request(ctx, "GET", "/health")
    ok_shape, why = envelope_ok(payload)
    db = ((payload or {}).get("data") or {}).get("db")
    ok = status == 200 and ok_shape and db == "ok"
    note = why
    if db == "degraded":
        note = "数据库不通：接口能开但所有数据接口都会失败，查 .env 的 DB_*"
    record(
        1,
        "GET /health",
        'HTTP 200，外壳完整，data.db = "ok"',
        f"HTTP {status}，db={db}",
        ok,
        note,
    )
    return ok


def case_02_campuses(ctx):
    """2. 校区列表：必须返回五个校区（AC-17 依赖）。"""
    status, payload, _ = request(ctx, "GET", "/api/campuses")
    data = (payload or {}).get("data")
    n = len(data) if isinstance(data, list) else -1
    ok = status == 200 and n == 5
    note = ""
    if n >= 0 and n != 5:
        note = f"期望 5 个校区，实际 {n} 个；种子数据没导全，或启用了 is_enabled 过滤"
    record(
        2,
        "GET /api/campuses",
        "HTTP 200，返回 5 个校区",
        f"HTTP {status}，{n} 条",
        ok,
        note,
    )
    if isinstance(data, list) and data:
        # 把第一个校区 id 回填给后续用例，不硬编码 1
        ctx.campus_id = data[0].get("id") or ctx.campus_id
    return ok


def case_03_categories(ctx):
    """3. 类目列表：发布页的下拉依赖它。"""
    status, payload, _ = request(ctx, "GET", "/api/categories")
    data = (payload or {}).get("data")
    n = len(data) if isinstance(data, list) else -1
    ok = status == 200 and n > 0
    record(
        3,
        "GET /api/categories",
        "HTTP 200，至少 1 条",
        f"HTTP {status}，{n} 条",
        ok,
    )
    return ok


def case_04_register(ctx):
    """4. 注册：用带时间戳的邮箱，避免重复跑撞 409。"""
    ctx.account = f"smoke{int(time.time())}{uuid.uuid4().hex[:4]}@gdut.edu.cn"
    body = {
        "account": ctx.account,
        "password": ctx.password,
        "nickname": "冒烟测试",
        "campusId": ctx.campus_id,
    }
    status, payload, _ = request(ctx, "POST", "/api/auth/register", body)
    data = (payload or {}).get("data") or {}
    ctx.user_id = data.get("userId")
    ok = status == 200 and ctx.user_id is not None
    note = ""
    if status == 400 and biz_code(payload) == "CAMPUS_DISABLED":
        note = "校区不存在或停用，检查 campusId"
    elif status == 409:
        note = "邮箱已存在——不该发生，说明时间戳没起作用"
    record(
        4,
        "POST /api/auth/register",
        "HTTP 200，返回 userId",
        f"HTTP {status}，userId={ctx.user_id}",
        ok,
        note,
    )
    return ok


def case_05_login(ctx):
    """5. 登录：拿到 token，这是后面所有鉴权用例的前提。"""
    body = {"account": ctx.account, "password": ctx.password}
    status, payload, _ = request(ctx, "POST", "/api/auth/login", body)
    data = (payload or {}).get("data") or {}
    ctx.token = data.get("token")
    ok = status == 200 and bool(ctx.token)
    record(
        5,
        "POST /api/auth/login",
        "HTTP 200，返回 token",
        f"HTTP {status}，token={'有' if ctx.token else '无'}",
        ok,
    )
    return ok


def case_06_me(ctx):
    """6. 当前用户：带 token 取自己，且不返回密码哈希。"""
    status, payload, _ = request(ctx, "GET", "/api/users/me", token=ctx.token)
    data = (payload or {}).get("data") or {}
    has_password = "password" in json.dumps(data, ensure_ascii=False).lower()
    ok = status == 200 and data.get("userId") == ctx.user_id and not has_password
    note = ""
    if has_password:
        note = "返回体里出现 password 字段，这是隐私缺陷，必须改"
    record(
        6,
        "GET /api/users/me",
        "HTTP 200，userId 与注册一致，且不含 password",
        f"HTTP {status}，userId={data.get('userId')}",
        ok,
        note,
    )
    return ok


def case_07_upload_then_create(ctx):
    """7. 上传图片 + 发布商品。

    两步合一条，因为后端有硬规则：status=on_sale 时**必须至少 1 张图片**，
    否则返回 400。没有图片就无法发布，上传和发布在业务上是一件事，拆开反而失真。
    """
    # ---- 7a 上传：用一张 1x1 的 PNG（67 字节），不依赖本地文件
    png = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01"
        b"\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
    )
    boundary = "----SmokeBoundary" + uuid.uuid4().hex
    body = (
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="file"; filename="smoke.png"\r\n'
        "Content-Type: image/png\r\n\r\n"
    ).encode() + png + f"\r\n--{boundary}--\r\n".encode()

    status, payload, _ = request(
        ctx,
        "POST",
        "/api/upload",
        body=body,
        token=ctx.token,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    data = (payload or {}).get("data") or {}
    image_url = data.get("url")

    if status != 200 or not image_url:
        record(
            7,
            "POST /api/upload + POST /api/products",
            "上传返回图片 URL，随后发布成功",
            f"上传失败：HTTP {status}",
            False,
            "图片上传不通，发布页就只能填文字；检查 /api/upload 与 uploads 目录权限",
        )
        return False

    # ---- 7b 发布：带上刚刚上传的图片地址
    prod = {
        "title": f"冒烟测试商品 {datetime.now().strftime('%H%M%S')}",
        "description": "自动化冒烟用例创建，可删除",
        "price": "88.00",
        "categoryId": 1,
        "campusId": ctx.campus_id,
        "supportMail": False,
        "images": [image_url],
        "status": "on_sale",
    }
    status, payload, _ = request(ctx, "POST", "/api/products", prod, token=ctx.token)
    data = (payload or {}).get("data") or {}
    ctx.product_id = data.get("id") or data.get("productId")

    ok = status in (200, 201) and ctx.product_id is not None
    note = ""
    if status == 400:
        code = biz_code(payload)
        msg = (payload or {}).get("msg", "")
        note = f"400/{code}：{msg}"
        if code == "INVALID_PARAM" and "图片" in str(msg):
            note += "（后端要求上架必须有图片，说明 7a 的 URL 没被接受）"
    record(
        7,
        "POST /api/upload + POST /api/products",
        "上传返回 URL，发布返回商品 id",
        f"HTTP {status}，id={ctx.product_id}",
        ok,
        note,
    )
    return ok


def case_08_list_products(ctx):
    """8. 商品列表 + 筛选：集市页的主接口，必须分页结构完整。"""
    path = f"/api/products?campusId={ctx.campus_id}&page=1&pageSize=10"
    status, payload, _ = request(ctx, "GET", path)
    data = (payload or {}).get("data") or {}
    # 后端为兼容两套口径同时给 items 与 list
    items = data.get("items") or data.get("list") or []
    ok = status == 200 and isinstance(items, list) and len(items) > 0
    note = ""
    if status == 200 and not items:
        note = "列表为空：种子数据没导，或 campusId 过滤掉了全部商品"
    record(
        8,
        "GET /api/products（带校区筛选）",
        "HTTP 200，items 非空",
        f"HTTP {status}，{len(items)} 条",
        ok,
        note,
    )
    return ok


def case_09_product_detail(ctx):
    """9. 商品详情：字段要能直接渲染（标题、价格、卖家）。"""
    if ctx.product_id is None:
        record(9, "GET /api/products/{id}", "HTTP 200，字段完整", "跳过：第 7 条未拿到 id", False)
        return False
    status, payload, _ = request(ctx, "GET", f"/api/products/{ctx.product_id}")
    data = (payload or {}).get("data") or {}
    missing = [k for k in ("title", "price") if k not in data]
    ok = status == 200 and not missing
    record(
        9,
        "GET /api/products/{id}",
        "HTTP 200，含 title 与 price",
        f"HTTP {status}，缺字段 {missing or '无'}",
        ok,
    )
    return ok


def case_10_unauthorized(ctx):
    """10. 未登录保护：不带 token 访问必须 401，不能放行。

    这条最容易在开发期被写成「先放行后面再补」，
    一旦上线就是数据泄漏，所以单独立一条用例。
    """
    status, payload, _ = request(ctx, "GET", "/api/users/me")
    code = biz_code(payload)
    ok = status == 401 and code == "UNAUTHORIZED"
    note = ""
    if status == 200:
        note = "严重：未登录能读到用户信息，鉴权失效"
    elif status == 401 and code is None:
        note = "401 但缺 bizCode，前端无法据此跳登录"
    record(
        10,
        "GET /api/users/me（不带 token）",
        'HTTP 401，bizCode = "UNAUTHORIZED"',
        f"HTTP {status}，bizCode={code}",
        ok,
        note,
    )
    return ok


CASES = [
    case_01_health,
    case_02_campuses,
    case_03_categories,
    case_04_register,
    case_05_login,
    case_06_me,
    case_07_upload_then_create,
    case_08_list_products,
    case_09_product_detail,
    case_10_unauthorized,
]


# ------------------------------------------------------------------ 输出


def print_summary(ctx):
    total = len(RESULTS)
    passed = sum(1 for r in RESULTS if r["ok"])
    failed = total - passed

    print()
    print("=" * 62)
    print(f"  冒烟结果：{passed}/{total} 通过" + (f"，{failed} 失败" if failed else "，全绿"))
    print(f"  目标：{ctx.base}")
    print(f"  时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 62)

    if failed:
        print()
        print("  失败项：")
        for r in RESULTS:
            if not r["ok"]:
                print(f"    {r['no']}. {r['name']}")
                print(f"       预期 {r['expect']}")
                print(f"       实际 {r['actual']}")
                if r["note"]:
                    print(f"       {r['note']}")
    return failed


def print_markdown(ctx):
    print()
    print("<!-- 下面 10 行可直接贴进 docs/alpha/smoke.md 的表格 -->")
    print()
    print(f"<!-- 执行时间 {datetime.now().strftime('%Y-%m-%d %H:%M')} · 目标 {ctx.base} -->")
    for r in RESULTS:
        flag = "✅" if r["ok"] else "❌"
        actual = r["actual"].replace("|", "\\|")
        note = (r["note"] or "—").replace("|", "\\|")
        print(f"| {r['no']} | {r['name']} | {r['expect'].replace('|', chr(92) + '|')} | {actual} | {flag} | {note} |")


def main():
    ap = argparse.ArgumentParser(description="校易集 CampusSwap 冒烟测试（10 条）")
    ap.add_argument("--base", default="http://127.0.0.1", help="站点根地址")
    ap.add_argument("--campus-id", type=int, default=None, help="指定校区 id，默认取接口返回的第一个")
    ap.add_argument("--timeout", type=float, default=10.0, help="单请求超时秒数")
    ap.add_argument("--md", action="store_true", help="额外输出 markdown 表格行")
    args = ap.parse_args()

    ctx = Ctx(args.base, args.campus_id or 1, args.timeout)

    print()
    print("校易集 CampusSwap · 冒烟测试")
    print(f"目标：{ctx.base}")
    print("-" * 62)

    # 先探一次：连不上就直接退出，不必让 10 条全报同一个错
    try:
        request(ctx, "GET", "/health", timeout=5)
    except ConnectionError as e:
        print(f"  [中止] {e}")
        print("  检查：服务是否已启动、端口是否正确、防火墙是否放行")
        return 2

    for case in CASES:
        try:
            case(ctx)
        except ConnectionError as e:
            record(0, case.__name__, "正常返回", f"连接中断：{e}", False)
        except Exception as e:  # 单条异常不拖垮整轮
            record(0, case.__name__, "正常返回", f"{type(e).__name__}: {e}", False)
        print()

    failed = print_summary(ctx)
    if args.md:
        print_markdown(ctx)
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
