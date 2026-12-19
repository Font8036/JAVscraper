"""av_scraper.__main__ 的单元测试（入口分发 + CLI 控制台保障）。

Win32 那半（AttachConsole / AllocConsole / CONOUT$ 重开）没法无头覆盖，
拆开来测：纯逻辑（CP→编码、分发顺序、有控制台 no-op、alloc 停顿）走
单测；冻结 exe 的真机部分进手工清单（打包 exe 从 cmd 跑 → 输出回同一
终端、move 能确认、双击仍是 GUI）。
"""

from __future__ import annotations

import ctypes
import sys

from av_scraper import __main__ as entry
from av_scraper import cli


def test_no_args_launches_gui(monkeypatch):
    """无参数：老的图形界面路径，不碰 CLI。"""
    calls = []
    monkeypatch.setattr(entry, "launch_gui", lambda: calls.append("gui"))
    monkeypatch.setattr(entry, "_enable_dpi_awareness", lambda: None)
    monkeypatch.setattr(
        cli, "run", lambda argv, **kw: calls.append("cli") or 0)
    assert entry.main([]) == 0
    assert calls == ["gui"]


def test_args_run_cli_after_console_helper(monkeypatch):
    """有参数：助手先跑、cli.run 后跑——Console 构造时才解析 sys.stdout，
    顺序不能反；退出码原样传出。"""
    calls = []
    monkeypatch.setattr(
        entry, "_ensure_console_for_cli",
        lambda: calls.append("console") or False)

    def fake_run(argv, **kw):
        calls.append(f"run:{argv[0]}")
        return 3

    monkeypatch.setattr(cli, "run", fake_run)
    assert entry.main(["-V"]) == 3
    assert calls == ["console", "run:-V"]


def test_alloc_console_pauses_for_key(monkeypatch):
    """AllocConsole 路径：退出前按回车留输出；attach / no-op 路径不停顿。"""
    monkeypatch.setattr(cli, "run", lambda argv, **kw: 0)
    reads: list[int] = []
    writes: list[str] = []

    class FakeStdin:
        def read(self, n=-1):
            reads.append(n)
            return ""

    class FakeStdout:
        def write(self, s):
            writes.append(s)

        def flush(self):
            pass

    monkeypatch.setattr(sys, "stdin", FakeStdin())
    monkeypatch.setattr(sys, "stdout", FakeStdout())

    monkeypatch.setattr(entry, "_ensure_console_for_cli", lambda: True)
    assert entry.main(["scan"]) == 0
    assert reads == [1]
    assert writes and "回车" in writes[0]

    reads.clear()
    writes.clear()
    monkeypatch.setattr(entry, "_ensure_console_for_cli", lambda: False)
    assert entry.main(["scan"]) == 0
    assert reads == [] and writes == []


def test_encoding_for_cp():
    """码表→编码：65001 特判，已知的 cpNNNN 直用，未知落 mbcs。"""
    assert entry._encoding_for_cp(65001) == "utf-8"
    assert entry._encoding_for_cp(936) == "cp936"
    assert entry._encoding_for_cp(1252) == "cp1252"
    assert entry._encoding_for_cp(0) == "mbcs"
    assert entry._encoding_for_cp(999999) == "mbcs"


def test_ensure_console_noop_when_console_exists(monkeypatch):
    """已有控制台（源码跑的正常情形）：GetConsoleWindow 非 0 → no-op，
    三个流都不碰。"""
    kernel32 = ctypes.windll.kernel32
    monkeypatch.setattr(kernel32, "GetConsoleWindow", lambda: 12345)
    out, err, sin = sys.stdout, sys.stderr, sys.stdin
    assert entry._ensure_console_for_cli() is False
    assert sys.stdout is out and sys.stderr is err and sys.stdin is sin