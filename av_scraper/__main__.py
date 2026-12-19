"""入口：不带参数启动图形界面，带参数走命令行。

    python -m av_scraper                    图形界面
    python -m av_scraper scan D:\\videos     命令行（见 cli.py）
    python -m av_scraper --help             命令行用法

这样既保住"双击就用"的老路径，又让同一个包能在终端里批量跑。

核心版/完整版是窗口化打包（-w）：从终端起时控制台关联不一定在
（GetConsoleWindow 可能是 0），但 std 流往往已经能用——终端把管道
句柄传给了子进程。所以 CLI 路径先用 `_ensure_console_for_cli()` 保障：
流可用就原样用；无窗口控制台关联（WT/ConPTY）→ 重开 CONOUT$；流丢了
又没关联 → AttachConsole 挂父控制台，挂不上就 AllocConsole 开新窗口
（退出前按回车留输出）。CLI 版（run_cli.py）是 -c 打包、永远有控制台，
这套全程 no-op。
"""

from __future__ import annotations

import codecs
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


# ---------------------------------------------------------------------------
# CLI 路径的控制台保障（窗口化 exe 才有意义）
# ---------------------------------------------------------------------------

def _encoding_for_cp(cp: int) -> str:
    """控制台输出码表 → Python 编码名（重开 CONOUT$/CONIN$ 用）。"""
    if cp == 65001:
        return "utf-8"
    if cp:
        try:
            codecs.lookup(f"cp{cp}")     # cp936 / cp1252 …
            return f"cp{cp}"
        except LookupError:
            pass
    return "mbcs"                        # 兜底：ANSI 代码页（zh-CN 下就是 gbk）


def _reopen_console_streams(encoding: str) -> None:
    """把三个流重开到 CONOUT$/CONIN$ 上。

    两个探针实测踩过的坑：
    - 别再套一层 TextIOWrapper——open() 给了 encoding 就是文本流，
      双层包装会让内层收到 bytes 报 TypeError；
    - open() 没有 line_buffering 参数（那是 TextIOWrapper 的参数）——
      传了直接 TypeError，被上层 except 吞掉、重开整个失效。控制台
      本来就自动行缓冲，不用传。
    """
    sys.stdin = open("CONIN$", encoding=encoding, errors="replace")
    sys.stdout = open("CONOUT$", "w", encoding=encoding, errors="replace")
    sys.stderr = open("CONOUT$", "w", encoding=encoding, errors="replace")


def _console_log(msg: str) -> None:
    """往 log\\cli_console.log 追加一行（控制台保障的排查日志）。"""
    try:
        from datetime import datetime

        from .paths import log_dir
        with (log_dir() / "cli_console.log").open("a", encoding="utf-8") as f:
            f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}\n")
    except Exception:
        pass


def _ensure_console_for_cli() -> bool:
    """CLI 路径开工前保障控制台；返回 True 表示 AllocConsole 新开了一个。

    五道闸门，按"输出能回到哪里"从好到差排：

    ① std 流可用——从终端起（CI、DSH、cmd /c 重定向）：终端把管道句柄
       传给了子进程，输出顺着继承的句柄原路回终端，控制台一个不碰。
    ② 已有控制台窗口——源码跑、CLI 版（-c 打包）：no-op。
    ③ 无窗口控制台关联——ConPTY（Windows Terminal）：conhost 把关联
       传给了窗口化子进程（关联继承不看子系统），但 std 句柄是 NULL
       （CPython → None）、控制台又没有窗口（GetConsoleWindow 看不见）。
       重开 CONOUT$ 即探针：关联在 → 重开成功，输出经 conhost 回 WT
       页签；不在（open 抛）→ 落 ④⑤。真机实测（2026-12-19，WT 托管
       PS）：GW=0、attach 被拒 lasterr=5、std 流 None——正是 ③ 的领域。
    ④ AttachConsole(-1) 挂父控制台：重开 CONOUT$/CONIN$，输出回原始终端、
       确认提问能打字。
    ⑤ 挂不上（父进程没有控制台：快捷方式带参 / 计划任务 / 双击）：
       AllocConsole 开新窗口 + 码表设 65001，调用方退出前按回车留输出
       （否则窗口随进程消失）。

    Win32 部分一律尽力而为（失败返回 False，维持旧行为）。
    """
    if sys.platform != "win32":
        return False
    if sys.stdout is not None and sys.stderr is not None:
        # ① 流可用：输出原路回终端（WT 页签），不碰控制台。
        _console_log(f"path=streams enc={getattr(sys.stdout, 'encoding', '?')}")
        return False
    try:
        import ctypes
        k32 = ctypes.windll.kernel32
        hwnd = k32.GetConsoleWindow()
        _console_log(f"GetConsoleWindow={hwnd}")
        if hwnd:
            _console_log("path=noop（已有控制台）")
            return False
        # ③ 无窗口但可能有"无窗口控制台关联"（ConPTY）：CONOUT$ 重开即
        #    探针——关联在 → 重开成功，输出经 conhost 回 WT；不在 → 落 ④⑤。
        cp = k32.GetConsoleOutputCP()
        reopened = True
        try:
            _reopen_console_streams(_encoding_for_cp(cp))
        except Exception:
            reopened = False
        if reopened:
            _console_log(f"path=console-reopen cp={cp}")
            return False
        opened_new = False
        ok = k32.AttachConsole(-1)
        err = k32.GetLastError()
        _console_log(f"attach={ok} lasterr={err}")
        if not ok:
            a = k32.AllocConsole()
            cp = k32.SetConsoleOutputCP(65001)
            _console_log(f"alloc={a} setcp={cp}")
            if not a:
                _console_log("path=none（AllocConsole 失败）")
                return False
            opened_new = True
        _reopen_console_streams(_encoding_for_cp(k32.GetConsoleOutputCP()))
        _console_log(
            f"path={'alloc' if opened_new else 'attach'}"
            f" cp={k32.GetConsoleOutputCP()}"
        )
        return opened_new
    except Exception as e:
        _console_log(f"exception={type(e).__name__}: {e}")
        return False


def main(argv: Sequence[str] | None = None) -> int:
    """返回进程退出码：0 成功，非 0 见 cli.py 的 EXIT_* 。"""
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        # 双击 exe / python run.py：还是老的图形界面
        _enable_dpi_awareness()
        launch_gui()
        return 0

    # 窗口化 exe + 参数：先保障控制台再交给 CLI——Console 在构造时解析
    # sys.stdout 和 _is_interactive()，助手必须赶在 cli.run() 之前。
    opened_new = _ensure_console_for_cli()
    from .cli import run
    try:
        code = run(argv)
    finally:
        # AllocConsole 的窗口随进程消失：留一下输出（控制台行缓冲，
        # 所以"任意键"实际是回车）。放 finally 是因为 --help / -h / -V
        # 走 argparse 的 SystemExit——直接退出会跳过停顿，新窗口一闪
        # 就什么都看不到（真机实测）。SystemExit 停顿后照常传播，
        # 退出码不受影响。
        if opened_new:
            try:
                sys.stdout.write("\n按回车键继续…")
                sys.stdout.flush()
                ch = sys.stdin.read(1)
                _console_log(f"pause=read(1)->{ch!r}")
            except Exception as e:
                _console_log(f"pause={type(e).__name__}: {e}")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
