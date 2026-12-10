"""Jellyfin 进度文案的格式化测试（不创建窗口）。

``_format_progress`` 是 tab.py 里的纯函数，负责 Stopwatch 前缀中
「n/total（p%）」那一段：百分比保留两位小数、全角括号——与核心扫描页的
「扫描中 n/m（x%）」同款风格，跟 Stopwatch 追加的耗时半角括号区分开。

进度计数本身来自 ``as_completed`` 的完成顺序（天然单调递增），见
``_nfo_worker``；那部分是标准库行为 + 要真线程池才跑起来，不在这里单测。
"""

from __future__ import annotations

import importlib


def _fmt():
    # import 放在函数里：tab.py 模块级会拉 tkinter / widgets（只 import，不建窗口）
    return getattr(importlib.import_module("jellyfin_nfo.tab"), "_format_progress")


def test_format_progress_keeps_two_decimals():
    fmt = _fmt()
    # 1234/3071 = 40.1823…% → 两位小数
    assert fmt(1234, 3071) == "1234/3071（40.18%）"


def test_format_progress_boundary_values():
    fmt = _fmt()
    assert fmt(0, 10) == "0/10（0.00%）"
    assert fmt(5, 10) == "5/10（50.00%）"
    assert fmt(10, 10) == "10/10（100.00%）"


def test_format_progress_rounding():
    fmt = _fmt()
    assert fmt(1, 3) == "1/3（33.33%）"
    assert fmt(2, 3) == "2/3（66.67%）"


def test_format_progress_zero_total_degrades():
    fmt = _fmt()
    # 正常不会发生（没有文件夹 / 任务就不发进度事件），但守卫不该崩
    assert fmt(0, 0) == "0/0"