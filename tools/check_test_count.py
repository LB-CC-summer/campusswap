#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""校易集 CampusSwap —— 单元测试条数门禁

作者：廖炳程（3124004429）

要解决的问题
------------
`pytest` 只要有一条通过就退出码 0。有人为了「先让 CI 变绿」把一批用例
`@pytest.mark.skip` 掉、或者干脆删掉一个测试文件，CI 依然全绿，
但「≥165 条」这条硬指标已经悄悄破了。

这个脚本在 CI 里跑一次，把「条数」变成和「通过率」同等的门禁：

- 低于 `--min` 直接非零退出 → job 变红
- 被 skip / xfail 的用例单独计数并打印 —— 它们不算「已覆盖」
- 顺带报一句按文件的分布，博客写「关键模块」时可以直接引用

用法
----
    python tools/check_test_count.py --min 165

    # 想知道现在多少条，先不加门禁
    python tools/check_test_count.py --min 0

    # 本地看分布（会单独跑一次收集）
    python tools/check_test_count.py --min 165 --verbose

为什么不用 `pytest --co -q | wc -l`
----------------------------------
`--collect-only` 的计数包含被 skip 的用例，也不给原因。要判断
「这些条数是不是真的在跑」，必须读 pytest 的 report，这里用 `--json` 太依赖插件，
所以改成直接解析 `-q` 的汇总行 + `-rs` 的跳过原因，只用 pytest 本身。
"""

import argparse
import re
import subprocess
import sys
from pathlib import Path

# CI（Ubuntu）是 UTF-8，本地 Windows 控制台默认 GBK，
# 输出中文会直接抛 UnicodeEncodeError 把门禁脚本自己搞崩。
# 这里强制 stdout 用 utf-8 + replace，宁可显示成问号也不中断执行。
for stream in (sys.stdout, sys.stderr):
    try:
        stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


# pytest -q 的汇总行形态（不同版本略有差异，正则留冗余）：
#   152 passed in 5.72s
#   150 passed, 2 skipped in 3.10s
#   1 failed, 151 passed in 4.00s
SUMMARY = re.compile(
    r"(?:(?P<failed>\d+)\s+failed)?[, ]*"
    r"(?:(?P<passed>\d+)\s+passed)?[, ]*"
    r"(?:(?P<skipped>\d+)\s+skipped)?[, ]*"
    r"(?:(?P<xfailed>\d+)\s+xfailed)?[, ]*"
    r"(?:(?P<error>\d+)\s+error)?",
    re.IGNORECASE,
)

PER_FILE = re.compile(r"^(?P<file>[\w./\\-]+\.py)\s*[.:]{2}", re.MULTILINE)


def run_pytest(server_dir: Path):
    """跑一次 pytest，返回 (退出码, 输出)。"""
    cmd = [sys.executable, "-m", "pytest", "-q", "-rs", "--no-header", "-p", "no:cacheprovider"]
    proc = subprocess.run(
        cmd,
        cwd=str(server_dir),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def parse_counts(output: str):
    """从汇总行里抠出各类计数。找不到汇总行时返回 None。"""
    counts = {"passed": 0, "failed": 0, "skipped": 0, "xfailed": 0, "error": 0}
    found = False
    # 汇总行通常是最后几行里最像的那一行
    for line in reversed(output.strip().splitlines()):
        if re.search(r"\d+\s+(passed|failed|skipped|error|xpassed|xfailed)", line, re.I):
            for m in SUMMARY.finditer(line):
                for key in counts:
                    if m.group(key):
                        counts[key] = int(m.group(key))
                        found = True
            if found:
                break
    return counts if found else None


def parse_per_file(output: str):
    """统计每个测试文件出现了多少条结果行（-q 下一个点就是一条）。"""
    files = {}
    for m in PER_FILE.finditer(output):
        f = m.group("file").replace("\\", "/")
        files[f] = files.get(f, 0) + 1
    return files


def main():
    ap = argparse.ArgumentParser(description="单元测试条数门禁（CI 用）")
    ap.add_argument("--min", type=int, default=165, help="最低条数，低于则失败")
    ap.add_argument("--server-dir", default=None, help="server 目录，默认脚本上一级的 server/")
    ap.add_argument("--verbose", action="store_true", help="打印按文件的分布")
    args = ap.parse_args()

    server_dir = (
        Path(args.server_dir).resolve()
        if args.server_dir
        else (Path(__file__).resolve().parents[1] / "server")
    )
    if not (server_dir / "pytest.ini").exists() and not (server_dir / "tests").is_dir():
        print(f"[门禁] 找不到测试目录：{server_dir}")
        return 2

    print(f"[门禁] 运行测试：{server_dir}")
    code, output = run_pytest(server_dir)
    counts = parse_counts(output)

    # pytest 自己失败（收集错误、超时）时，输出里可能没有汇总行
    if counts is None:
        print("[门禁] 没读到 pytest 汇总行，按失败处理。最后 40 行：")
        for line in output.strip().splitlines()[-40:]:
            print("   " + line)
        return 2

    passed = counts["passed"]
    skipped = counts["skipped"]
    failed = counts["failed"] + counts["error"]

    print()
    print(f"[门禁] 通过 {passed} ｜ 跳过 {skipped} ｜ 失败 {failed} ｜ 标记 xfail {counts['xfailed']}")

    if args.verbose:
        files = parse_per_file(output)
        if files:
            print("[门禁] 按文件分布：")
            for f, n in sorted(files.items()):
                print(f"   {n:>4}  {f}")

    problems = []

    if code != 0 or failed > 0:
        problems.append(f"有 {failed} 条失败/错误（pytest 退出码 {code}）")

    if skipped > 0:
        problems.append(
            f"有 {skipped} 条被 skip —— 跳过不是通过，不算进覆盖条数"
            "（要临时停用请写明原因，且不影响门禁）"
        )

    if passed < args.min:
        problems.append(f"通过条数 {passed} < 门禁 {args.min}（缺 {args.min - passed} 条）")

    if problems:
        print()
        for p in problems:
            print(f"[门禁] [X] {p}")
        if passed < args.min and code == 0:
            print()
            print("[门禁] 提示：CI 全绿但条数不够，正是这道门禁要挡的情况。")
            print("       补用例，或经 PM 裁决后改 --min，别把断言删成恒真。")
        return 1

    print(f"[门禁] [OK] {passed} 条全部通过，达到门禁 {args.min} 条")
    return 0


if __name__ == "__main__":
    sys.exit(main())
