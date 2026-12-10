"""Jellyfin NFO 插件的 GUI。"""

from __future__ import annotations

import logging
import queue
import sys
import threading
import tkinter as tk
import traceback
from pathlib import Path
from tkinter import messagebox, ttk
from concurrent.futures import ThreadPoolExecutor, as_completed
from av_scraper.plugin_api import PluginContext
from av_scraper.widgets import Column, ConfigForm, SortableTreeview, Stopwatch

from .config import JellyfinNfoConfig
from .excel_reader import read_excel_data
from .image_extractor import extract_covers_from_excel
from .organizer import organize_movie_folder

logger = logging.getLogger(__name__)


def _format_progress(current: int, total: int) -> str:
    """进度文案「n/total（p%）」，百分比保留两位小数。

    与核心扫描页的「扫描中 n/m（x%）」同款风格：全角括号，跟 Stopwatch
    追加的耗时半角括号区分开；total ≤ 0 时退化为只有 n/total——正常不会
    发生，没有文件夹 / 任务就不会发进度事件。
    """
    if total > 0:
        pct = current / total * 100
        return f"{current}/{total}（{pct:.2f}%）"
    return f"{current}/{total}"


class JellyfinNfoPlugin:
    name = "Jellyfin NFO"
    version = "1.7"

    def __init__(self, ctx: PluginContext) -> None:
        self.ctx = ctx
        self._config_path = self._resolve_config_path()
        self._config = JellyfinNfoConfig.load(self._config_path)
        self._queue: queue.Queue = queue.Queue()
        self._working = False

    def _resolve_config_path(self) -> Path:
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass and str(self.ctx.plugin_dir).startswith(str(meipass)):
            return Path(sys.executable).resolve().parent / "jellyfin_nfo_config.json"
        return self.ctx.plugin_dir / "config.json"

    def _parent(self) -> tk.Misc:
        return self._root if self._root is not None else self.ctx.app

    # ============================================================
    # 插件协议
    # ============================================================
    def create_tab(self, notebook) -> ttk.Frame:
        root = ttk.Frame(notebook, padding=8)
        self._root = root
        self._build(root)
        root.after(80, self._poll)
        return root

    def config_pages(self):
        from av_scraper.gui.config_window import ConfigPage
        from av_scraper.widgets import ConfigForm

        forms: dict[str, ConfigForm] = {}

        def build(parent):
            frame = ttk.Frame(parent)
            form = ConfigForm(frame, JellyfinNfoConfig)
            form.pack(fill="both", expand=True)
            forms["main"] = form
            return frame

        def load(cfg):
            forms["main"].load_from(cfg)

        def collect():
            return forms["main"].collect()

        def save(cfg):
            cfg.save(self._config_path)
            self._config = cfg

        def current():
            return self._config

        def default():
            return JellyfinNfoConfig()

        return [ConfigPage(
            title="Jellyfin NFO",
            build=build, load=load, collect=collect,
            save=save, current=current, default=default,
        )]

    def apply_layout(self) -> None:
        cfg = self.ctx.app_config
        if self.result_tree is not None:
            self.result_tree.tree.configure(height=cfg.table_height)
        if self._log is not None:
            self._log.configure(height=cfg.log_height)

    def sync_from_config(self) -> None:
        # 配置只在配置窗口里改，主界面无需同步
        pass

    # ============================================================
    # UI
    # ============================================================
    def _build(self, root: ttk.Frame) -> None:
        # ---- 提示 ----
        hint = ttk.Frame(root)
        hint.pack(fill="x", pady=(0, 4))
        ttk.Label(
            hint,
            text="⚙ 所有配置项已移至右下角「配置」窗口。",
            foreground="#888",
        ).pack(side="left")

        # ---- 按钮区 ----
        actions = ttk.Frame(root, padding=(0, 4))
        actions.pack(fill="x")
        self._btn_extract = ttk.Button(
            actions, text="提取图片", command=self._on_extract)
        self._btn_extract.pack(side="left", padx=(8, 0))
        self._btn_generate = ttk.Button(
            actions, text="生成 NFO", command=self._on_generate)
        self._btn_generate.pack(side="left", padx=4)
        self._status_var = tk.StringVar(value="就绪")
        ttk.Label(actions, textvariable=self._status_var).pack(
            side="left", padx=12)

        # ---- 表格 ----
        def _row_tags(r: dict) -> tuple:
            tag = r.get("tag")
            return (tag,) if tag else ()

        self.result_tree = SortableTreeview(
            root,
            key=lambda r: r["code"],
            table_id="plugin_jellyfin",                                 # ← 新增
            initial_weights=self._config.table_column_weights,          # ← 新增
            on_save_weights=self._save_column_weights,                  # ← 新增
            height=self.ctx.app_config.table_height,
            searchable=True,
            columns=[
                Column("code", "番号", 140,
                       display=lambda r: r["code"],
                       sort=lambda r: r["code"].lower()),
                Column("videos", "视频数", 70,
                       display=lambda r: str(r["video_count"]),
                       sort=lambda r: r["video_count"],
                       anchor="center"),
                Column("cover", "封面", 60,
                       display=lambda r: "✓" if r["cover_ok"] else "—",
                       sort=lambda r: 1 if r["cover_ok"] else 0,
                       anchor="center"),
                Column("nfo", "NFO", 60,
                       display=lambda r: "✓" if r["nfo_ok"] else "—",
                       sort=lambda r: 1 if r["nfo_ok"] else 0,
                       anchor="center"),
                Column("status", "状态", 320,
                       display=lambda r: r["status"],
                       sort=lambda r: r["status"].lower(),
                       stretch=True),
            ],
            row_tags=_row_tags,
            tag_configure={
                "ok":     {"foreground": "#1a7f37"},
                "warn":   {"foreground": "#c77b00"},
                "failed": {"foreground": "#c0392b"},
            },
        )
        self.result_tree.pack(fill="both", expand=True, pady=(8, 0))

        # ---- 日志 ----
        ttk.Label(root, text="日志:").pack(anchor="w", pady=(6, 0))
        self._log = tk.Text(root, height=self.ctx.app_config.log_height, wrap="none", state="disabled")
        self._log.pack(fill="both")
        # 初始化计时器
        self.stopwatch = Stopwatch(self._root, self._status_var)

    def _save_column_weights(self, weights: dict[str, float]) -> None:
        self._config.table_column_weights = weights
        self._config.save(self._config_path)

    # ============================================================
    # 提取图片
    # ============================================================
    def _on_extract(self) -> None:
        if self._working:
            return

        if not self._config.input_excel:
            messagebox.showwarning("提示", "请先选择输入 Excel",
                                   parent=self._parent())
            return
        if not Path(self._config.input_excel).exists():
            messagebox.showerror("错误",
                                 f"文件不存在：{self._config.input_excel}",
                                 parent=self._parent())
            return
        if not self._config.cover_source_dir:
            messagebox.showwarning("提示", "请先选择封面源目录",
                                   parent=self._parent())
            return

        self._clear_log()
        self.result_tree.clear()
        self._working = True
        self._btn_extract.configure(state="disabled")
        self._btn_generate.configure(state="disabled")
        self.stopwatch.start(prefix="提取图片中…")

        threading.Thread(target=self._extract_worker, daemon=True).start()

    def _extract_worker(self) -> None:
        def log(msg):
            self._queue.put(("log", msg))

        def progress(current, total):
            self._queue.put(("extract_progress", (current, total)))

        try:
            exported, skipped = extract_covers_from_excel(
                excel_path=self._config.input_excel,
                sheet_index=self._config.sheet_index,
                code_column_name=self._config.code_column,
                cover_column_name=self._config.cover_column,
                header_row=self._config.header_row,
                output_dir=self._config.cover_source_dir,
                skip_existing=self._config.skip_existing_covers,  # ← 新增
                on_log=log,
                on_progress=progress,  # ← 传入回调
            )
            self._queue.put(("extract_done", (exported, skipped)))
        except Exception as e:
            self._queue.put(("log", f"[错误] 提取失败: {e}"))
            self._queue.put(("log", traceback.format_exc()))
            self._queue.put(("extract_done", None))

    def _finish_extract(self, payload) -> None:
        self._working = False
        self._btn_extract.configure(state="normal")
        self._btn_generate.configure(state="normal")

        # 停止计时
        elapsed = self.stopwatch.stop()
        time_str = Stopwatch.fmt_readable(elapsed)

        if payload is None:
            self._status_var.set(f"提取失败（耗时 {time_str}）")
            messagebox.showerror("提取失败", "提取过程中出现错误，详情见日志。", parent=self._parent())
            return
        exported, skipped = payload
        self._status_var.set(f"提取完成：{exported} 张成功，{skipped} 张跳过，耗时 {time_str}")

        # 成功时，只在日志区输出结果
        self._append_log("-" * 40)
        self._append_log(f"[完成] 提取图片结束")
        self._append_log(f"  • 成功：{exported} 张")
        self._append_log(f"  • 跳过：{skipped} 张")
        self._append_log(f"  • 耗时：{time_str}")
        self._append_log(f"  • 输出目录：{self._config.cover_source_dir}")
        self._append_log("-" * 40)

    # ============================================================
    # 生成 NFO
    # ============================================================
    def _on_generate(self) -> None:
        if self._working:
            return

        checks = [
            (self._config.input_excel, "输入 Excel"),
            (self._config.movie_root, "电影文件目录"),
        ]
        for value, label in checks:
            if not value:
                messagebox.showwarning("提示", f"请先选择{label}",
                                       parent=self._parent())
                return
        if not Path(self._config.input_excel).exists():
            messagebox.showerror("错误",
                                 f"文件不存在：{self._config.input_excel}",
                                 parent=self._parent())
            return
        if not Path(self._config.movie_root).exists():
            messagebox.showerror("错误",
                                 f"目录不存在：{self._config.movie_root}",
                                 parent=self._parent())
            return

        self._clear_log()
        self.result_tree.clear()
        self._working = True
        self._btn_extract.configure(state="disabled")
        self._btn_generate.configure(state="disabled")
        self.stopwatch.start(prefix="生成 NFO 中…")

        threading.Thread(target=self._nfo_worker, daemon=True).start()

    def _nfo_worker(self) -> None:
        def log(msg):
            self._queue.put(("log", msg))

        try:
            movie_data = read_excel_data(self._config)
            log(f"从 Excel 读取到 {len(movie_data)} 条电影数据")
            # 获取核心配置里的视频扩展名（统一转为小写）
            core_video_exts = {
                e.lower() for e in self.ctx.app_config.scraper.video_extensions
            }
            # ---- 新增：预扫描封面目录，建立 {code: Path} 缓存 ----
            cover_cache = {}
            cover_dir = Path(self._config.cover_source_dir) if self._config.copy_cover else None
            if cover_dir and cover_dir.exists():
                exts = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"}
                for p in cover_dir.iterdir():
                    if p.is_file() and p.suffix.lower() in exts:
                        # 把文件名去扩展名作为 key，统一存小写方便匹配
                        # （查询侧同样 lower()，与 _find_cover 在 NTFS 上
                        #   大小写不敏感的语义保持一致）
                        cover_cache[p.stem.lower()] = p
                log(f"已缓存 {len(cover_cache)} 张封面图")

            movie_root = Path(self._config.movie_root)
            processed = 0
            missing = 0
            # 先算出总数
            folders = [f for f in sorted(movie_root.iterdir()) if f.is_dir()]
            total = len(folders)

            # 定义一个内部处理函数
            def process_one(folder):
                code = folder.name.strip()

                if code not in movie_data:
                    self._queue.put(("log", f"跳过 {code}：未在 Excel 中找到"))
                    self._queue.put(("row", {
                        "code": code, "video_count": 0,
                        "cover_ok": False, "nfo_ok": False,
                        "status": "未匹配", "tag": "warn",
                    }))
                    return "missing"

                result = organize_movie_folder(
                    folder, code, movie_data[code],
                    self._config, on_log=log,
                    video_exts=core_video_exts,
                    cover_cache=cover_cache,
                )

                status_text = result["message"] or "完成"
                if not result["video_count"]:
                    tag = "warn"
                elif result["nfo_ok"]:
                    tag = "ok"
                else:
                    tag = "warn"

                self._queue.put(("row", {
                    "code": code,
                    "video_count": result["video_count"],
                    "cover_ok": result["cover_ok"],
                    "nfo_ok": result["nfo_ok"],
                    "status": status_text,
                    "tag": tag,
                }))
                return "processed"

            # 启动线程池，8 个线程通常就足够跑满 SSD 了，如果是机械硬盘建议 4 个
            with ThreadPoolExecutor(max_workers=8) as executor:
                futures = [executor.submit(process_one, f) for f in folders]
                # as_completed 恰好按完成顺序产出 → 进度计数天然单调递增。
                # （以前是任务开始时发 idx，8 线程同时抢任务，数字会乱序跳。）
                for i, future in enumerate(as_completed(futures), start=1):
                    res = future.result()
                    if res == "processed":
                        processed += 1
                    elif res == "missing":
                        missing += 1
                    self._queue.put(("nfo_progress", (i, total)))

            self._queue.put(("nfo_done", (processed, missing, total)))
        except Exception as e:
            self._queue.put(("log", f"[错误] 生成失败: {e}"))
            self._queue.put(("log", traceback.format_exc()))
            self._queue.put(("nfo_done", None))

    def _finish_nfo(self, payload) -> None:
        self._working = False
        self._btn_extract.configure(state="normal")
        self._btn_generate.configure(state="normal")
        # 停止计时
        elapsed = self.stopwatch.stop()
        time_str = Stopwatch.fmt_readable(elapsed)

        if payload is None:
            self._status_var.set(f"生成失败（耗时 {time_str}）")
            messagebox.showerror("生成失败", "生成过程中出现错误，详情见日志。", parent=self._parent())
            return
        
        processed, missing, total = payload
        self._status_var.set(
            f"完成：{processed} 处理，{missing} 未匹配，共 {total}，耗时 {time_str}")
        
        # 成功时，只在日志区输出结果
        self._append_log("-" * 40)
        self._append_log(f"[完成] 生成 NFO 结束")
        self._append_log(f"  • 总文件夹数：{total} 个")
        self._append_log(f"  • 处理成功：{processed} 个")
        self._append_log(f"  • 未匹配：{missing} 个")
        self._append_log(f"  • 耗时：{time_str}")
        self._append_log("-" * 40)

    # ============================================================
    # 队列消费
    # ============================================================
    def _poll(self) -> None:
        # 前缀节流：一轮 drain 可能处理几百条事件（文件夹快时每个约 2ms），
        # 反正只有最后一条前缀可见——先记下来，drain 结束应用一次，省 Tk 调用。
        pending_prefix = None
        try:
            while True:
                kind, payload = self._queue.get_nowait()
                if kind == "log":
                    self._append_log(payload)
                elif kind == "row":
                    # row 不再抢前缀：8 线程并发时没有唯一的"当前番号"，
                    # 进度纯按完成计数显示（番号反正就在下面表格里逐行滚）
                    self._insert_row(payload)
                elif kind == "extract_progress":
                    current, total = payload
                    pending_prefix = f"提取图片中：{_format_progress(current, total)}"
                elif kind == "nfo_progress":
                    current, total = payload
                    pending_prefix = f"生成 NFO 中：{_format_progress(current, total)}"
                elif kind == "extract_done":
                    self._finish_extract(payload)
                elif kind == "nfo_done":
                    self._finish_nfo(payload)
        except queue.Empty:
            pass
        if pending_prefix is not None:
            self.stopwatch.set_prefix(pending_prefix)
        if self._root is not None:
            self._root.after(80, self._poll)

    def _insert_row(self, r: dict) -> None:
        self.result_tree.append_row(r)

    # ---------- 日志 ----------
    def _append_log(self, msg: str) -> None:
        self._log.configure(state="normal")
        self._log.insert("end", msg + "\n")
        self._log.see("end")
        self._log.configure(state="disabled")

    def _clear_log(self) -> None:
        self._log.configure(state="normal")
        self._log.delete("1.0", "end")
        self._log.configure(state="disabled")