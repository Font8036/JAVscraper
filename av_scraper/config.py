"""配置的数据模型与 JSON 读写。

配置项用 dataclass + metadata 声明，GUI 会根据 metadata 自动生成控件。
新增一个配置项时，只需在下面的 dataclass 里加一行。
"""

from __future__ import annotations

import dataclasses
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from .defaults import DEFAULT_ATTACHMENT_EXTENSIONS, DEFAULT_PREFIXES, DEFAULT_VIDEO_EXTENSIONS
from .fileio import write_via_temp


@dataclass
class ScraperConfig:

    output_directory: str = field(
        default="",
        metadata={
            "label": "输出目录",
            "kind": "dir",
            "tooltip": "扫描结果（JSON / TXT / CSV）保存的位置。留空则自动保存到程序目录下的 log/ 里。一般留空即可。",
        },
    )
    output_filename: str = field(
        default="scraper_results.json",
        metadata={"hidden": True},  # ← 直接隐藏
    )
    max_scan_history: int = field(
        default=20,
        metadata={
            "label": "结果保留上限（次）",
            "kind": "int",
            "row_group": "dd",
            "tooltip": "保存扫描结果（JSON/CSV/TXT）的最大次数。\n"
                       "超过上限会自动删除最旧的记录，防止 log 文件夹无限膨胀。\n"
                       "填入 0 则永久保留，不自动清理。",
        },
    )
    recursive_processing: bool = field(
        default=True,
        metadata={
            "label": "递归处理子文件夹",
            "kind": "bool",
            "row_group": "scraper_bools",     # ← 新增
        },
    )
    inherit_from_parent: bool = field(
        default=True,
        metadata={
            "label": "从父目录继承番号",
            "kind": "bool",
            "row_group": "scraper_bools",     # ← 新增
        },
    )
    active_extension_group: str = field(
        default="默认",
        metadata={
            "label": "扩展名分组",
            "kind": "choice",
            "choices": ["默认"],  # 运行时会动态更新
            "tooltip": "切换不同的扩展名组合（如只扫视频、只扫字幕）。\n"
                       "在下方的文本框中修改扩展名后，切换分组会自动保存当前修改。",
        },
    )
    extension_groups: dict = field(
        default_factory=lambda: {
            "默认": {
                "video": list(DEFAULT_VIDEO_EXTENSIONS),
                "attachment": list(DEFAULT_ATTACHMENT_EXTENSIONS),
            }
        },
        metadata={"hidden": True},
    )
    separators: list[str] = field(
        default_factory=lambda: ["-", "_"],
        metadata={
            "label": "连接符",
            "kind": "list",
            "row_group": "scraper_lists",     # ← 新增
        },
    )
    video_extensions: list[str] = field(
        default_factory=lambda: list(DEFAULT_VIDEO_EXTENSIONS),
        metadata={
            "label": "视频扩展名",
            "kind": "list",
            "row_group": "scraper_lists",
            "tooltip": "识别为“视频”的扩展名。\n"
                       "移动页的“附件跟随视频命名”依赖这里的分类。\n"
                       "全部清空则扫描器不匹配任何视频。",
        },
    )
    attachment_extensions: list[str] = field(
        default_factory=lambda: list(DEFAULT_ATTACHMENT_EXTENSIONS),
        metadata={
            "label": "附件扩展名",
            "kind": "list",
            "row_group": "scraper_lists",
            "tooltip": "识别为“附件”的扩展名（字幕等）。\n"
                       "附件在移动时可选择跟随同目录视频命名。",
        },
    )
    known_alpha_prefixes: list[str] = field(
        default_factory=lambda: list(DEFAULT_PREFIXES),
        metadata={
            "label": "已知字母前缀",
            "kind": "list",
            "big": True,
            "row_group": "scraper_lists",
            "tooltip": "出于减少误报的考虑，不建议增加两个字母或一个字母的前缀。",
        },
    )
    recent_scan_dirs: list[str] = field(
        default_factory=list,
        metadata={"hidden": True},
    )
    scan_directories: list[str] = field(
        default_factory=list,
        metadata={"hidden": True},
    )


@dataclass
class ProcessorConfig:
    input_json: str = field(
        default="",
        metadata={"hidden": True},
    )
    target_directory: str = field(
        default="",
        metadata={"hidden": True},
    )
    move_to_extracted_folder: bool = field(
        default=True,
        metadata={
            "label": "移动到提取名子文件夹",
            "kind": "bool",
            "tooltip": "勾上后，每个番号建一个子文件夹，文件放进去。\n"
                "取消则所有文件平铺到目标目录。\n考虑到同一个番号可能对应多个视频文件，且还可能会有字幕文件等，建议勾上。",
        },
    )
    video_naming: str = field(
        default="保留原文件名",
        metadata={
            "label": "视频命名方式",
            "kind": "choice",
            "row_group": "video_naming",
            "choices": ["保留原文件名", "按提取码命名"],
            "tooltip": "保留原文件名 — 不动视频名（默认）\n"
                       "按提取码命名 — 视频改为「提取码.扩展名」",
        },
    )
    attachment_naming: str = field(
        default="保留原文件名",
        metadata={
            "label": "附件命名方式",
            "kind": "choice",
            "row_group": "video_naming",
            "choices": ["保留原文件名", "按提取码命名", "跟随视频命名"],
            "tooltip": "保留原文件名 — 不动附件名（默认）\n"
                       "按提取码命名 — 附件改为「提取码.扩展名」\n"
                       "跟随视频命名 — 附件与视频同名。\n"
                       "  优先跟源目录里的视频；源目录没有视频时，\n"
                       "  到目标目录的对应番号文件夹里找。\n"
                       "  两处都要恰好一个视频才算数，否则退回保留原名。\n"
                       "  平铺模式（不建番号子文件夹）不启用目标目录查找。\n"
                       "  Jellyfin 靠文件名匹配字幕，跟随命名可自动关联。",
        },
    )
    multipart_naming: bool = field(
        default=False,
        metadata={
            "label": "多视频启用 -partN 后缀",
            "kind": "bool",
            "row_group": "multi",
            "tooltip": "同一番号下有多个视频时，自动重命名为「主干-part1」「主干-part2」…以便 Jellyfin 识别为同一部影片。\n"
                       "提取码命名时，主干为提取码。\n"
                       "保留原名时，主干为所有文件名的公共部分。\n"
                       "如果序号不连续（如只有 1、3 缺少 2）或无法解析，整组放弃并退回普通处理。",
        },
    )
    multi_attachment: bool = field(
        default=True,
        metadata={
            "label": "多附件文件支持",
            "kind": "bool",
            "row_group": "multi",
            "tooltip": "针对多字幕文件设计。「跟随视频命名」或「按提取码命名」下，\n"
                       "同一视频有多个同扩展名附件（常见于多来源下载的字幕）\n"
                       "撞车时：\n"
                       "  开启 — 各附件改名为「视频名.附件原名」：附件名里含提取码\n"
                       "          就剥掉提取码（不含则不剥），Jellyfin 能挂上视频\n"
                       "          且保留来源信息；\n"
                       "  关闭 — 撞车的按序号加 .01、.02 后缀。\n"
                       "「保留原文件名」模式不生效（不改附件名，\n"
                       "撞车时同样加序号后缀）。",
        },
    )
    existing_file_handling: str = field(
        default="重命名",
        metadata={
            "label": "文件冲突处理",
            "kind": "choice",
            "choices": ["跳过", "覆盖", "重命名"],
            "tooltip": "目标目录已有同名文件时：\n"
                       "  跳过 — 不处理该文件\n"
                       "  覆盖 — 删除已存在的目标文件后移入 ⚠\n"
                       "  重命名 — 目标名加 .01、.02 后缀",
        },
    )
    recent_target_dirs: list[str] = field(
        default_factory=list,
        metadata={"hidden": True},
    )

def _filter_fields(cls, data: Any) -> dict:
    """从 dict 里挑出 cls 认识的字段。非 dict 输入或未知字段都安全忽略。"""
    if not isinstance(data, dict):
        return {}
    known = {f.name for f in dataclasses.fields(cls)}
    return {k: v for k, v in data.items() if k in known}


def _coerce_choices(cls, data: Any) -> dict:
    """把 choice 字段的非法值替换为默认值。

    兼容用户手改 config.json，以及旧枚举值升级后的情形。
    """
    if not isinstance(data, dict):
        return {}
    result = dict(data)
    for f in dataclasses.fields(cls):
        if f.name not in result:
            continue
        choices = f.metadata.get("choices")
        if not choices:
            continue
        if result[f.name] not in choices and f.default is not dataclasses.MISSING:
            result[f.name] = f.default
    return result


def _migrate_scraper_config(data: Any) -> dict:
    """把 0.4.x 的 supported_extensions 拆成 video / attachment 两组。

    只在新字段都不存在时执行一次。不认识的自定义扩展名归到视频，
    保持原有行为（不认识的扩展名以前也会被扫描）。
    """
    if not isinstance(data, dict):
        return {}
    if "video_extensions" in data or "attachment_extensions" in data:
        return data
    old = data.get("supported_extensions")
    if not isinstance(old, list):
        return data

    video_set = {e.lower() for e in DEFAULT_VIDEO_EXTENSIONS}
    attach_set = {e.lower() for e in DEFAULT_ATTACHMENT_EXTENSIONS}

    videos, attachments = [], []
    for ext in old:
        e = str(ext).lower()
        if e in attach_set:
            attachments.append(e)
        elif e in video_set:
            videos.append(e)
        else:
            videos.append(e)        # 未知扩展名按视频处理

    new_data = dict(data)
    new_data.pop("supported_extensions", None)
    new_data["video_extensions"] = videos
    new_data["attachment_extensions"] = attachments
    return new_data


def _choice_notices(cls, data: Any) -> list[str]:
    """列出会被 _coerce_choices 改成默认值的项（供启动时提示用户）。"""
    if not isinstance(data, dict):
        return []
    notices = []
    for f in dataclasses.fields(cls):
        if f.name not in data:
            continue
        choices = f.metadata.get("choices")
        if not choices or data[f.name] in choices:
            continue
        label = f.metadata.get("label", f.name)
        notices.append(
            f"「{label}」的值「{data[f.name]}」不是有效选项，已改回默认「{f.default}」")
    return notices


def _migration_notices(raw_scraper: Any) -> list[str]:
    """旧版 supported_extensions 需要拆分时给一句提示。"""
    if not isinstance(raw_scraper, dict):
        return []
    if "video_extensions" in raw_scraper or "attachment_extensions" in raw_scraper:
        return []
    if "supported_extensions" not in raw_scraper:
        return []
    return ["旧版的「支持扩展名」已拆分为「视频扩展名」与「附件扩展名」，请检查是否需要调整"]


@dataclass
class AppConfig:
    scraper: ScraperConfig = field(
        default_factory=ScraperConfig,
        metadata={"hidden": True},
    )
    processor: ProcessorConfig = field(
        default_factory=ProcessorConfig,
        metadata={"hidden": True},
    )
    table_column_weights: dict[str, dict[str, float]] = field(
        default_factory=dict,
        metadata={"hidden": True},
    )
    window_geometries: dict[str, dict] = field(
        default_factory=dict,
        metadata={"hidden": True},
    )
    window_topmost: dict[str, bool] = field(
        default_factory=dict,
        metadata={"hidden": True},
    )
    confirm_on_close: bool = field(
        default=True,
        metadata={
            "label": "关闭时二次确认",
            "row_group": "界面布局1",
            "kind": "bool",
        },
    )
    auto_check_update: bool = field(
        default=False,
        metadata={
            "label": "启动时检查更新",
            "row_group": "界面布局1",
            "kind": "bool",
            "tooltip": "软件启动 3 秒后静默检查是否有新版本。\n"
                       "发现新版本时会弹窗提示；已是最新版本则仅在状态栏提示。",
        },
    )
    max_recent_dirs: int = field(
        default=5,
        metadata={
            "label": "历史目录上限",
            "kind": "int",
        },
    )

    # ===== 新增 =====
    log_height: int = field(
        default=8,
        metadata={
            "label": "日志区高度（行）", "kind": "int",
            "row_group": "界面布局",
            "tooltip": "各页面日志区显示的行数。\n日志区高度不会随窗口大小自动调整。",
        },
    )
    table_height: int = field(
        default=10,
        metadata={
            "label": "表格区高度（行）", "kind": "int",
            "row_group": "界面布局",
            "tooltip": "各页面表格默认显示的行数。\n表格高度会随窗口大小自动调整，但不会小于这个值。",
        },
    )
    ui_scale: int = field(
        default=100,
        metadata={
            "label": "界面缩放(%)",
            "row_group": "界面布局",
            "kind": "int",
            "tooltip": "100 = 系统默认大小；150 = 放大 50%。\n"
                    "范围建议 75~200，改动后需重启程序生效。",
        },
    )

    # ---------- 读写 ----------
    @classmethod
    def load(cls, path: Path) -> AppConfig:
        return cls.load_with_notices(path)[0]

    @classmethod
    def load_with_notices(cls, path: Path) -> tuple[AppConfig, list[str]]:
        """读配置，并返回「程序替你改过的地方」的说明，供 GUI 弹窗告知用户。

        - 文件不存在：按默认值新建并落盘（首次运行有单独的欢迎提示，这里不重复提示）
        - 读取 / 解析失败，或结构不对：用默认值启动，**原文件不动**，并说明原因
        - 迁移旧字段、非法选项回退：逐条说明改了什么
        """
        if not path.exists():
            cfg = cls()
            cfg.save(path)
            return cfg, []
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as e:
            return cls(), [
                f"配置文件读取失败（{type(e).__name__}: {e}），本次按默认值启动；"
                f"原文件未改动，下次保存配置时才会覆盖它"
            ]
        if not isinstance(data, dict):
            return cls(), [
                "配置文件的内容不是预期的对象结构，本次按默认值启动；"
                "原文件未改动，下次保存配置时才会覆盖它"
            ]

        raw_scraper = data.get("scraper")
        raw_processor = data.get("processor")
        notices = _migration_notices(raw_scraper)
        notices += _choice_notices(ScraperConfig, raw_scraper)
        notices += _choice_notices(ProcessorConfig, raw_processor)

        scraper_data = _coerce_choices(
            ScraperConfig, _migrate_scraper_config(raw_scraper))
        processor_data = _coerce_choices(ProcessorConfig, raw_processor)

        kwargs = {
            "scraper": ScraperConfig(**_filter_fields(ScraperConfig, scraper_data)),
            "processor": ProcessorConfig(
                **_filter_fields(ProcessorConfig, processor_data)),
        }
        for f in dataclasses.fields(cls):
            if f.name in kwargs:
                continue
            if f.name in data:
                kwargs[f.name] = data[f.name]

        # 兼容老版本：如果 extension_groups 为空，用已有的扩展名初始化
        scraper_obj = kwargs.get("scraper")
        if scraper_obj and not scraper_obj.extension_groups:
            scraper_obj.extension_groups = {
                "默认": {
                    "video": list(scraper_obj.video_extensions),
                    "attachment": list(scraper_obj.attachment_extensions),
                }
            }
            scraper_obj.active_extension_group = "默认"

        return cls(**kwargs), notices

    def save(self, path: Path) -> None:
        # 历史目录列表可能比上限长（用户刚调小了 max_recent_dirs），
        # 在这里统一裁剪一次：内存和磁盘保持一致
        self._trim_history()
        # 原子写：写到一半失败时，磁盘上还是原来那份可用配置
        data = json.dumps(asdict(self), ensure_ascii=False, indent=2)
        write_via_temp(path, lambda tmp: tmp.write_text(data, encoding="utf-8"))

    def _trim_history(self) -> None:
        """按 max_recent_dirs 就地裁剪核心的历史目录列表。"""
        limit = max(1, int(self.max_recent_dirs))
        if len(self.scraper.recent_scan_dirs) > limit:
            self.scraper.recent_scan_dirs = self.scraper.recent_scan_dirs[:limit]
        if len(self.processor.recent_target_dirs) > limit:
            self.processor.recent_target_dirs = self.processor.recent_target_dirs[:limit]
