"""av_scraper.__main__ 的单元测试（入口分发 + CLI 控制台保障）。

Win32 那半（AttachConsole / AllocConsole / CONOUT$ 重开）没法无头覆盖，
拆开来测：纯逻辑（CP→编码、分发顺序、流可用 no-op、有控制台 no-op、
无窗口关联重开探针、alloc 停顿）走单测；冻结 exe 的真机部分进手工清单
（打包 exe 从 cmd 跑 → 输出回同一终端、move 能确认、双击仍是 GUI）。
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


def test_ensure_console_streams_precedence(monkeypatch):
    """① std 流可用（从终端起——ConPTY 把管道句柄传给了子进程）：输出
    原路回终端，Win32 控制台一个不碰。真机背景：WT 里 attach 被拒
    （lasterr=5）只好 alloc 开新窗口——流闸门赶在 attach 之前拦住。"""
    kernel32 = ctypes.windll.kernel32
    calls: list[str] = []
    monkeypatch.setattr(
        kernel32, "GetConsoleWindow", lambda: calls.append("gw") or 0)
    monkeypatch.setattr(
        kernel32, "AttachConsole", lambda _pid: calls.append("attach") or 0)
    monkeypatch.setattr(
        kernel32, "AllocConsole", lambda: calls.append("alloc") or 1)
    out, err = sys.stdout, sys.stderr
    assert entry._ensure_console_for_cli() is False
    assert sys.stdout is out and sys.stderr is err
    assert calls == []


def test_ensure_console_noop_when_console_exists(monkeypatch):
    """② 流丢了但已有控制台窗口（GetConsoleWindow 非 0）：no-op，流
    不重开。流闸门在前，要把流置 None 才到得了这道。"""
    kernel32 = ctypes.windll.kernel32
    monkeypatch.setattr(kernel32, "GetConsoleWindow", lambda: 12345)
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)
    sin = sys.stdin
    assert entry._ensure_console_for_cli() is False
    assert sys.stdout is None and sys.stderr is None and sys.stdin is sin


def test_ensure_console_reopens_windowless_association(monkeypatch):
    """③ 无窗口控制台关联（ConPTY：GW=0、std 流 None）：CONOUT$ 重开即
    探针——关联在（重开成功）→ 输出经 conhost 回 WT 页签，attach 不该
    被碰到。"""
    kernel32 = ctypes.windll.kernel32
    monkeypatch.setattr(kernel32, "GetConsoleWindow", lambda: 0)
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)
    reopens: list[str] = []
    monkeypatch.setattr(entry, "_reopen_console_streams", reopens.append)
    monkeypatch.setattr(
        kernel32, "AttachConsole", lambda _pid: reopens.append("attach!") or 1)
    assert entry._ensure_console_for_cli() is False
    assert reopens and "attach!" not in reopens


def test_ensure_console_falls_through_to_attach(monkeypatch):
    """③ 重开抛（没有关联）→ 静默落 ④ AttachConsole，挂上后再重开。"""
    kernel32 = ctypes.windll.kernel32
    monkeypatch.setattr(kernel32, "GetConsoleWindow", lambda: 0)
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)
    n = {"count": 0}

    def fake_reopen(enc):
        n["count"] += 1
        if n["count"] == 1:      # ③ 探针：无关联，open 抛
            raise OSError(2, "no such file")

    monkeypatch.setattr(entry, "_reopen_console_streams", fake_reopen)
    monkeypatch.setattr(kernel32, "AttachConsole", lambda _pid: 1)
    assert entry._ensure_console_for_cli() is False
    assert n["count"] == 2        # ③ 探针抛 → ④ attach 后重开
