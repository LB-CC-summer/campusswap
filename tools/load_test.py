#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""校易集 CampusSwap —— 接口压测脚本

作者：廖炳程（3124004429）

为什么自己写而不装 wrk / ab / locust
------------------------------------
1. 服务器上装不了或不想装额外工具链；本脚本只用标准库。
2. 我们要测的是**真实业务接口**（登录、列表、详情），不是静态页；
   登录需要先注册、再取 token，wrk 写 Lua 脚本反而更绕。
3. 我们要的是 P50 / P95 / QPS 这几个数，不需要压测平台的报告形态。

统计口径（写进 perf.md 时按这个解释）
--------------------------------------
- 延迟 = 从发出请求到收完响应体的整段时间，含网络与反序列化
- P95   = 把单次延迟升序排列，取 95% 位置的值（近似的最近秩法）
- QPS   = 成功请求数 / 实际耗时（总墙钟时间，含并发等待）
- 错误率 = 非 200 或连接失败的请求数 / 总请求数

**不要**把 QPS 当成服务器上限：本脚本是从单机单进程发出的，
客户端本身可能就是瓶颈。50 并发内这个结论够用，超过就要两台机器对压。

用法
----
    python3 tools/load_test.py --base http://127.0.0.1 --concurrency 50 --duration 30

    # 只测列表接口
    python3 tools/load_test.py --base http://127.0.0.1 --endpoint list --concurrency 50

    # 输出 markdown 表格行，贴进 docs/alpha/perf.md
    python3 tools/load_test.py --base http://127.0.0.1 --concurrency 10 20 50 --md
"""

import argparse
import json
import statistics
import ssl
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime

# ------------------------------------------------------------------ 共享上下文

CTX = {
    "base": "http://127.0.0.1",
    "campus_id": 1,
    "category_id": 1,
    "product_id": None,
    "token": None,
    "timeout": 15.0,
    "ssl": None,
}

LOCK = threading.Lock()


def build_ssl():
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


def http(method, path, body=None, token=None, timeout=None):
    """返回 (status, 耗时秒, 响应字节数)。不抛业务异常，只可能在连接层失败。"""
    url = CTX["base"] + path
    data = None
    headers = {"Accept": "application/json"}
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"
    if token:
        headers["Authorization"] = "Bearer " + token

    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout or CTX["timeout"], context=CTX["ssl"]) as r:
            payload = r.read()
            status = r.status
    except urllib.error.HTTPError as e:
        payload = e.read()
        status = e.code
    except Exception:
        return (0, time.perf_counter() - t0, 0)  # 0 表示连接层失败
    return (status, time.perf_counter() - t0, len(payload))


# ------------------------------------------------------------------ 准备数据


def prepare():
    """注册一个专用账号、发一件商品，供压测重复读取。

    为什么不在压测中现场注册：注册要算 bcrypt，单次 100ms 级，
    会把登录接口的数字污染成「密码哈希性能测试」。压测要测读，不测写。
    """
    print("准备压测数据…")

    status, _, _ = http("GET", "/health", timeout=5)
    if status != 200:
        print(f"  [中止] /health 返回 {status}，服务没起来")
        return False

    # 取校区
    status, _, _ = http("GET", "/api/campuses")
    try:
        url = CTX["base"] + "/api/campuses"
        with urllib.request.urlopen(url, timeout=10, context=CTX["ssl"]) as r:
            camps = json.loads(r.read().decode()).get("data") or []
        if camps:
            CTX["campus_id"] = camps[0].get("id", 1)
    except Exception:
        pass
    print(f"  校区 id = {CTX['campus_id']}")

    # 取一个一级子类目。建商品接口拒绝父类目（400），fixture 必须用子类目，
    # 否则 detail 测不了——这个坑初版脚本踩过。
    try:
        url = CTX["base"] + "/api/categories"
        with urllib.request.urlopen(url, timeout=10, context=CTX["ssl"]) as r:
            cats = json.loads(r.read().decode()).get("data") or []
        subs = [c for c in cats if c.get("parentId")]
        if subs:
            CTX["category_id"] = subs[0]["id"]
    except Exception:
        pass
    print(f"  类目 id = {CTX['category_id']}（一级子类目）")

    # 注册 + 登录
    account = f"load{int(time.time())}@gdut.edu.cn"
    password = "Load!2026test"
    reg = {
        "account": account,
        "password": password,
        "nickname": "压测账号",
        "campusId": CTX["campus_id"],
    }
    status, _, _ = http("POST", "/api/auth/register", reg)
    print(f"  注册 → {status}")

    # 登录走一次，拿 token 也顺便得到单次登录耗时基线
    url = CTX["base"] + "/api/auth/login"
    body = json.dumps({"account": account, "password": password}).encode()
    req = urllib.request.Request(
        url, data=body, headers={"Content-Type": "application/json"}, method="POST"
    )
    try:
        with urllib.request.urlopen(req, timeout=15, context=CTX["ssl"]) as r:
            CTX["token"] = (json.loads(r.read().decode()).get("data") or {}).get("token")
    except Exception as e:
        print(f"  [警告] 登录失败：{e}")
    print(f"  token = {'已获取' if CTX['token'] else '未获取（读接口不需要 token）'}")

    # 发一件商品，让列表非空
    if CTX["product_id"]:
        print(f"  商品 id = {CTX['product_id']}（由 --product-id 指定，跳过建商品）")
        return True
    prod = {
        "title": "压测用商品",
        "description": "load test fixture",
        "price": "66.00",
        "categoryId": CTX["category_id"],
        "campusId": CTX["campus_id"],
        "supportMail": False,
        "status": "on_sale",
    }
    url = CTX["base"] + "/api/products"
    req = urllib.request.Request(
        url,
        data=json.dumps(prod).encode(),
        headers={
            "Content-Type": "application/json",
            "Authorization": "Bearer " + (CTX["token"] or ""),
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15, context=CTX["ssl"]) as r:
            data = json.loads(r.read().decode()).get("data") or {}
            CTX["product_id"] = data.get("id") or data.get("productId")
    except Exception as e:
        print(f"  [警告] 建商品失败：{e}")
    print(f"  商品 id = {CTX['product_id']}")
    return True


# ------------------------------------------------------------------ 压测核心

ENDPOINTS = {
    "health": ("GET", "/health", None, False),
    "campuses": ("GET", "/api/campuses", None, False),
    "list": ("GET", "/api/products?page=1&pageSize=20", None, False),
    "detail": ("GET", "/api/products/{pid}", None, False),
    "me": ("GET", "/api/users/me", None, True),
}


def worker(method, path, body, use_token, stop_at, latencies, statuses):
    token = CTX["token"] if use_token else None
    while time.time() < stop_at:
        status, elapsed, size = http(method, path, body, token)
        with LOCK:
            latencies.append(elapsed)
            statuses[status] = statuses.get(status, 0) + 1


def percentile(sorted_values, p):
    """最近秩法取分位数。样本少时比线性插值更接近实测。"""
    if not sorted_values:
        return 0.0
    k = max(0, min(len(sorted_values) - 1, int(round(p / 100.0 * len(sorted_values) + 0.5)) - 1))
    return sorted_values[k]


def run_one(name, concurrency, duration):
    method, path, body, use_token = ENDPOINTS[name]
    if "{pid}" in path:
        if CTX["product_id"] is None:
            print(f"  跳过 {name}：没有可用的商品 id")
            return None
        path = path.replace("{pid}", str(CTX["product_id"]))

    latencies = []
    statuses = {}
    stop_at = time.time() + duration

    threads = [
        threading.Thread(target=worker, args=(method, path, body, use_token, stop_at, latencies, statuses))
        for _ in range(concurrency)
    ]

    t0 = time.perf_counter()
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    wall = time.perf_counter() - t0

    if not latencies:
        print(f"  {name}: 无样本")
        return None

    latencies.sort()
    total = len(latencies)
    ok_count = sum(v for k, v in statuses.items() if 200 <= k < 300)
    err_count = total - ok_count

    return {
        "name": name,
        "concurrency": concurrency,
        "duration": round(wall, 2),
        "total": total,
        "ok": ok_count,
        "err": err_count,
        "err_rate": round(err_count / total * 100, 2),
        "qps": round(ok_count / wall, 1) if wall > 0 else 0,
        "p50": round(percentile(latencies, 50) * 1000, 1),
        "p95": round(percentile(latencies, 95) * 1000, 1),
        "p99": round(percentile(latencies, 99) * 1000, 1),
        "max": round(latencies[-1] * 1000, 1),
        "mean": round(statistics.fmean(latencies) * 1000, 1),
        "statuses": dict(sorted(statuses.items())),
    }


# ------------------------------------------------------------------ 输出


def print_row(r):
    if r is None:
        return
    print()
    print(f"  ── {r['name']} @ {r['concurrency']} 并发，{r['duration']}s ──")
    print(f"     请求数 {r['total']}（成功 {r['ok']}，失败 {r['err']}，错误率 {r['err_rate']}%）")
    print(f"     QPS {r['qps']}")
    print(f"     延迟 ms：平均 {r['mean']} ｜ P50 {r['p50']} ｜ P95 {r['p95']} ｜ P99 {r['p99']} ｜ 最大 {r['max']}")
    print(f"     状态码分布：{r['statuses']}")


def print_markdown(rows):
    print()
    print("<!-- 下面几行可直接贴进 docs/alpha/perf.md -->")
    print()
    print("| 接口 | 并发 | 时长(s) | 请求数 | 成功 | 错误率 | QPS | P50(ms) | P95(ms) | P99(ms) | 最大(ms) |")
    print("|---|---|---|---|---|---|---|---|---|---|---|")
    for r in rows:
        if r is None:
            continue
        print(
            f"| {r['name']} | {r['concurrency']} | {r['duration']} | {r['total']} | {r['ok']} | "
            f"{r['err_rate']}% | {r['qps']} | {r['p50']} | {r['p95']} | {r['p99']} | {r['max']} |"
        )


def main():
    ap = argparse.ArgumentParser(description="校易集 CampusSwap 接口压测")
    ap.add_argument("--base", default="http://127.0.0.1")
    ap.add_argument("--endpoint", default="list", choices=list(ENDPOINTS) + ["all"])
    ap.add_argument("--concurrency", type=int, nargs="+", default=[10, 50],
                    help="一档或多档并发，如 --concurrency 10 20 50")
    ap.add_argument("--duration", type=int, default=20, help="每档持续秒数")
    ap.add_argument("--timeout", type=float, default=15.0)
    ap.add_argument("--skip-prepare", action="store_true", help="跳过准备（复用上次数据）")
    ap.add_argument("--product-id", type=int, default=None,
                    help="指定一件已上架商品的 id 测 detail，跳过自动建商品"
                         "（发布接口要求至少 1 张图片，fixture 建不出来）")
    ap.add_argument("--md", action="store_true", help="输出 markdown 表格")
    args = ap.parse_args()

    CTX["base"] = args.base.rstrip("/")
    CTX["timeout"] = args.timeout
    CTX["ssl"] = build_ssl()
    if args.product_id:
        CTX["product_id"] = args.product_id

    print()
    print("校易集 CampusSwap · 接口压测")
    print(f"目标：{CTX['base']}")
    print(f"时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("-" * 70)

    if not args.skip_prepare and not prepare():
        return 2

    names = list(ENDPOINTS) if args.endpoint == "all" else [args.endpoint]
    rows = []
    for name in names:
        for c in args.concurrency:
            print()
            print(f"  压测 {name} @ {c} 并发 / {args.duration}s …")
            rows.append(run_one(name, c, args.duration))
            print_row(rows[-1])

    print()
    print("=" * 70)
    print("  说明：延迟含网络与反序列化；QPS 以成功请求计；客户端单机，")
    print("        超过 50 并发时客户端可能先成为瓶颈，此时数字只是下限。")
    print("=" * 70)

    if args.md:
        print_markdown(rows)
    return 0


if __name__ == "__main__":
    sys.exit(main())
