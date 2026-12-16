#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""校易集 CampusSwap —— 线上巡检脚本

作者：廖炳程（3124004429）

和 `tools/smoke_test.py` 的区别
------------------------------
| | smoke_test.py | checkup.py（本脚本） |
|---|---|---|
| 目的 | 判断「这版还能不能演示」 | 判断「现在这一刻线上有没有坏」 |
| 何时跑 | 部署后、发布前 | 演示前 10 分钟、随时 |
| 规模 | 10 条，覆盖主链路 | 8 项，含资源与数据健康 |
| 会写数据吗 | 会（第 7 条发布商品） | **不会**，全程只读 |
| 依赖 | 需要能建商品 | 只需一个可用 token |

冒烟是**准入检查**，巡检是**体检**。演示当天早上跑冒烟会往库里塞一条商品，
跑巡检不会——这就是分成两个脚本的唯一理由。

八项检查
--------
1. `/health` 返回 JSON（不是 HTML）—— nginx 的 /health 反代有没有生效
2. `/api/campuses` 有数据
3. `/api/categories` 有二级类目（发布链路依赖）
4. `/api/products` 列表可读、字段完整
5. 定价接口可达（`suggested` 为 null 也算通过，那是样本不足的正常返回）
6. 登录接口可达（拿 token 顺带验一次）
7. 静态资源可取（`/` 返回 200 且是 HTML 壳）
8. 图片上传目录可达（抽一条已有商品的图，验 `/uploads/` 反代）

**第 1 项单独解释**：alpha 期 `/health` 没走反代，落到 SPA 的 `try_files`
会返回 `index.html`——HTTP 200，但内容是 HTML。用 `curl -f` 判断会误判成正常，
用 JSON 解析才认得出。这条检查就是这个坑固化下来的。

用法
----
    python3 tools/checkup.py --base http://159.138.9.165

    # 带账号时顺带验登录与需鉴权的接口
    python3 tools/checkup.py --base http://127.0.0.1 --account a@b.c --password 'xxx'

    # 演示前用：只看结论，不打印细节
    python3 tools/checkup.py --base http://159.138.9.165 --quiet

    # 输出 markdown（贴进 daily 或 perf.md）
    python3 tools/checkup.py --base http://127.0.0.1 --md

退出码：0 全通；1 有 FAIL；2 服务完全不可达
"""

import argparse
import json
import ssl
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime

for stream in (sys.stdout, sys.stderr):
    try:
        stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

PASS, WARN, FAIL = "PASS", "WARN", "FAIL"

CTX = {"base": "http://127.0.0.1", "timeout": 10.0, "ssl": None, "token": None}


def build_ssl():
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


def fetch(path, token=None, raw=False):
    """返回 (status, 耗时ms, 解析后的 json 或原始文本, content_type)。"""
    url = CTX["base"] + path
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(url, headers=headers, method="GET")
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=CTX["timeout"], context=CTX["ssl"]) as r:
            body = r.read()
            ctype = r.headers.get("Content-Type", "")
            status = r.status
    except urllib.error.HTTPError as e:
        body = e.read() if hasattr(e, "read") else b""
        ctype = e.headers.get("Content-Type", "") if e.headers else ""
        status = e.code
    except Exception as e:
        return (0, (time.perf_counter() - t0) * 1000, {"error": str(e)}, "")
    elapsed = (time.perf_counter() - t0) * 1000
    text = body.decode("utf-8", "replace")
    if raw:
        return (status, elapsed, text, ctype)
    try:
        return (status, elapsed, json.loads(text), ctype)
    except Exception:
        return (status, elapsed, {"_raw_head": text[:200]}, ctype)


def post_json(path, body, token=None):
    url = CTX["base"] + path
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=CTX["timeout"], context=CTX["ssl"]) as r:
            return (r.status, (time.perf_counter() - t0) * 1000, json.loads(r.read().decode()))
    except urllib.error.HTTPError as e:
        try:
            return (e.code, (time.perf_counter() - t0) * 1000, json.loads(e.read().decode()))
        except Exception:
            return (e.code, (time.perf_counter() - t0) * 1000, {})
    except Exception as e:
        return (0, (time.perf_counter() - t0) * 1000, {"error": str(e)})


# ------------------------------------------------------------------ 八项检查

def check_health():
    status, ms, data, ctype = fetch("/health", raw=False)
    if status == 0:
        return FAIL, f"不可达：{data.get('error', '')[:80]}", ms
    if status != 200:
        return FAIL, f"HTTP {status}", ms
    if "html" in (ctype or "").lower():
        return FAIL, "返回 HTML 而不是 JSON —— nginx 的 location = /health 没生效", ms
    # /health 的两种返回形态都要认：
    #   顶层 {"db": "ok"}（main.py 早期写法）
    #   包一层 {"code":200,"data":{"db":"ok"}}（统一响应体，现行实现）
    body = data if isinstance(data, dict) else {}
    inner = body.get("data") if isinstance(body.get("data"), dict) else body
    db = inner.get("db") or body.get("db")
    if db == "ok":
        return PASS, f"db=ok，{ms:.0f}ms", ms
    if db:
        return WARN, f"db={db}（数据库可能异常）", ms
    return WARN, f"能连通但没报 db 字段：{str(data)[:80]}", ms


def check_campuses():
    status, ms, data, _ = fetch("/api/campuses")
    if status != 200:
        return FAIL, f"HTTP {status}", ms
    items = (data or {}).get("data") or []
    if not items:
        return FAIL, "校区列表为空（发布页会没有校区可选）", ms
    return PASS, f"{len(items)} 个校区", ms


def check_categories():
    status, ms, data, _ = fetch("/api/categories")
    if status != 200:
        return FAIL, f"HTTP {status}", ms
    items = (data or {}).get("data") or []
    if not items:
        return FAIL, "类目为空", ms
    subs = [c for c in items if c.get("parentId")]
    if not subs:
        return FAIL, f"{len(items)} 个类目但无二级类目（发布会被挡）", ms
    return PASS, f"{len(items)} 个类目，其中二级 {len(subs)}", ms


def check_products():
    status, ms, data, _ = fetch("/api/products?page=1&pageSize=20")
    if status != 200:
        return FAIL, f"HTTP {status}", ms
    payload = (data or {}).get("data") or {}
    items = payload.get("list") or payload.get("items") or []
    if not items:
        return WARN, "列表可读但为空（种子数据可能没导）", ms
    missing = [k for k in ("id", "title", "price", "status") if k not in items[0]]
    if missing:
        return WARN, f"{len(items)} 条，但缺字段 {missing}", ms
    return PASS, f"{len(items)} 条，字段完整", ms


def check_pricing(campus_id, category_id):
    if not category_id:
        return WARN, "没有可用二级类目，跳过", 0.0
    # 2026-12-17 实测：该接口依赖 get_current_user，必须带 token；原来没带 token，
    # 每次都 401 报「需要登录（未传 --account）」——哪怕巡检已经登录拿到了 token。
    # 现在把 CTX["token"] 带上：登录项（第 6 项）在主流程里先于第 8 项跑完，
    # 但第 5 项排在第 6 项前面，所以这里传了 token 才算真验到鉴权接口。
    status, ms, data, _ = fetch(
        f"/api/products/pricing-suggest?categoryId={category_id}&campusId={campus_id}",
        token=CTX.get("token"),
    )
    if status == 401:
        if not CTX.get("token") and campus_id:
            # 没传账号时先不判失败：无 token 的 401 是预期语义，提示用户补 --account 即可
            return WARN, "需要登录（未传 --account）", ms
        return FAIL, f"已登录仍 401（token 无效？）", ms
    if status != 200:
        return FAIL, f"HTTP {status}（发布页会拿不到建议价，但不该阻断发布）", ms
    body = (data or {}).get("data") or {}
    if body.get("suggested") is None:
        reason = body.get("reason", "SAMPLE_TOO_SMALL")
        return PASS, f"接口正常，suggested=null（{reason}，样本不足属正常）", ms
    return PASS, f"建议价 ¥{body['suggested']}（{body.get('low')}–{body.get('high')}，{body.get('sampleSize')} 条样本）", ms


def check_login(account, password):
    if not account or not password:
        return WARN, "未提供 --account/--password，跳过", 0.0
    status, ms, data = post_json("/api/auth/login", {"account": account, "password": password})
    if status != 200:
        return FAIL, f"HTTP {status}：{(data or {}).get('msg', '')[:60]}", ms
    token = ((data or {}).get("data") or {}).get("token")
    if not token:
        return FAIL, "200 但没返回 token", ms
    CTX["token"] = token
    return PASS, f"登录成功，{ms:.0f}ms（bcrypt 约 100ms 属正常）", ms


def check_spa():
    status, ms, text, ctype = fetch("/", raw=True)
    if status != 200:
        return FAIL, f"HTTP {status}", ms
    if "html" not in (ctype or "").lower():
        return FAIL, f"Content-Type={ctype}（不是 HTML 壳）", ms
    if "<div id=\"app\"" not in text and "<script" not in text:
        return WARN, "200 且是 HTML，但不像 vite 产物（检查 dist 是否投放正确）", ms
    return PASS, f"{len(text)} 字节", ms


def check_uploads():
    """抽一条已有商品的图验 /uploads/ 反代。没有图就跳过，不算失败。"""
    status, ms, data, _ = fetch("/api/products?page=1&pageSize=5")
    items = ((data or {}).get("data") or {}).get("list") or []
    url = None
    for p in items:
        # 2026-12-17 实测：列表接口的字段名是 coverUrl（不是 images/imageUrls），
        # 旧写法永远取不到 URL，每次都 WARN「前 5 条商品都没有图」——实际 1023 有图。
        cover = p.get("coverUrl") or p.get("coverImage") or ""
        imgs = p.get("images") or p.get("imageUrls") or []
        candidates = [cover] if isinstance(cover, str) and cover else []
        if isinstance(imgs, list):
            for first in imgs:
                candidates.append(first if isinstance(first, str) else (first or {}).get("url"))
        for cand in candidates:
            if cand and "/uploads/" in cand:
                url = cand
                break
        if url:
            break
    if not url:
        if any(isinstance(p.get("coverUrl"), str) and p.get("coverUrl") for p in items):
            # 有图但都是 /static/demo 的静态图 —— 验证静态图也能取
            cover = next(p["coverUrl"] for p in items if p.get("coverUrl"))
            path = cover if cover.startswith("/") else "/" + cover.split("/", 3)[-1]
        else:
            return WARN, "前 5 条商品都没有图，无法验证 /uploads/ 反代", ms
    else:
        path = url if url.startswith("/") else "/" + url.split("/", 3)[-1]
    st, ms2, text, ctype = fetch(path, raw=True)
    if st == 200:
        return PASS, f"{path[:40]} 可取（{ctype}）", ms2
    if st == 404:
        return FAIL, f"{path[:40]} 404 —— /uploads/ 反代或文件丢失", ms2
    return WARN, f"{path[:40]} HTTP {st}", ms2


# ------------------------------------------------------------------ 主流程

def main():
    ap = argparse.ArgumentParser(description="校易集 CampusSwap 线上巡检（只读）")
    ap.add_argument("--base", default="http://127.0.0.1")
    ap.add_argument("--account", default=None, help="可选：用于验登录与鉴权接口")
    ap.add_argument("--password", default=None)
    ap.add_argument("--timeout", type=float, default=10.0)
    ap.add_argument("--quiet", action="store_true", help="只打印结论与汇总")
    ap.add_argument("--md", action="store_true", help="输出 markdown 表格")
    args = ap.parse_args()

    CTX["base"] = args.base.rstrip("/")
    CTX["timeout"] = args.timeout
    CTX["ssl"] = build_ssl()

    print()
    print("校易集 CampusSwap · 线上巡检（只读）")
    print(f"目标：{CTX['base']}")
    print(f"时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("-" * 72)

    results = []
    t_start = time.perf_counter()

    # 先探活，完全不可达就直接退出，后面 7 项不用等超时
    st, ms, data, _ = fetch("/health")
    if st == 0:
        print("")
        print(f"  [FAIL] 服务不可达：{data.get('error', '')[:100]}")
        print("  可能是：服务器关着 / 安全组没放行 / nginx 没起")
        print("  先 `systemctl status nginx campusswap` 看服务状态")
        return 2

    results.append(("1. /health 返回 JSON",) + check_health())

    # 后面几项需要 id
    status, _, data, _ = fetch("/api/campuses")
    camps = (data or {}).get("data") or []
    campus_id = camps[0].get("id", 1) if camps else 1
    results.append(("2. 校区数据",) + check_campuses())

    status, _, data, _ = fetch("/api/categories")
    cats = (data or {}).get("data") or []
    subs = [c for c in cats if c.get("parentId")]
    category_id = subs[0]["id"] if subs else None
    results.append(("3. 类目数据",) + check_categories())

    results.append(("4. 商品列表",) + check_products())
    # 2026-12-17：登录（第 6 项）先跑，拿到 token 后第 5 项定价接口才能带 token 验真；
    # 报告里的编号顺序不变，只是执行顺序对调。
    login_result = check_login(args.account, args.password)
    results.append(("5. 定价接口",) + check_pricing(campus_id, category_id))
    results.append(("6. 登录接口",) + login_result)
    results.append(("7. 前端 SPA 壳",) + check_spa())
    results.append(("8. 图片反代",) + check_uploads())

    if not args.quiet:
        print()
        for name, level, detail, ms in results:
            mark = {"PASS": " OK ", "WARN": "WARN", "FAIL": "FAIL"}[level]
            print(f"  [{mark}] {name:<20} {detail}")

    total_ms = (time.perf_counter() - t_start) * 1000
    passed = sum(1 for r in results if r[1] == PASS)
    warned = sum(1 for r in results if r[1] == WARN)
    failed = sum(1 for r in results if r[1] == FAIL)

    print()
    print("-" * 72)
    verdict = "可演示" if failed == 0 and warned <= 1 else ("需处理" if failed == 0 else "不可演示")
    print(f"  结论：{verdict}　通过 {passed} / 警示 {warned} / 失败 {failed}　总耗时 {total_ms:.0f}ms")
    if failed:
        print("  失败项就是演示会翻车的地方，先修再上台。")
    elif warned:
        print("  有警示项：不阻断演示，但值得在开场前看一眼。")

    if args.md:
        print()
        print("<!-- 可直接贴进 docs/beta/daily/MMDD.md -->")
        print()
        print("| # | 检查项 | 结果 | 详情 |")
        print("|---|---|---|---|")
        for name, level, detail, ms in results:
            print(f"| {name.split('.')[0]} | {name.split('. ', 1)[-1]} | {level} | {detail} |")

    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
