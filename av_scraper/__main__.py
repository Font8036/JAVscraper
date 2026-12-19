"""入口：不带参数启动图形界面，带参数走命令行。

    python -m av_scraper                    图形界面
    python -m av_scraper scan D:\\videos     命令行（见 cli.py）
    python -m av_scraper --help             命令行用法

这样既保住"双击就用"的老路径，又让同一个包能在终端里批量跑。

核心版/完整版和 CLI 版一样按**控制台子系统**打包（`-c` / console=True）：
从终端起时 Windows 在创建进程时就把它挂到那个终端（Windows Terminal 的
ConPTY 或 conhost）上——带参数 → 输出直接进当前页签，shell 等进程退出、
退出码可用。

    血泪史（2026-12-19，Win11 26H2）：早先这两个版本是窗口化打包（`-w`），
    想靠运行时 AttachConsole(-1) 挂回父控制台。普通用户令牌下它返回 0、
    GetLastError=5（ACCESS_DENIED），怎么试都挂不上（DSH 沙箱的受限令牌里
    反而能挂上，误判了好几轮）；窗口化 exe 的 std 流也是 None，CLI 一写就崩。
    控制台子系统进程天然就有控制台、天然有 std 流，不需要 attach。
    唯一的副作用：不带参数直接从 Explorer 双击时，系统会先带出一个终端
    窗口——`_gui_handoff_on_console()` 把它还回去（见下）。

无参 → GUI：
- Explorer 双击（带出来的全新控制台只有自己一个客户端）→ FreeConsole 让
  那个终端窗口自己关掉，GUI 留在本进程继续；
- 在终端里敲无参 exe（控制台和 shell 共享）→ 起一个后台脱离的 GUI 子进程，
  自己退出——提示符立刻回来；
- 源码 `python run.py` 不打包、不折腾，维持原样（阻塞终端直到 GUI 关闭）。
"""

from __future__ import annotations

import sys
from collections.abc import Sequence


def _enable_dpi_awareness() -> None:
    """在创建 Tk 之前声明进程 DPI 感知。

    - 未声明：Windows 把整个窗口从逻辑像素拉伸到物理像素，字体和图标都模糊
    - 声明后：tkinter 直接用物理像素渲染，字体和图标都清晰

    注意：必须在 `tk.Tk()` 之前调用，否则无效。
    """
    if sys.platform != "win32":
        return

    try:
        # Windows 8.1+：Per-Monitor DPI aware（多显示器各自缩放）
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
        return
    except Exception:
        pass

    try:
        # Windows Vista+：System DPI aware（跟主显示器缩放）
        import ctypes
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def launch_gui() -> None:
    """启动图形界面。Tk 相关的东西都在这条路径上，命令行不会碰。"""
    from .gui.app import App
    from .paths import config_path

    App(config_path()).mainloop()


def _console_log(msg: str) -> None:
    """往 log\\cli_console.log 追加一行（GUI 交接失败时的排查日志）。"""
    try:
        from datetime import datetime

        from .paths import log_dir
        with (log_dir() / "cli_console.log").open("a", encoding="utf-8") as f:
            f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}\n")
    except Exception:
        pass


def _gui_handoff_on_console() -> bool:
    """控制台子系统构建的无参（GUI）路径：把控制台还回去。

    返回 True = GUI 已交给子进程，调用方直接退出（终端里敲无参 exe →
    提示符立刻回来）；False = 在本进程继续跑 GUI。

    三种情形：
    - 没有控制台（本来就没有）：直接跑 GUI；
    - 控制台是 Explorer 双击带来、只有自己一个客户端（GetConsoleProcessList
      数 == 1）：FreeConsole 让那个终端窗口自己关掉，GUI 在本进程继续；
    - 控制台和 shell 共享（数 > 1，在终端里敲的）：后台起一个脱离的 GUI
      子进程（环境变量打标防递归），自己退出 → 提示符回来。

    非冻结（源码 `python run.py`）不动，维持原来阻塞终端的老行为。
    """
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        return False
    import os
    if os.environ.get("JAVSCRAPER_GUI_CHILD") == "1":
        return False
    try:
        import ctypes
        import subprocess

        k32 = ctypes.windll.kernel32
        if not k32.GetConsoleWindow():
            return False
        arr = (ctypes.c_uint32 * 16)()
        n = k32.GetConsoleProcessList(arr, 16)
        if n <= 1:
            # 全新控制台（Explorer 双击带出来的）：最后一个客户端脱离，
            # 窗口随之关闭；GUI 留在本进程继续。
            k32.FreeConsole()
            return False
        env = os.environ.copy()
        env["JAVSCRAPER_GUI_CHILD"] = "1"
        subprocess.Popen(
            [sys.executable], env=env, close_fds=True,
            creationflags=getattr(subprocess, "DETACHED_PROCESS", 0)
            | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL)
        return True
    except Exception as e:
        _console_log(f"gui-handoff failed: {type(e).__name__}: {e}")
        return False


def main(argv: Sequence[str] | None = None) -> int:
    """返回进程退出码：0 成功，非 0 见 cli.py 的 EXIT_* 。"""
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        # 双击 exe / 终端里敲无参 exe / python run.py：图形界面
        if _gui_handoff_on_console():
            return 0
        _enable_dpi_awareness()
        launch_gui()
        return 0

    from .cli import run
    return run(argv)


if __name__ == "__main__":
    raise SystemExit(main())
