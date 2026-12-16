#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""校易集 CampusSwap —— 写路径压测（发布 / 上传 / 登录）

作者：廖炳程（3124004429）

为什么单独一个脚本，不塞进 load_test.py
--------------------------------------
alpha 的 `tools/load_test.py` 只压读路径，口径写在 docs/alpha/perf.md。
写路径和读路径的**取样方式根本不同**：

- 读路径：同一批数据反复读，跑得越久样本越多，QPS 越高越稳。
- 写路径：每发一次请求就**产生一行数据**。压 30 秒 50 并发 = 库里
  多出几千条测试商品和几千张图片文件。第二天演示时集市首页全是
  「压测商品 0001」，而且库不好清（外键、图片文件要一起删）。

所以这里的做法是：
1. **先小规模、固定条数**，用 `--count` 控制写多少条，不是跑多少秒；
2. 每条都记账（id / 文件名），跑完打印清理命令，或直接 `--cleanup` 删掉；
3. 默认**拒绝**连线上地址，除非显式 `--allow-remote`——线上演示库不该被压。

这条设计本身就是答辩可讲的一点：**写压测的危险不是压不上去，是压完收不了场。**

三个被测入口
------------
| 名称 | 接口 | 为什么压它 |
|---|---|---|
| login | `POST /api/auth/login` | bcrypt 每次约 100ms，是全站最贵的一次 CPU 操作 |
| upload | `POST /api/upload`（multipart） | 落盘 + 20MB 体积限制，最容易撞 nginx 与磁盘 |
| publish | `POST /api/products` | 一条请求写 2 张表（product + product_image） |

登录压测的口径必须说清（和 alpha 的结论不冲突）
-----------------------------------------------
alpha 写「压测不压登录，bcrypt 单次 ~100ms，压出来是哈希性能不是接口性能」。
这句话没错，但 beta 要求登录也有数据。所以本脚本对登录做两件事：

1. `--endpoint login --probe-cost` 先单线程测一次 bcrypt 基线（不打并发），
   这个数字是**硬件常数**，跟接口设计无关；
2. 再打并发，报的是**「限频 + bcrypt + 会话写入」的端到端延迟**，
   明确标注它不是接口性能上限。

两者分开报，才不会被追问「你这 QPS 说明什么」时答不上来。

限频会挡压测（beta 新情况，务必先看）
------------------------------------
柯燕纯本期在检索与发布两个入口加了限频（契约四：pricing 60 次/分、
copy 5 次/分；发布入口的具体额度以 `server/core/` 里的中间件为准）。
压测时如果撞到 429，**不是接口慢，是被限流了**，数字全部作废。

处理方式（二选一，跑之前决定）：
- 服务端临时关限频：设环境变量后重启（变量名以限频中间件实现为准）；
- 或接受 429，把 429 的条数**单独列出来**，并在 perf.md 里写清
  「本次为开启限频下的准入能力」，不要把它当吞吐量。

脚本会把 2xx 与 429 分开统计，不会把 429 混进错误率里糊过去。

用法
----
    # 本地/内网，三条各 50 条，跑完自动清理
    python3 tools/load_test_write.py --base http://127.0.0.1 --endpoint all \
        --count 50 --concurrency 5 --cleanup

    # 只压登录，含 bcrypt 基线
    python3 tools/load_test_write.py --base http://127.0.0.1 --endpoint login --probe-cost

    # 输出 markdown，贴进 docs/beta/perf.md
    python3 tools/load_test_write.py --base http://127.0.0.1 --endpoint all \
        --count 50 --md

    # 线上（明确知道后果再用；建议先 --count 10 试一发）
    python3 tools/load_test_write.py --base http://159.138.9.165 \
        --allow-remote --endpoint login --count 10

    # 只清理上一轮留下的数据（按标题前缀找）
    python3 tools/load_test_write.py --base http://127.0.0.1 --cleanup-only
"""

import argparse
import json
import mimetypes
import statistics
import ssl
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime

# ------------------------------------------------------------------ 全局上下文

CTX = {
    "base": "http://127.0.0.1",
    "campus_id": 1,
    "category_id": 1,
    "token": None,
    "account": None,
    "password": None,
    "timeout": 30.0,
    "ssl": None,
    # 本次运行成功上传落盘的文件名（后端用 uuid 重命名，磁盘文件名不带 loadtest 前缀，
    # 只能在上传响应里拿到 path，所以在这里记账，留给 cleanup 打印）
    "uploaded": [],
}

LOCK = threading.Lock()

# 压测数据的统一标记：清理时靠它认人，不靠 id 范围猜
TITLE_PREFIX = "压测样机"
UPLOAD_TAG = "loadtest"

# 登录压测不重复注册：先一次性播种 N 个账号，压登录时轮着用。
# 原因是注册本身要算 bcrypt（和登录同价），放在压测里会把登录的数字翻倍。
SEED_ACCOUNTS = []


def build_ssl():
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


def _request(method, path, *, body=None, token=None, headers=None, raw=None):
    """返回 (status, 耗时秒, 响应字节)。连接层失败返回 status=0。"""
    url = CTX["base"] + path
    hdrs = {"Accept": "application/json"}
    data = None
    if raw is not None:
        data = raw
    elif body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        hdrs["Content-Type"] = "application/json; charset=utf-8"
    if token:
        hdrs["Authorization"] = "Bearer " + token
    if headers:
        hdrs.update(headers)

    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=CTX["timeout"], context=CTX["ssl"]) as r:
            payload = r.read()
            status = r.status
    except urllib.error.HTTPError as e:
        try:
            payload = e.read()
        except Exception:
            payload = b""
        status = e.code
    except Exception:
        return (0, time.perf_counter() - t0, b"")
    return (status, time.perf_counter() - t0, payload)


def http_json(method, path, **kw):
    status, elapsed, payload = _request(method, path, **kw)
    data = None
    if payload:
        try:
            data = json.loads(payload.decode("utf-8"))
        except Exception:
            data = None
    return status, elapsed, data


# ------------------------------------------------------------------ multipart（只用标准库）

def build_multipart(field_name, filename, content, content_type):
    """手搓 multipart/form-data。标准库里没有现成的，email 库那条路太绕。"""
    boundary = "----campusswap" + uuid.uuid4().hex
    parts = [
        f"--{boundary}\r\n".encode(),
        f'Content-Disposition: form-data; name="{field_name}"; filename="{filename}"\r\n'.encode(),
        f"Content-Type: {content_type}\r\n\r\n".encode(),
        content,
        f"\r\n--{boundary}--\r\n".encode(),
    ]
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def png_1x1():
    """1×1 透明 PNG。上传接口按 content_type 判类型，不看内容，够用。"""
    return bytes.fromhex(
        "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4"
        "890000000a49444154789c63000100000500010d0a2db40000000049454e44ae"
        "426082"
    )


# ------------------------------------------------------------------ 准备

def wait_health():
    status, _, _ = _request("GET", "/health", token=None)
    if status != 200:
        print(f"  [中止] /health 返回 {status}，服务没起来")
        return False
    print("  /health 200")
    return True


def load_fixtures():
    """取一个可用校区与**二级**类目。一级类目发布会被 404/400 挡掉，踩过。"""
    status, _, data = http_json("GET", "/api/campuses")
    if status == 200 and data and data.get("data"):
        CTX["campus_id"] = data["data"][0].get("id", 1)
    print(f"  校区 id = {CTX['campus_id']}")

    status, _, data = http_json("GET", "/api/categories")
    if status == 200 and data and data.get("data"):
        cats = data["data"]
        subs = [c for c in cats if c.get("parentId")]
        if subs:
            CTX["category_id"] = subs[0]["id"]
        elif cats:
            CTX["category_id"] = cats[0]["id"]
    print(f"  类目 id = {CTX['category_id']}（二级类目优先）")


def register_one(tag=""):
    """注册一个压测账号并登录，返回 (account, password, token)。"""
    account = f"lt{int(time.time() * 1000) % 10**10}{tag}@gdut.edu.cn"
    password = "Load!2026test"
    body = {
        "account": account,
        "password": password,
        "nickname": "压测账号",
        "campusId": CTX["campus_id"],
    }
    status, _, _ = http_json("POST", "/api/auth/register", body=body)
    if status not in (200, 201):
        return account, password, None
    return account, password, login_once(account, password)


def login_once(account, password):
    status, _, data = http_json(
        "POST", "/api/auth/login", body={"account": account, "password": password}
    )
    if status == 200 and data:
        payload = data.get("data") or {}
        return payload.get("token") or payload.get("accessToken")
    return None


def prepare_publisher():
    """压测发布用的主账号。所有 publish 请求用它，避免每发一次注册一次。"""
    account, password, token = register_one("p")
    CTX["account"], CTX["password"], CTX["token"] = account, password, token
    print(f"  发布账号 = {account} → token {'已获取' if token else '未获取'}")
    return bool(token)


def seed_login_accounts(n):
    """为登录压测预置 n 个账号。注册成本落在准备阶段，不计入压测数字。"""
    print(f"  预置 {n} 个登录账号（注册的 bcrypt 成本不计入压测）…")
    for i in range(n):
        account, password, token = register_one(f"l{i}")
        if token:
            SEED_ACCOUNTS.append((account, password))
    print(f"  可用账号 {len(SEED_ACCOUNTS)}/{n}")
    return bool(SEED_ACCOUNTS)


# ------------------------------------------------------------------ 三个写路径的单次动作

def do_login(index):
    account, password = SEED_ACCOUNTS[index % len(SEED_ACCOUNTS)]
    return http_json("POST", "/api/auth/login", body={"account": account, "password": password})


def do_upload(index):
    content = png_1x1()
    raw, ctype = build_multipart(
        "file", f"{UPLOAD_TAG}-{index}-{uuid.uuid4().hex[:8]}.png", content, "image/png"
    )
    status, elapsed, data = http_json(
        "POST",
        "/api/upload",
        raw=raw,
        headers={"Content-Type": ctype},
        token=CTX["token"],
    )
    if status == 200 and isinstance(data, dict):
        path = (data.get("data") or {}).get("path") or ""
        name = str(path).rsplit("/", 1)[-1]
        if name:
            with LOCK:
                CTX["uploaded"].append(name)
    return status, elapsed, data


def do_publish(index, image_url=None):
    body = {
        "title": f"{TITLE_PREFIX} {index:04d}",
        "description": "写路径压测生成的样本，非真实商品，可用 tools/load_test_write.py --cleanup-only 清理",
        "price": "66.00",
        "categoryId": CTX["category_id"],
        "campusId": CTX["campus_id"],
        "supportMail": False,
        # 发布（on_sale）要求至少 1 张图，这是后端硬规则，见 _create_product
        "images": [image_url] if image_url else ["/uploads/loadtest-fixture.png"],
        "status": "on_sale",
        # 成色键固定英文 condition（分工文件与契约 2.2.2 都定死了）
        "attributes": {"condition": "九成新"},
    }
    return http_json("POST", "/api/products", body=body, token=CTX["token"])


# ------------------------------------------------------------------ 并发执行与统计

def percentile(sorted_values, p):
    """最近秩法。样本少时比线性插值更接近实测。"""
    if not sorted_values:
        return 0.0
    k = max(0, min(len(sorted_values) - 1, int(round(p / 100.0 * len(sorted_values) + 0.5)) - 1))
    return sorted_values[k]


def run_parallel(fn, total, concurrency):
    """把 total 次调用分摊到 concurrency 个线程，按全局序号取模分配参数。

    写压测要的是「固定次数」而不是「固定时长」——跑多久取决于机器，
    但写进库里的行数必须可控，否则清理和复现都做不到。
    """
    latencies = []
    statuses = {}
    errors = []
    cursor = {"next": 0}

    def worker():
        while True:
            with LOCK:
                i = cursor["next"]
                if i >= total:
                    return
                cursor["next"] = i + 1
            status, elapsed, data = fn(i)
            with LOCK:
                latencies.append(elapsed)
                statuses[status] = statuses.get(status, 0) + 1
                if status == 0 or status >= 500:
                    msg = None
                    if isinstance(data, dict):
                        msg = data.get("msg") or data.get("detail")
                    if msg:
                        errors.append(f"{status}: {str(msg)[:120]}")

    # 少数线程 + 多次调用，比「一次一条线程」更接近真实连接复用
    threads = [
        threading.Thread(target=worker, daemon=True)
        for _ in range(min(concurrency, max(1, total)))
    ]
    t0 = time.perf_counter()
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    wall = time.perf_counter() - t0

    if not latencies:
        return None
    latencies.sort()
    total_done = len(latencies)
    ok2xx = sum(v for k, v in statuses.items() if 200 <= k < 300)
    limited = statuses.get(429, 0)
    failed = total_done - ok2xx - limited
    return {
        "total": total_done,
        "wall": round(wall, 2),
        "ok": ok2xx,
        "limited": limited,
        "failed": failed,
        "err_rate": round(failed / total_done * 100, 2),
        "qps": round(ok2xx / wall, 2) if wall > 0 else 0,
        "p50": round(percentile(latencies, 50) * 1000, 1),
        "p95": round(percentile(latencies, 95) * 1000, 1),
        "p99": round(percentile(latencies, 99) * 1000, 1),
        "max": round(latencies[-1] * 1000, 1),
        "mean": round(statistics.fmean(latencies) * 1000, 1),
        "statuses": dict(sorted(statuses.items())),
        "errors": errors[:5],
    }


def probe_bcrypt_cost(rounds=5):
    """单线程测登录的纯基线：不打并发，只量一次请求的墙钟时间。"""
    if not SEED_ACCOUNTS:
        # 必须先 seed_login_accounts()；没有账号时返回 None，而不是除零崩溃
        return None
    samples = []
    for i in range(rounds):
        status, elapsed, _ = do_login(i)
        if status == 200:
            samples.append(elapsed * 1000)
        time.sleep(0.05)
    if not samples:
        return None
    samples.sort()
    return {
        "rounds": len(samples),
        "min": round(samples[0], 1),
        "median": round(percentile(samples, 50), 1),
        "max": round(samples[-1], 1),
    }


# ------------------------------------------------------------------ 清理

def cleanup():
    """按标题前缀找压测商品并调用 PATCH 标记 removed，返回是否清理干净。

    2026-12-17 线上实测：后端 `PATCH /api/products/{id}` 目前只实现了
    「草稿→上架」，对 on_sale 商品传 `{"status": "removed"}` 会返回
    409 INVALID_STATE（"只有草稿可以上架"）——卖家下架接口尚未落地。
    所以这里**不谎报成功**：逐条统计 HTTP 结果，失败时打印服务器端 SQL，
    并返回 False，由 main 以非零退出码结束。
    """
    print("\n清理压测数据…")
    if not CTX["token"]:
        print("  跳过：没有 token，清不了（清理也要求登录）")
        return False
    removed = 0
    failed = 0
    seen = 0
    rejected = {}
    page = 1
    while page <= 20:
        status, _, data = http_json(
            "GET", f"/api/products?page={page}&pageSize=50", token=CTX["token"]
        )
        if status != 200 or not data:
            print(f"  列表第 {page} 页返回 HTTP {status}，无法确认是否还有残留")
            return False
        items = (data.get("data") or {}).get("list") or []
        if not items:
            break
        hit = [p for p in items if str(p.get("title", "")).startswith(TITLE_PREFIX)]
        seen += len(hit)
        for p in hit:
            pid = p.get("id")
            # 2026-12-17 实测：schemas.ProductPatchIn.status 校验器只接受 draft/on_sale，
            # 传 removed 在进路由前就被请求校验挡掉（HTTP 400「参数不合法」）；就算过了校验，
            # router.update_product 也只实现了草稿上架。这里如实统计并打印，不谎报「已清理」。
            st, _, resp = http_json(
                "PATCH", f"/api/products/{pid}", body={"status": "removed"}, token=CTX["token"]
            )
            if st == 200:
                removed += 1
            else:
                failed += 1
                rejected[st] = rejected.get(st, 0) + 1
                if failed == 1 and isinstance(resp, dict):
                    msg = resp.get("msg") or resp.get("detail") or ""
                    print(f"  首条失败样例：id={pid} HTTP {st} msg={msg}")
        page += 1
    print(f"  发现「{TITLE_PREFIX}」商品 {seen} 条：已软删 {removed} 条，失败 {failed} 条 {rejected or ''}")

    if failed:
        print("  原因：PATCH /api/products/{id} 的 status 校验只接受 draft/on_sale，且只实现了草稿上架；")
        print("       卖家下架/`removed` 接口尚未落地（removed 仅存在于枚举与我的发布查询白名单）。")
        print("  请在有库权限的机器上执行（先 mysqldump 备份 product / product_image / favorite）：")
        print("    DELETE FROM product WHERE title LIKE '压测样机%';")
        print("    -- fk_image_product / fk_fav_product 都是 ON DELETE CASCADE，关联行随商品删除")
        print("  压测期间注册的账号脚本不删：邮箱形如 lt<时间戳>@gdut.edu.cn，nickname=压测账号。")

    if CTX["account"]:
        print(f"  压测账号：{CTX['account']}（保留，方便复查；如要删账号请手动处理）")
    uploaded = CTX.get("uploaded") or []
    if uploaded:
        print(f"  本次上传落盘 {len(uploaded)} 个文件（后端 uuid 重命名，磁盘文件名不带 loadtest 前缀）；")
        print("  在服务器 server/uploads/ 下清理：")
        print("    rm -f " + " ".join(uploaded))
    else:
        print("  提示：上传接口把文件重命名为 uuid，磁盘名不带 loadtest 前缀；本次运行未记录到上传文件名。")
    return failed == 0


# ------------------------------------------------------------------ 输出

def print_result(name, r):
    if r is None:
        print(f"  {name}: 无样本")
        return
    print()
    print(f"  ── {name} ──")
    print(f"     条数 {r['total']}，墙钟 {r['wall']}s")
    print(f"     2xx {r['ok']}｜429 限流 {r['limited']}｜其他失败 {r['failed']}（错误率 {r['err_rate']}%）")
    print(f"     QPS（仅 2xx 计）{r['qps']}")
    print(f"     延迟 ms：平均 {r['mean']} ｜ P50 {r['p50']} ｜ P95 {r['p95']} ｜ P99 {r['p99']} ｜ 最大 {r['max']}")
    print(f"     状态码分布：{r['statuses']}")
    if r["errors"]:
        print(f"     失败样例：{r['errors']}")
    if r["limited"]:
        print("     ⚠ 出现 429：本次是「开启限频」下的准入数据，不是吞吐上限。")
        print("       要么关限频重跑，要么在 perf.md 里按准入能力表述，别写成 QPS 上限。")


def print_markdown(rows):
    print()
    print("<!-- 可直接贴进 docs/beta/perf.md -->")
    print()
    print("| 路径 | 条数 | 并发 | 墙钟(s) | 2xx | 429 | 失败 | QPS | P50(ms) | P95(ms) | P99(ms) | 最大(ms) |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for name, r, conc in rows:
        if r is None:
            continue
        print(
            f"| {name} | {r['total']} | {conc} | {r['wall']} | {r['ok']} | {r['limited']} | "
            f"{r['failed']} | {r['qps']} | {r['p50']} | {r['p95']} | {r['p99']} | {r['max']} |"
        )


# ------------------------------------------------------------------ main

def main():
    ap = argparse.ArgumentParser(
        description="校易集 CampusSwap 写路径压测（发布/上传/登录）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("--base", default="http://127.0.0.1")
    ap.add_argument("--endpoint", default="all", choices=["login", "upload", "publish", "all"])
    ap.add_argument("--count", type=int, default=30, help="每档写多少次（不是秒数）")
    ap.add_argument("--concurrency", type=int, default=5, help="并发线程数")
    ap.add_argument("--timeout", type=float, default=30.0)
    ap.add_argument("--accounts", type=int, default=10, help="登录压测预置账号数")
    ap.add_argument("--probe-cost", action="store_true", help="登录前先单线程测 bcrypt 基线")
    ap.add_argument("--cleanup", action="store_true", help="压完清理")
    ap.add_argument("--cleanup-only", action="store_true", help="只清理，不压")
    ap.add_argument("--allow-remote", action="store_true", help="允许压非本机地址（会写真数据）")
    ap.add_argument("--md", action="store_true", help="额外输出 markdown 表格")
    args = ap.parse_args()

    CTX["base"] = args.base.rstrip("/")
    CTX["timeout"] = args.timeout
    CTX["ssl"] = build_ssl()

    local = any(h in CTX["base"] for h in ("127.0.0.1", "localhost", "0.0.0.0", "172.", "10."))
    if not local and not args.allow_remote:
        print("拒绝执行：目标是远端地址，写压测会在真实库里留下数据。")
        print(f"  目标：{CTX['base']}")
        print("  确实要压，加 --allow-remote，并先用 --count 10 试一发。")
        return 3

    print()
    print("校易集 CampusSwap · 写路径压测")
    print(f"目标：{CTX['base']}　{'（本机/内网）' if local else '（远端！）'}")
    print(f"时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"每档 {args.count} 条 / {args.concurrency} 并发")
    print("-" * 72)

    if not wait_health():
        return 2
    load_fixtures()

    if args.cleanup_only:
        if not prepare_publisher():
            print("  [中止] 无法登录，清理需要登录")
            return 2
        return 0 if cleanup() else 4

    if not prepare_publisher():
        print("  [中止] 发布账号登录失败，写路径都要求登录")
        return 2

    rows = []
    names = ["login", "upload", "publish"] if args.endpoint == "all" else [args.endpoint]

    if "login" in names:
        # 先播种账号再测基线：probe_bcrypt_cost() 依赖 SEED_ACCOUNTS，顺序反了会除零
        if not seed_login_accounts(args.accounts):
            print("  [跳过] 没有可用的登录账号")
        else:
            if args.probe_cost:
                print("\n  单线程基线（bcrypt 纯成本，不含并发）…")
                cost = probe_bcrypt_cost()
                if cost:
                    print(f"     {cost['rounds']} 次登录：最快 {cost['min']}ms ｜ 中位 {cost['median']}ms ｜ 最慢 {cost['max']}ms")
                    print("     这组数字是硬件常数，用来解释下面的并发结果；它不是接口性能上限。")
            print(f"\n  压测 login @ {args.concurrency} 并发…")
            r = run_parallel(do_login, args.count, args.concurrency)
            rows.append(("login", r, args.concurrency))
            print_result("login", r)

    if "upload" in names:
        print(f"\n  压测 upload @ {args.concurrency} 并发…")
        r = run_parallel(do_upload, args.count, args.concurrency)
        rows.append(("upload", r, args.concurrency))
        print_result("upload", r)

    if "publish" in names:
        # 先上传一张，拿真实 URL。发布要求至少 1 张图，假 URL 也能过，
        # 但演示时详情页会裂图——用真 URL 更接近真实链路。
        st, _, up = do_upload(99999)
        image_url = None
        if st == 200 and up:
            image_url = (up.get("data") or {}).get("url")
        print(f"\n  夹具图片：{image_url or '（上传失败，用占位路径）'}")
        print(f"  压测 publish @ {args.concurrency} 并发…")
        r = run_parallel(lambda i: do_publish(i, image_url), args.count, args.concurrency)
        rows.append(("publish", r, args.concurrency))
        print_result("publish", r)

    print()
    print("=" * 72)
    print("  口径：延迟含网络与反序列化；QPS 只按 2xx 计；429 单列，不算失败也不算成功。")
    print("        写路径的 QPS 会被数据库写入与磁盘 IO 限制，和读路径不是一个量级，别横向比。")
    print("=" * 72)

    if args.md:
        print_markdown(rows)

    if args.cleanup:
        if not cleanup():
            return 4
    elif "publish" in names:
        print()
        print(f"  已写入约 {args.count} 条「{TITLE_PREFIX}」商品。清理：加 --cleanup-only 再跑一次。")

    return 0


if __name__ == "__main__":
    sys.exit(main())
