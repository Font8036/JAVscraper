"""ask_string 模态输入框（gui/dialogs.py）。

替代 tkinter.simpledialog.askstring——内置窗口没有应用图标、按钮是英文 OK / Cancel。
用例建一个真 Tk root（模块级夹具，withdraw 隐藏），只测构建层
``_build_input_dialog``：事件用 event_generate 同步驱动回调，
不走 ask_string 的阻塞 wait_window 路径，没有挂死风险。
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

import pytest

from av_scraper.gui.dialogs import _build_input_dialog


@pytest.fixture(scope="module")
def root():
    """模块级隐藏 Tk root：整个测试会话只闪一次，各用例共用。"""
    try:
        r = tk.Tk()
    except tk.TclError:
        pytest.skip("无 Tk 显示环境")
    r.withdraw()
    yield r
    r.destroy()


def _collect_button_texts(widget) -> list[str]:
    """递归收集窗口里所有 ttk.Button 的文字。"""
    out: list[str] = []
    for child in widget.winfo_children():
        if isinstance(child, ttk.Button):
            out.append(str(child.cget("text")))
        out.extend(_collect_button_texts(child))
    return out


class TestBuildInputDialog:
    def test_title_and_prefill(self, root):
        win, entry, _ = _build_input_dialog(root, "重命名", "请输入新名称：", initialvalue="旧名")
        try:
            assert win.title() == "重命名"
            assert entry.get() == "旧名"
        finally:
            win.destroy()

    def test_empty_initialvalue(self, root):
        win, entry, _ = _build_input_dialog(root, "新建分组", "请输入分组名称：")
        try:
            assert entry.get() == ""
        finally:
            win.destroy()

    def test_chinese_buttons(self, root):
        """钉住本次修复点：按钮是中文「确定 / 取消」，不是英文 OK / Cancel。"""
        win, _, _ = _build_input_dialog(root, "t", "p")
        try:
            assert sorted(_collect_button_texts(win)) == ["取消", "确定"]
        finally:
            win.destroy()

    def test_return_writes_result_and_destroys(self, root):
        win, entry, result = _build_input_dialog(root, "重命名", "p", initialvalue="新名")
        # 合成按键事件和真实按键一样，经「焦点窗口」派发（Tk 8.6 实测），
        # 而焦点只能落在已映射窗口里的控件上——所以先 deiconify（生产路径里
        # center_and_show 本来就会做这一步），再 focus_force 到绑定所在的 entry。
        win.deiconify()
        root.update()
        entry.focus_force()
        root.update()
        entry.event_generate("<Return>")   # on_ok 同步触发：写 result + 销毁窗口
        root.update()
        assert result[0] == "新名"
        assert not win.winfo_exists()

    def test_escape_cancels(self, root):
        win, _, result = _build_input_dialog(root, "重命名", "p")
        win.deiconify()                    # 同上：先映射，焦点才落得上
        root.update()
        win.focus_force()                  # Escape 绑在窗口上，焦点也得在窗口上
        root.update()
        win.event_generate("<Escape>")     # 取消约定：result 保持 None + 窗口销毁
        root.update()
        assert result[0] is None
        assert not win.winfo_exists()
