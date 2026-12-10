"""对话框工具：关于窗口、检查更新、模态输入框（ask_string）。"""

from __future__ import annotations

import json
import sys
import threading
import tkinter as tk
import urllib.request
import webbrowser
from pathlib import Path
from tkinter import messagebox, ttk

from .. import __version__
from .common import center_and_show, set_window_icon

_GITHUB_REPO = "Font8036/JAVscraper"
_GITHUB_URL = f"https://github.com/{_GITHUB_REPO}"
_RELEASE_API = f"https://api.github.com/repos/{_GITHUB_REPO}/releases/latest"


def _parse_version(s: str) -> tuple[int, ...]:
    """把 "1.2.3" 转成 (1, 2, 3)。宽容处理 v 前缀和 -beta 后缀。"""
    s = s.strip().lstrip("vV")
    # 去掉 -beta / +build 之类
    for sep in ("-", "+"):
        if sep in s:
            s = s.split(sep, 1)[0]
    parts = s.split(".")
    out: list[int] = []
    for p in parts:
        try:
            out.append(int(p))
        except ValueError:
            out.append(0)
    return tuple(out)


def is_newer(remote: str, local: str) -> bool:
    return _parse_version(remote) > _parse_version(local)


def fetch_latest_release() -> dict | None:
    """请求 GitHub API。成功返回 dict，失败返回 None。"""
    try:
        req = urllib.request.Request(
            _RELEASE_API,
            headers={
                "User-Agent": f"JAVscraper/{__version__}",
                "Accept": "application/vnd.github+json",
            },
        )
        with urllib.request.urlopen(req, timeout=8) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None

def _load_about_icon(size: int = 96):
    """加载关于窗口顶部的大图（纯 Tkinter 实现，无第三方依赖）。"""
    try:
        if getattr(sys, "frozen", False):
            base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
            icon_png = base / "assets" / "icon.png"
        else:
            icon_png = (Path(__file__).resolve().parent.parent.parent
                        / "assets" / "icon.png")

        if not icon_png.exists():
            return None

        from tkinter import PhotoImage
        img = PhotoImage(file=str(icon_png))

        # 如果原图比目标尺寸大，用整数倍缩小
        if img.width() > size:
            # 计算缩小比例，例如原图 256，目标 96，factor = 2
            factor = max(1, img.width() // size)
            img = img.subsample(factor, factor)

        return img
    except Exception:
        return None

def show_about(parent, plugins=None):
    win = tk.Toplevel(parent)
    # 关键：先隐藏，布局完再显示
    win.withdraw()

    win.title("关于 JAVscraper")
    win.resizable(False, False)
    set_window_icon(win)

    frame = ttk.Frame(win, padding=20)
    frame.pack(fill="both", expand=True)

    # ---------- 顶部大图标（居中）----------
    icon_img = _load_about_icon(256)
    if icon_img is not None:
        icon_label = ttk.Label(frame, image=icon_img)
        icon_label.image = icon_img  # type: ignore # 防止被 GC 回收
        icon_label.pack(pady=(0, 12))

    # ---------- 标题 ----------
    ttk.Label(frame, text="JAVscraper",
              font=("", 16, "bold")).pack()

    # 版本号（调整了下方间距，给版权信息留位置）
    ttk.Label(frame, text=f"版本 {__version__}",
              foreground="#666").pack(pady=(2, 4))

    # ---------- 新增：版权信息 ----------
    ttk.Label(
        frame, text="Copyright (c) [2026] [Font8036]",
        foreground="#999", font=("", 9)
    ).pack(pady=(0, 12))

    # ---------- 简介 ----------
    ttk.Label(
        frame,
        text="文件名刮削与整理工具\n从文件名提取标准代码，批量移动 / 重命名文件。",
        justify="center",
    ).pack(pady=(0, 12))

    # ---------- GitHub 链接与问题反馈 ----------
    link_frame = ttk.Frame(frame)
    link_frame.pack()

    # 仓库链接
    repo_link = tk.Label(link_frame, text="GitHub 仓库",
                         foreground="#0a58ca", cursor="hand2")
    repo_link.pack(side="left")
    repo_link.bind("<Button-1>", lambda _e: webbrowser.open(_GITHUB_URL))

    # 分隔符
    ttk.Label(link_frame, text="  |  ", foreground="#ccc").pack(side="left")

    # 新增：问题反馈链接
    issue_link = tk.Label(link_frame, text="问题反馈",
                          foreground="#0a58ca", cursor="hand2")
    issue_link.pack(side="left")
    issue_link.bind("<Button-1>", lambda _e: webbrowser.open(f"{_GITHUB_URL}/issues"))

    # ---------- 已加载插件 ----------
    if plugins:
        ttk.Separator(frame, orient="horizontal").pack(
            fill="x", pady=12)
        ttk.Label(frame, text="已加载的插件：",
                  foreground="#666").pack(anchor="w")
        for name, version in plugins:
            ttk.Label(
                frame, text=f"  • {name} v{version}",
                foreground="#666",
            ).pack(anchor="w")

    # ---------- 环境 ----------
    ttk.Separator(frame, orient="horizontal").pack(fill="x", pady=12)
    env = (
        f"Python {sys.version.split()[0]}\n"
        f"Tkinter {tk.TkVersion}"
    )
    ttk.Label(frame, text=env, foreground="#666",
              justify="left").pack(anchor="w")

    # ---------- 按钮 ----------
    btns = ttk.Frame(frame)
    btns.pack(fill="x", pady=(16, 0))

    check_btn = ttk.Button(btns, text="检查更新")
    check_btn.pack(side="left")
    ttk.Button(btns, text="关闭", command=win.destroy).pack(side="right")

    status_var = tk.StringVar(value="")
    status_label = ttk.Label(frame, textvariable=status_var,
                             foreground="#666", wraplength=380)
    status_label.pack(anchor="w", pady=(8, 0))

    # ---------- 检查更新的逻辑 ----------
    def on_check() -> None:
        check_btn.configure(state="disabled")
        status_var.set("正在检查更新…")

        def worker() -> None:
            release = fetch_latest_release()
            win.after(0, lambda: done(release))

        def done(release) -> None:
            check_btn.configure(state="normal")
            if release is None:
                status_var.set("检查更新失败（网络不可用或被限流）。")
                return
            remote = str(release.get("tag_name", "")).lstrip("vV")
            if not remote:
                status_var.set("未获取到版本信息。")
                return
            if is_newer(remote, __version__):
                status_var.set(f"发现新版本：{remote}")
                notes = (release.get("body") or "").strip()
                html_url = release.get("html_url", _GITHUB_URL + "/releases")
                if messagebox.askyesno(
                    "发现新版本",
                    f"新版本 {remote} 已发布。\n\n"
                    f"{notes[:400]}\n\n"
                    "是否打开下载页面？",
                    parent=win,
                ):
                    webbrowser.open(html_url)
            else:
                status_var.set(f"已是最新版本（{__version__}）。")

        threading.Thread(target=worker, daemon=True).start()

    check_btn.configure(command=on_check)

    # ---------- 显示 + 居中 ----------
    center_and_show(win, parent)
    return win


# ---------- 模态输入框（simpledialog.askstring 的替代品） ----------


def _build_input_dialog(
    parent: tk.Misc,
    title: str,
    prompt: str,
    initialvalue: str = "",
) -> tuple[tk.Toplevel, ttk.Entry, list[str | None]]:
    """搭出输入框对话框（不居中、不 grab、不阻塞），返回 ``(win, entry, result)``。

    从 ``ask_string`` 里拆出来，单测可以直接构建并驱动回调断言，
    不必走 ``wait_window`` 的阻塞路径。
    """
    win = tk.Toplevel(parent)
    win.withdraw()                  # 先隐藏，center_and_show 定位后一次性显示，防闪现
    win.title(title)
    win.resizable(False, False)
    set_window_icon(win)

    frame = ttk.Frame(win, padding=(16, 12))
    frame.pack(fill="both", expand=True)

    ttk.Label(frame, text=prompt).pack(anchor="w")
    # Entry 的宽度单位是「平均字符宽」，不是像素；20 为用户拍板值。
    entry = ttk.Entry(frame, width=20)
    entry.pack(fill="x", pady=(8, 0))
    if initialvalue:
        entry.insert(0, initialvalue)

    # 用列表当可变盒子：on_ok 写入，ask_string 在 wait_window 返回后读取
    result: list[str | None] = [None]

    def on_ok() -> None:
        result[0] = entry.get()
        win.destroy()

    btns = ttk.Frame(frame)
    btns.pack(fill="x", pady=(14, 0))
    # 一左一右均分（与扩展名分组管理窗的按钮行同款）；确定在左、取消在右。
    # fill="x" expand=True 下两按钮各占一半，width 参数已无意义，不再写。
    ttk.Button(btns, text="确定", command=on_ok).pack(side="left", fill="x", expand=True, padx=(0, 5))
    ttk.Button(btns, text="取消", command=win.destroy).pack(side="right", fill="x", expand=True, padx=(5, 0))

    # Return 绑在 entry 上而不是窗口上：若焦点在按钮上按回车，
    # 只触发按钮自身的激活，避免「按钮 + 窗口绑定」双路触发 on_ok。
    entry.bind("<Return>", lambda _e: on_ok())
    win.bind("<Escape>", lambda _e: win.destroy())
    return win, entry, result


def ask_string(
    parent: tk.Misc,
    title: str,
    prompt: str,
    *,
    initialvalue: str = "",
) -> str | None:
    """模态输入框，替代 ``tkinter.simpledialog.askstring``。

    内置 simpledialog 的窗口没有应用图标、按钮是英文 OK / Cancel；
    这版走 ``set_window_icon`` + 中文「确定 / 取消」按钮，并居中到 parent。
    返回约定与 askstring 一致：确定时返回输入框文本（可能是空串），
    取消或关窗口时返回 ``None``。
    """
    win, entry, result = _build_input_dialog(parent, title, prompt, initialvalue)
    # transient / grab 必须在显示**之前**设好：它们是 Win32 层面的窗口操作，
    # deiconify 之后再设会触发原地重栈闪烁（用户实测弹窗抖两闪）。
    # 管理窗与 save_guard 都是这个路数——一切就绪再 deiconify。
    win.transient(parent)
    win.grab_set()
    center_and_show(win, parent)          # update_idletasks → geometry → deiconify
    entry.focus_set()
    if initialvalue:
        entry.selection_range(0, "end")   # 重命名场景：全选，直接敲字即替换
    win.wait_window()
    return result[0]
