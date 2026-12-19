"""av_scraper.__main__ 的单元测试（入口分发 + 控制台子系统构建的 GUI 交接）。

Win32 那半（GetConsoleWindow / GetConsoleProcessList / FreeConsole /
subprocess.Popen）没法无头覆盖，拆开测纯逻辑：分发（无参 GUI / 有参 CLI）、
未冻结不动、无控制台直接跑、全新控制台 FreeConsole、共享控制台起子进程、
环境变量防递归。冻结 exe 的真机部分进手工清单（终端带参数 → 输出回同一
终端；Explorer 双击 → GUI 出来；终端无参 → 提示符回来 + GUI）。
"""

from __future__ import annotations

import ctypes
import subprocess
import sys

from av_scraper import __main__ as entry
from av_scraper import cli


def test_no_args_launches_gui(monkeypatch):
    """无参数：老的图形界面路径，不碰 CLI。"""
    calls = []
    monkeypatch.setattr(entry, "launch_gui", lambda: calls.append("gui"))
    monkeypatch.setattr(entry, "_enable_dpi_awareness", lambda: None)
    monkeypatch.setattr(entry, "_gui_handoff_on_console", lambda: False)
    monkeypatch.setattr(
        cli, "run", lambda argv, **kw: calls.append("cli") or 0)
    assert entry.main([]) == 0
    assert calls == ["gui"]


def test_args_run_cli(monkeypatch):
    """有参数：直接交给 cli.run，退出码原样传出。"""
    seen: list[list[str]] = []

    def fake_run(argv, **kw):
        seen.append(list(argv))
        return 3

    monkeypatch.setattr(cli, "run", fake_run)
    assert entry.main(["-V"]) == 3
    assert seen == [["-V"]]


def test_gui_handoff_skips_when_not_frozen(monkeypatch):
    """源码跑（没有 frozen 标记）不交接：维持阻塞终端的老行为。"""
    monkeypatch.delenv("JAVSCRAPER_GUI_CHILD", raising=False)
    assert getattr(sys, "frozen", None) is None
    assert entry._gui_handoff_on_console() is False


def _fake_kernel32(monkeypatch, *, hwnd: int, n: int, calls: list[str]):
    kernel32 = ctypes.windll.kernel32
    monkeypatch.setattr(kernel32, "GetConsoleWindow", lambda: hwnd)
    monkeypatch.setattr(
        kernel32, "GetConsoleProcessList",
        lambda arr, size: calls.append("list") or n)
    monkeypatch.setattr(
        kernel32, "FreeConsole", lambda: calls.append("free") or 1)
    return kernel32


def test_gui_handoff_no_console_runs_in_process(monkeypatch):
    """没有控制台（GetConsoleWindow=0）：什么都不做，本进程继续 GUI。"""
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.delenv("JAVSCRAPER_GUI_CHILD", raising=False)
    calls: list[str] = []
    _fake_kernel32(monkeypatch, hwnd=0, n=0, calls=calls)
    assert entry._gui_handoff_on_console() is False
    assert calls == []


def test_gui_handoff_fresh_console_frees_it(monkeypatch):
    """Explorer 双击：控制台只有自己一个客户端 → FreeConsole，GUI 留本进程。"""
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.delenv("JAVSCRAPER_GUI_CHILD", raising=False)
    calls: list[str] = []
    _fake_kernel32(monkeypatch, hwnd=12345, n=1, calls=calls)
    assert entry._gui_handoff_on_console() is False
    assert calls == ["list", "free"]


def test_gui_handoff_shared_console_spawns_gui_child(monkeypatch):
    """终端里敲无参 exe：控制台和 shell 共享 → 起后台子进程，自己退出。"""
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.delenv("JAVSCRAPER_GUI_CHILD", raising=False)
    calls: list[str] = []
    _fake_kernel32(monkeypatch, hwnd=12345, n=2, calls=calls)
    spawned: list[tuple] = []
    monkeypatch.setattr(
        subprocess, "Popen",
        lambda args, **kw: spawned.append((args, kw)) or object())
    assert entry._gui_handoff_on_console() is True
    assert calls == ["list"]          # 不 FreeConsole
    assert len(spawned) == 1
    args, kw = spawned[0]
    assert args == [sys.executable]
    assert kw["env"]["JAVSCRAPER_GUI_CHILD"] == "1"
    # 脱离控制台 + 新进程组
    assert kw["creationflags"] & subprocess.DETACHED_PROCESS
    assert kw["creationflags"] & subprocess.CREATE_NEW_PROCESS_GROUP


def test_gui_handoff_child_marker_skips(monkeypatch):
    """后台 GUI 子进程带着标记：不再递归交接，直接进 GUI。"""
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setenv("JAVSCRAPER_GUI_CHILD", "1")
    calls: list[str] = []
    _fake_kernel32(monkeypatch, hwnd=12345, n=2, calls=calls)
    assert entry._gui_handoff_on_console() is False
    assert calls == []
