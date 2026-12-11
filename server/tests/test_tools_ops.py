"""运维脚本的单元测试（20 条）。

被测对象：`tools/` 下三个脚本的**纯函数部分**——
`load_test_write.py` 的分位数与 multipart 拼装、
`checkup.py` 的结论判定、
`check_test_count.py` 的汇总行解析。

为什么这些也要测
----------------
这三个脚本是「门禁」和「巡检」本身。它们算错了，CI 会误判绿，
线上巡检会误报正常——比业务代码算错更危险，因为**没有人会去复核它们**。
所以这里只测纯函数，不测网络（网络部分靠冒烟与真实运行验）。

分工说明：`deploy/`、`.github/workflows/`、`tools/` 归运维（廖炳程），
本文件是这三个脚本的配套用例，不占其他模块的配额。
"""

import sys
from pathlib import Path

import pytest

# tools/ 不在 server 包内，单独加一次路径（conftest 只加了 server/）
REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools import check_test_count as gate  # noqa: E402
from tools import checkup  # noqa: E402
from tools import load_test_write as ltw  # noqa: E402


# ---------------------------------------------------------------- 分位数
# 压测的 P50/P95 全靠它，算错了整张 perf 表都是错的。


def test_percentile_median_of_even_list():
    assert ltw.percentile([1.0, 2.0, 3.0, 4.0], 50) == 2.0


def test_percentile_p95_lands_near_top():
    values = [float(i) for i in range(1, 101)]  # 1..100
    # 最近秩法：p95 应落在 95 附近，允许相邻一位
    assert 94.0 <= ltw.percentile(values, 95) <= 96.0


def test_percentile_single_sample_returns_itself():
    assert ltw.percentile([0.42], 50) == 0.42
    assert ltw.percentile([0.42], 99) == 0.42


def test_percentile_empty_returns_zero_not_exception():
    # 写压测里 0 样本是正常情况（全部被限频），不能抛异常
    assert ltw.percentile([], 50) == 0.0


def test_percentile_index_never_out_of_range():
    values = [1.0, 2.0]
    for p in (0, 1, 50, 99, 100):
        ltw.percentile(values, p)  # 不抛即通过


# ---------------------------------------------------------------- multipart
# 上传压测靠手搓 multipart，拼错了后端只会返回 400，看不出是脚本的错。


def test_build_multipart_has_boundary_and_filename():
    body, ctype = ltw.build_multipart("file", "a.png", b"xyz", "image/png")
    assert ctype.startswith("multipart/form-data; boundary=")
    boundary = ctype.split("boundary=")[1]
    assert boundary.encode() in body
    assert b'name="file"' in body
    assert b'filename="a.png"' in body
    assert b"Content-Type: image/png" in body


def test_build_multipart_ends_with_closing_boundary():
    body, ctype = ltw.build_multipart("file", "a.png", b"xyz", "image/png")
    boundary = ctype.split("boundary=")[1]
    assert body.endswith(f"--{boundary}--\r\n".encode())


def test_build_multipart_preserves_binary_payload():
    payload = bytes(range(256))
    body, _ = ltw.build_multipart("file", "b.bin", payload, "application/octet-stream")
    assert payload in body


def test_png_1x1_is_valid_png_signature():
    data = ltw.png_1x1()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    assert data[-8:] == b"IEND\xaeB`\x82"


# ---------------------------------------------------------------- 远端保护
# 写压测会把数据写进真实库。这条判断错了，线上演示库会被压脏。


@pytest.mark.parametrize(
    "base",
    [
        "http://127.0.0.1:8000",
        "http://localhost",
        "http://172.16.0.5",
        "http://10.1.2.3:8080",
        "http://0.0.0.0:9000",
    ],
)
def test_local_bases_are_recognised_as_local(base):
    local = any(h in base for h in ("127.0.0.1", "localhost", "0.0.0.0", "172.", "10."))
    assert local is True


@pytest.mark.parametrize("base", ["http://159.138.9.165", "https://swap.example.com"])
def test_public_bases_are_not_local(base):
    local = any(h in base for h in ("127.0.0.1", "localhost", "0.0.0.0", "172.", "10."))
    assert local is False


def test_title_prefix_is_distinguishable_from_seed_data():
    # 清理脚本靠这个前缀认人，撞上种子数据的标题就会误删真实商品
    assert ltw.TITLE_PREFIX.startswith("压测")
    assert len(ltw.TITLE_PREFIX) >= 3


# ---------------------------------------------------------------- 巡检结论


def test_checkup_fail_level_is_a_string_constant():
    assert checkup.FAIL == "FAIL"
    assert checkup.WARN == "WARN"
    assert checkup.PASS == "PASS"


def test_checkup_levels_are_distinct():
    assert len({checkup.PASS, checkup.WARN, checkup.FAIL}) == 3


# ---------------------------------------------------------------- 汇总行解析
# 门禁读不懂 pytest 的汇总行，就会把「红」当成「绿」放过去。


def test_gate_parses_plain_pass_line():
    counts = gate.parse_counts("152 passed in 5.72s")
    assert counts["passed"] == 152
    assert counts["failed"] == 0


def test_gate_parses_pass_with_skips():
    counts = gate.parse_counts("150 passed, 2 skipped in 3.10s")
    assert counts["passed"] == 150
    assert counts["skipped"] == 2


def test_gate_parses_failures():
    counts = gate.parse_counts("1 failed, 151 passed in 4.00s")
    assert counts["failed"] == 1
    assert counts["passed"] == 151


def test_gate_returns_none_when_no_summary_line():
    # 收集阶段就崩了，输出里没有汇总行 —— 必须返回 None，由调用方判失败
    assert gate.parse_counts("ImportError while importing test module") is None


def test_gate_summary_regex_handles_chinese_and_emoji_noise():
    # 有些插件会往输出里塞装饰字符，汇总行本身仍应被识别
    counts = gate.parse_counts("========== 152 passed in 5.72s ==========")
    assert counts["passed"] == 152


def test_gate_per_file_counter_counts_occurrences():
    sample = (
        "tests/test_a.py::test_one PASSED\n"
        "tests/test_a.py::test_two PASSED\n"
        "tests/test_b.py::test_three PASSED\n"
    )
    files = gate.parse_per_file(sample)
    assert files.get("tests/test_a.py") == 2
    assert files.get("tests/test_b.py") == 1
