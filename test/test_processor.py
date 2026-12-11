"""av_scraper.processor 的单元测试。

覆盖四块：
  1. load_results  —— 读扫描结果 JSON
  2. plan          —— 目标路径规划、冲突处理、"跟随视频命名"
  3. execute       —— 实际移动 / 覆盖 / 跳过 / 失败统计与进度回调（progress / on_moved）
  4. 记录与撤回     —— save_operations / load_operations / undo（撤回可重复执行）

临时目录的说明同 test_scraper.py：不用 pytest 的 tmp_path（它以 0o700 建目录，
在部分受限环境下连列目录都会被拒），改用默认权限自建。
"""

from __future__ import annotations

import json
import shutil
import tempfile
import uuid
from pathlib import Path
from typing import Any

import pytest

from av_scraper.config import ProcessorConfig
from av_scraper.processor import (
    FileProcessor,
    MoveOperation,
    PlannedOperation,
    _strip_code,
    find_target_collisions,
)


# ---------------------------------------------------------------------------
# 夹具与工具
# ---------------------------------------------------------------------------
@pytest.fixture
def dirs():
    """返回 (src, dst, base)：源目录、目标目录、两者的父目录（退出时整个清掉）。"""
    base = Path(tempfile.gettempdir()) / f"javscraper_proc_{uuid.uuid4().hex}"
    src = base / "src"
    dst = base / "dst"
    src.mkdir(parents=True)
    dst.mkdir(parents=True)
    try:
        yield src, dst, base
    finally:
        shutil.rmtree(base, ignore_errors=True)


def make_processor(target: Path, **overrides) -> FileProcessor:
    values: dict[str, Any] = dict(
        target_directory=str(target),
        move_to_extracted_folder=True,
        video_naming="保留原文件名",
        attachment_naming="保留原文件名",
        existing_file_handling="重命名",
    )
    values.update(overrides)
    return FileProcessor(
        ProcessorConfig(**values),
        video_exts=[".mp4", ".mkv"],
        attachment_exts=[".srt"],
    )


def make_file(path: Path, content: str = "x") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def result(path: Path, code: str, status: str = "extracted") -> dict:
    """构造与 reports.save_json 相同结构的扫描结果条目。"""
    return {
        "file_path": str(path),
        "filename": path.name,
        "extracted_code": code,
        "status": status,
        "file_size": path.stat().st_size if path.exists() else 0,
        "inherited": False,
        "manually_edited": False,
    }


# ---------------------------------------------------------------------------
# 1. load_results
# ---------------------------------------------------------------------------
def test_load_results_reads_json(dirs):
    _, _, base = dirs
    data = [{"file_path": "a.mp4", "status": "extracted", "extracted_code": "ABP-123"}]
    path = base / "results.json"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    assert FileProcessor.load_results(path) == data


def test_load_results_missing_file_raises(dirs):
    _, _, base = dirs
    with pytest.raises(FileNotFoundError):
        FileProcessor.load_results(base / "nope.json")


# ---------------------------------------------------------------------------
# 2. plan：目标路径
# ---------------------------------------------------------------------------
def test_plan_ignores_non_extracted(dirs):
    src, dst, _ = dirs
    a = make_file(src / "ABP-123.mp4")
    b = make_file(src / "random.mp4")
    planned = make_processor(dst).plan(
        [result(a, "ABP-123"), result(b, b.name, status="original")]
    )
    assert [p.src for p in planned] == [a]


def test_plan_does_not_touch_files(dirs):
    src, dst, _ = dirs
    a = make_file(src / "some title.mp4")
    proc = make_processor(dst)
    planned = proc.plan([result(a, "ABP-123")])
    assert a.exists() and not planned[0].dst.exists()      # 规划阶段只算路径，不动文件


def test_plan_puts_file_in_code_folder(dirs):
    src, dst, _ = dirs
    a = make_file(src / "some title.mp4")
    (op,) = make_processor(dst).plan([result(a, "ABP-123")])
    assert op.dst == dst / "ABP-123" / "some title.mp4"
    assert op.status == "move"
    assert op.extracted_code == "ABP-123"


def test_plan_flat_layout_when_not_using_code_folder(dirs):
    src, dst, _ = dirs
    a = make_file(src / "some title.mp4")
    (op,) = make_processor(dst, move_to_extracted_folder=False).plan([result(a, "ABP-123")])
    assert op.dst == dst / "some title.mp4"


def test_plan_video_naming_by_code(dirs):
    src, dst, _ = dirs
    a = make_file(src / "乱七八糟的名字.mp4")
    (op,) = make_processor(dst, video_naming="按提取码命名").plan([result(a, "ABP-123")])
    assert op.dst == dst / "ABP-123" / "ABP-123.mp4"


def test_plan_attachment_naming_by_code(dirs):
    src, dst, _ = dirs
    s = make_file(src / "中文字幕.srt")
    (op,) = make_processor(dst, attachment_naming="按提取码命名").plan([result(s, "ABP-123")])
    assert op.dst == dst / "ABP-123" / "ABP-123.srt"


def test_plan_attachment_keeps_name_by_default(dirs):
    src, dst, _ = dirs
    s = make_file(src / "中文字幕.srt")
    (op,) = make_processor(dst).plan([result(s, "ABP-123")])
    assert op.dst == dst / "ABP-123" / "中文字幕.srt"


# ---------------------------------------------------------------------------
# 3. plan：目标已存在 / 批内重名
# ---------------------------------------------------------------------------
def test_plan_rename_when_target_exists(dirs):
    src, dst, _ = dirs
    a = make_file(src / "ABP-123.mp4")
    make_file(dst / "ABP-123" / "ABP-123.mp4")
    (op,) = make_processor(dst).plan([result(a, "ABP-123")])
    assert op.status == "rename"
    assert op.dst == dst / "ABP-123" / "ABP-123.01.mp4"


def test_plan_rename_skips_taken_suffixes(dirs):
    src, dst, _ = dirs
    a = make_file(src / "ABP-123.mp4")
    make_file(dst / "ABP-123" / "ABP-123.mp4")
    make_file(dst / "ABP-123" / "ABP-123.01.mp4")
    (op,) = make_processor(dst).plan([result(a, "ABP-123")])
    assert op.dst == dst / "ABP-123" / "ABP-123.02.mp4"


def test_plan_skip_when_target_exists(dirs):
    src, dst, _ = dirs
    a = make_file(src / "ABP-123.mp4", "new")
    existing = make_file(dst / "ABP-123" / "ABP-123.mp4", "old")
    (op,) = make_processor(dst, existing_file_handling="跳过").plan([result(a, "ABP-123")])
    assert op.status == "skip"
    assert op.dst == dst / "ABP-123" / "ABP-123.mp4"
    assert existing.read_text(encoding="utf-8") == "old"
    assert a.read_text(encoding="utf-8") == "new"


def test_plan_overwrite_when_target_exists(dirs):
    src, dst, _ = dirs
    a = make_file(src / "ABP-123.mp4", "new")
    make_file(dst / "ABP-123" / "ABP-123.mp4", "old")
    (op,) = make_processor(dst, existing_file_handling="覆盖").plan([result(a, "ABP-123")])
    assert op.status == "overwrite"
    assert op.dst == dst / "ABP-123" / "ABP-123.mp4"


def test_plan_duplicate_targets_in_batch_get_suffixed(dirs):
    """同一批里两个文件算到同一个目标名时，第二个自动加后缀。"""
    src, dst, _ = dirs
    a = make_file(src / "a" / "ABP-123.mp4")
    b = make_file(src / "b" / "ABP-123.mp4")
    planned = make_processor(dst).plan([result(a, "ABP-123"), result(b, "ABP-123")])
    assert [p.status for p in planned] == ["move", "rename"]
    assert planned[0].dst == dst / "ABP-123" / "ABP-123.mp4"
    assert planned[1].dst == dst / "ABP-123" / "ABP-123.01.mp4"


def test_plan_duplicate_targets_in_batch_skipped(dirs):
    src, dst, _ = dirs
    a = make_file(src / "a" / "ABP-123.mp4")
    b = make_file(src / "b" / "ABP-123.mp4")
    planned = make_processor(dst, existing_file_handling="跳过").plan(
        [result(a, "ABP-123"), result(b, "ABP-123")]
    )
    assert [p.status for p in planned] == ["move", "skip"]


def test_plan_duplicate_targets_in_batch_overwrite_replaces_first(dirs):
    """批内重名 +「覆盖」时后一个顶掉前一个是刻意行为（就是覆盖语义）。

    这个后果不可撤销，所以 GUI 在预览阶段用 find_target_collisions 弹窗提醒用户
    （文案用例见 test_gui_text.py）。
    """
    src, dst, _ = dirs
    a = make_file(src / "a" / "ABP-123.mp4", "first")
    b = make_file(src / "b" / "ABP-123.mp4", "second")
    proc = make_processor(dst, existing_file_handling="覆盖")
    planned = proc.plan([result(a, "ABP-123"), result(b, "ABP-123")])
    assert [p.status for p in planned] == ["move", "overwrite"]

    ops, success, skipped, failed = proc.execute(planned)
    assert (success, skipped, failed) == (2, 0, 0)
    assert (dst / "ABP-123" / "ABP-123.mp4").read_text(encoding="utf-8") == "second"
    assert len(list((dst / "ABP-123").iterdir())) == 1     # 第一个文件确实没了


# ---------------------------------------------------------------------------
# 3b. find_target_collisions：预览弹窗用来检测"批内重名"
# ---------------------------------------------------------------------------
def test_find_collisions_detects_overwrite_group(dirs):
    src, dst, _ = dirs
    a = make_file(src / "a" / "ABP-123.mp4")
    b = make_file(src / "b" / "ABP-123.mp4")
    proc = make_processor(dst, existing_file_handling="覆盖")
    planned = proc.plan([result(a, "ABP-123"), result(b, "ABP-123")])

    target = str(dst / "ABP-123" / "ABP-123.mp4")
    collisions = find_target_collisions(planned)

    assert list(collisions) == [target]
    assert [p.src for p in collisions[target]] == [a, b]


def test_find_collisions_empty_when_renamed(dirs):
    """「重命名」会把第二个改成 .01，目标路径不同 → 不算冲突。"""
    src, dst, _ = dirs
    a = make_file(src / "a" / "ABP-123.mp4")
    b = make_file(src / "b" / "ABP-123.mp4")
    proc = make_processor(dst)                              # 默认「重命名」
    planned = proc.plan([result(a, "ABP-123"), result(b, "ABP-123")])
    assert find_target_collisions(planned) == {}


def test_find_collisions_ignores_skipped(dirs):
    """「跳过」不写盘，不算冲突。"""
    src, dst, _ = dirs
    a = make_file(src / "a" / "ABP-123.mp4")
    b = make_file(src / "b" / "ABP-123.mp4")
    proc = make_processor(dst, existing_file_handling="跳过")
    planned = proc.plan([result(a, "ABP-123"), result(b, "ABP-123")])
    assert find_target_collisions(planned) == {}


def test_find_collisions_empty_for_normal_batch(dirs):
    src, dst, _ = dirs
    a = make_file(src / "ABP-123.mp4")
    b = make_file(src / "SSIS-456.mp4")
    proc = make_processor(dst)
    planned = proc.plan([result(a, "ABP-123"), result(b, "SSIS-456")])
    assert find_target_collisions(planned) == {}


def test_find_collisions_with_follow_video_attachments(dirs):
    """两个同扩展名附件跟随同一个视频时，也会撞到同一个目标名。"""
    src, dst, _ = dirs
    v = make_file(src / "ABP-123.mp4")
    s1 = make_file(src / "a.srt")
    s2 = make_file(src / "b.srt")
    proc = make_processor(
        dst, attachment_naming="跟随视频命名", existing_file_handling="覆盖",
        multi_attachment=False,     # 关掉区分名，两个字幕才会裸撞车
    )
    planned = proc.plan(
        [result(v, "ABP-123"), result(s1, "ABP-123"), result(s2, "ABP-123")]
    )
    assert list(find_target_collisions(planned)) == [str(dst / "ABP-123" / "ABP-123.srt")]


# ---------------------------------------------------------------------------
# 3c. plan：多附件文件支持（同扩展名附件撞车 → 「视频名.附件剩余名」）
# ---------------------------------------------------------------------------
def test_strip_code_variants():
    """_strip_code：剥提取码的纯函数行为（大小写不敏感、掐头去尾分隔符）。"""
    assert _strip_code("ABP-123-zh-CN", "ABP-123") == "zh-CN"
    assert _strip_code("zh-CN.ABP-123", "ABP-123") == "zh-CN"
    assert _strip_code("abp-123-eng", "ABP-123") == "eng"       # 大小写不敏感
    assert _strip_code("ABP-123zh", "ABP-123") == "zh"           # 无分隔符
    assert _strip_code("ABP-123 - zh", "ABP-123") == "zh"        # 空格也算分隔符
    assert _strip_code("ABP-123", "ABP-123") == ""               # 剥完是空的
    assert _strip_code("zh-CN", "ABP-123") == "zh-CN"            # 不含码 → 原样
    assert _strip_code("anything", "") == "anything"             # 空码守卫


def test_multi_attachment_two_subtitles_get_distinguished_names(dirs):
    """用户的原始场景：ABP-123-zh-CN.srt + ABP-123-eng.srt →
    都变成「视频名.剩余名」，不再是裸名 + .01 孤儿。"""
    src, dst, _ = dirs
    v = make_file(src / "ABP-123.mp4")
    s1 = make_file(src / "ABP-123-zh-CN.srt")
    s2 = make_file(src / "ABP-123-eng.srt")
    planned = make_processor(dst, attachment_naming="跟随视频命名").plan(
        [result(v, "ABP-123"), result(s1, "ABP-123"), result(s2, "ABP-123")]
    )
    targets = {p.src.name: p.dst.name for p in planned}
    assert targets["ABP-123.mp4"] == "ABP-123.mp4"
    assert targets["ABP-123-zh-CN.srt"] == "ABP-123.zh-CN.srt"
    assert targets["ABP-123-eng.srt"] == "ABP-123.eng.srt"
    assert all(p.status == "move" for p in planned)


def test_multi_attachment_strips_code_case_insensitively(dirs):
    """文件名里小写的番号照样剥；剩余名保留原样大小写。"""
    src, dst, _ = dirs
    v = make_file(src / "ABP-123.mp4")
    s1 = make_file(src / "abp-123-zh.srt")
    s2 = make_file(src / "ABP-123-EN.srt")
    planned = make_processor(dst, attachment_naming="跟随视频命名").plan(
        [result(v, "ABP-123"), result(s1, "ABP-123"), result(s2, "ABP-123")]
    )
    targets = {p.src.name: p.dst.name for p in planned}
    assert targets["abp-123-zh.srt"] == "ABP-123.zh.srt"
    assert targets["ABP-123-EN.srt"] == "ABP-123.EN.srt"


def test_multi_attachment_without_code_keeps_whole_name(dirs):
    """附件名里不含番号 → 剩余名就是整个 stem，照样前置视频名。"""
    src, dst, _ = dirs
    v = make_file(src / "ABP-123.mp4")
    s1 = make_file(src / "zh-CN.srt")
    s2 = make_file(src / "ABP-123-eng.srt")
    planned = make_processor(dst, attachment_naming="跟随视频命名").plan(
        [result(v, "ABP-123"), result(s1, "ABP-123"), result(s2, "ABP-123")]
    )
    targets = {p.src.name: p.dst.name for p in planned}
    assert targets["zh-CN.srt"] == "ABP-123.zh-CN.srt"
    assert targets["ABP-123-eng.srt"] == "ABP-123.eng.srt"


def test_multi_attachment_same_remainder_falls_back_to_numbered(dirs):
    """一个带码一个不带码、剩余名相同 → 区分名也撞车 → .01 兜底。"""
    src, dst, _ = dirs
    v = make_file(src / "ABP-123.mp4")
    s1 = make_file(src / "ABP-123-eng.srt")
    s2 = make_file(src / "eng.srt")
    planned = make_processor(dst, attachment_naming="跟随视频命名").plan(
        [result(v, "ABP-123"), result(s1, "ABP-123"), result(s2, "ABP-123")]
    )
    targets = {p.src.name: p.dst.name for p in planned}
    assert targets["ABP-123-eng.srt"] == "ABP-123.eng.srt"
    assert targets["eng.srt"] == "ABP-123.eng.01.srt"
    assert [p.status for p in planned] == ["move", "move", "rename"]


def test_multi_attachment_bare_remainder_keeps_plain_name(dirs):
    """ABP-123.srt 剥完番号什么都不剩 → 保留裸名「视频名.srt」。"""
    src, dst, _ = dirs
    v = make_file(src / "ABP-123.mp4")
    s1 = make_file(src / "ABP-123.srt")
    s2 = make_file(src / "ABP-123-eng.srt")
    planned = make_processor(dst, attachment_naming="跟随视频命名").plan(
        [result(v, "ABP-123"), result(s1, "ABP-123"), result(s2, "ABP-123")]
    )
    targets = {p.src.name: p.dst.name for p in planned}
    assert targets["ABP-123.srt"] == "ABP-123.srt"
    assert targets["ABP-123-eng.srt"] == "ABP-123.eng.srt"


def test_multi_attachment_bare_names_across_dirs_numbered(dirs):
    """两个目录各来一个 ABP-123.srt：分组按目录独立，各只有一个成员
    不打区分名，第二个靠 .01 兜底。"""
    src, dst, _ = dirs
    v = make_file(src / "ABP-123.mp4")
    s1 = make_file(src / "a" / "ABP-123.srt")
    s2 = make_file(src / "b" / "ABP-123.srt")
    planned = make_processor(dst, attachment_naming="跟随视频命名").plan(
        [result(v, "ABP-123"), result(s1, "ABP-123"), result(s2, "ABP-123")]
    )
    targets = {(p.src.parent.name, p.src.name): p.dst.name for p in planned}
    assert targets[("src", "ABP-123.mp4")] == "ABP-123.mp4"
    assert targets[("a", "ABP-123.srt")] == "ABP-123.srt"
    assert targets[("b", "ABP-123.srt")] == "ABP-123.01.srt"


def test_multi_attachment_grouping_is_per_directory(dirs):
    """分组按目录独立：目录 a 的两个字幕打区分名；目录 b 没有视频、
    目标番号文件夹还不存在 → 退回保留原名（单成员组不打区分名）。"""
    src, dst, _ = dirs
    v = make_file(src / "a" / "ABP-123.mp4")
    s1 = make_file(src / "a" / "ABP-123-zh.srt")
    s2 = make_file(src / "a" / "ABP-123-eng.srt")
    s3 = make_file(src / "b" / "ABP-123-jpn.srt")
    planned = make_processor(dst, attachment_naming="跟随视频命名").plan(
        [result(v, "ABP-123"), result(s1, "ABP-123"), result(s2, "ABP-123"),
         result(s3, "ABP-123")]
    )
    targets = {(p.src.parent.name, p.src.name): p.dst.name for p in planned}
    assert targets[("a", "ABP-123-zh.srt")] == "ABP-123.zh.srt"
    assert targets[("a", "ABP-123-eng.srt")] == "ABP-123.eng.srt"
    assert targets[("b", "ABP-123-jpn.srt")] == "ABP-123-jpn.srt"


def test_multi_attachment_single_subtitle_unchanged(dirs):
    """单字幕不撞车 → 行为零变化（钉桩）。"""
    src, dst, _ = dirs
    v = make_file(src / "ABP-123.mp4")
    s = make_file(src / "ABP-123-zh-CN.srt")
    planned = make_processor(dst, attachment_naming="跟随视频命名").plan(
        [result(v, "ABP-123"), result(s, "ABP-123")]
    )
    targets = {p.src.name: p.dst.name for p in planned}
    assert targets["ABP-123-zh-CN.srt"] == "ABP-123.srt"


def test_multi_attachment_different_extensions_unchanged(dirs):
    """srt + ass 各一个 → 目标扩展名不同，不撞车 → 零变化。"""
    src, dst, _ = dirs
    v = make_file(src / "ABP-123.mp4")
    s1 = make_file(src / "ABP-123-zh.srt")
    a1 = make_file(src / "ABP-123-eng.ass")
    proc = FileProcessor(
        ProcessorConfig(
            target_directory=str(dst), move_to_extracted_folder=True,
            video_naming="保留原文件名", attachment_naming="跟随视频命名",
            existing_file_handling="重命名",
        ),
        video_exts=[".mp4"], attachment_exts=[".srt", ".ass"],
    )
    planned = proc.plan([result(v, "ABP-123"), result(s1, "ABP-123"),
                         result(a1, "ABP-123")])
    targets = {p.src.name: p.dst.name for p in planned}
    assert targets["ABP-123-zh.srt"] == "ABP-123.srt"
    assert targets["ABP-123-eng.ass"] == "ABP-123.ass"


def test_multi_attachment_three_subtitles(dirs):
    src, dst, _ = dirs
    v = make_file(src / "ABP-123.mp4")
    s1 = make_file(src / "ABP-123-zh.srt")
    s2 = make_file(src / "ABP-123-eng.srt")
    s3 = make_file(src / "ABP-123-jpn.srt")
    planned = make_processor(dst, attachment_naming="跟随视频命名").plan(
        [result(v, "ABP-123"), result(s1, "ABP-123"), result(s2, "ABP-123"),
         result(s3, "ABP-123")]
    )
    targets = {p.src.name: p.dst.name for p in planned}
    assert targets["ABP-123-zh.srt"] == "ABP-123.zh.srt"
    assert targets["ABP-123-eng.srt"] == "ABP-123.eng.srt"
    assert targets["ABP-123-jpn.srt"] == "ABP-123.jpn.srt"


def test_multi_attachment_by_code_naming(dirs):
    """按提取码命名模式同样生效（走 _plan_by_code 路径）。"""
    src, dst, _ = dirs
    v = make_file(src / "乱七八糟.mp4")
    s1 = make_file(src / "ABP-123-zh-CN.srt")
    s2 = make_file(src / "ABP-123-eng.srt")
    planned = make_processor(dst, video_naming="按提取码命名",
                             attachment_naming="按提取码命名").plan(
        [result(v, "ABP-123"), result(s1, "ABP-123"), result(s2, "ABP-123")]
    )
    targets = {p.src.name: p.dst.name for p in planned}
    assert targets["乱七八糟.mp4"] == "ABP-123.mp4"
    assert targets["ABP-123-zh-CN.srt"] == "ABP-123.zh-CN.srt"
    assert targets["ABP-123-eng.srt"] == "ABP-123.eng.srt"


def test_multi_attachment_keep_names_mode_ignored(dirs):
    """保留原文件名模式不生效：两个 ABP-123-eng.srt 撞车 → .01 兜底。"""
    src, dst, _ = dirs
    v = make_file(src / "ABP-123.mp4")
    s1 = make_file(src / "a" / "ABP-123-eng.srt")
    s2 = make_file(src / "b" / "ABP-123-eng.srt")
    planned = make_processor(dst).plan(          # 默认保留原文件名
        [result(v, "ABP-123"), result(s1, "ABP-123"), result(s2, "ABP-123")]
    )
    targets = {(p.src.parent.name, p.src.name): p.dst.name for p in planned}
    assert targets[("a", "ABP-123-eng.srt")] == "ABP-123-eng.srt"
    assert targets[("b", "ABP-123-eng.srt")] == "ABP-123-eng.01.srt"


def test_multi_attachment_disabled_by_config(dirs):
    """开关关掉（跟随模式）→ 回到裸撞车 + .01。"""
    src, dst, _ = dirs
    v = make_file(src / "ABP-123.mp4")
    s1 = make_file(src / "ABP-123-zh-CN.srt")
    s2 = make_file(src / "ABP-123-eng.srt")
    planned = make_processor(dst, attachment_naming="跟随视频命名",
                             multi_attachment=False).plan(
        [result(v, "ABP-123"), result(s1, "ABP-123"), result(s2, "ABP-123")]
    )
    targets = {p.src.name: p.dst.name for p in planned}
    assert targets["ABP-123-zh-CN.srt"] == "ABP-123.srt"
    assert targets["ABP-123-eng.srt"] == "ABP-123.01.srt"


def test_multi_attachment_multipart_part1(dirs):
    """多分段：附件的区分名拿 part1 的 stem 做主干。"""
    src, dst, _ = dirs
    v1 = make_file(src / "ABP-123-cd1.mp4", "aaaa")
    v2 = make_file(src / "ABP-123-cd2.mp4", "aaaa")
    s1 = make_file(src / "ABP-123-zh.srt")
    s2 = make_file(src / "ABP-123-eng.srt")
    proc = make_processor(dst, attachment_naming="跟随视频命名",
                          video_naming="按提取码命名", multipart_naming=True)
    planned = proc.plan([result(v1, "ABP-123"), result(v2, "ABP-123"),
                         result(s1, "ABP-123"), result(s2, "ABP-123")])
    targets = {p.src.name: p.dst.name for p in planned}
    assert targets["ABP-123-cd1.mp4"] == "ABP-123-part1.mp4"
    assert targets["ABP-123-cd2.mp4"] == "ABP-123-part2.mp4"
    assert targets["ABP-123-zh.srt"] == "ABP-123-part1.zh.srt"
    assert targets["ABP-123-eng.srt"] == "ABP-123-part1.eng.srt"


def test_multi_attachment_flat_mode(dirs):
    """平铺模式同样生效。"""
    src, dst, _ = dirs
    v = make_file(src / "ABP-123.mp4")
    s1 = make_file(src / "ABP-123-zh.srt")
    s2 = make_file(src / "ABP-123-eng.srt")
    planned = make_processor(dst, attachment_naming="跟随视频命名",
                             move_to_extracted_folder=False).plan(
        [result(v, "ABP-123"), result(s1, "ABP-123"), result(s2, "ABP-123")]
    )
    targets = {p.src.name: p.dst.name for p in planned}
    assert targets["ABP-123-zh.srt"] == "ABP-123.zh.srt"
    assert targets["ABP-123-eng.srt"] == "ABP-123.eng.srt"


def test_multi_attachment_existing_file_on_disk_numbered(dirs):
    """目标目录里已有 ABP-123.eng.srt → 区分名撞上已存在的文件 → .01。"""
    src, dst, _ = dirs
    v = make_file(src / "ABP-123.mp4")
    s1 = make_file(src / "ABP-123-zh.srt")
    s2 = make_file(src / "ABP-123-eng.srt")
    make_file(dst / "ABP-123" / "ABP-123.eng.srt", "旧的")
    planned = make_processor(dst, attachment_naming="跟随视频命名").plan(
        [result(v, "ABP-123"), result(s1, "ABP-123"), result(s2, "ABP-123")]
    )
    targets = {p.src.name: p.dst.name for p in planned}
    assert targets["ABP-123-zh.srt"] == "ABP-123.zh.srt"
    assert targets["ABP-123-eng.srt"] == "ABP-123.eng.01.srt"
    assert [p.status for p in planned] == ["move", "move", "rename"]


def test_multi_attachment_target_dir_fallback_branch(dirs):
    """源目录没视频、目标目录里有：两个附件都跟随它，区分名照打。"""
    src, dst, _ = dirs
    make_file(dst / "ABP-123" / "ABP-123某某标题.mp4")
    s1 = make_file(src / "ABP-123-zh.srt")
    s2 = make_file(src / "ABP-123-eng.srt")
    planned = make_processor(dst, attachment_naming="跟随视频命名").plan(
        [result(s1, "ABP-123"), result(s2, "ABP-123")]
    )
    targets = {p.src.name: p.dst.name for p in planned}
    assert targets["ABP-123-zh.srt"] == "ABP-123某某标题.zh.srt"
    assert targets["ABP-123-eng.srt"] == "ABP-123某某标题.eng.srt"


# ---------------------------------------------------------------------------
# 4. plan：跟随视频命名
# ---------------------------------------------------------------------------
def test_plan_follow_video_renames_attachment(dirs):
    src, dst, _ = dirs
    v = make_file(src / "ABP-123.mp4")
    s = make_file(src / "中文字幕.srt")
    planned = make_processor(dst, attachment_naming="跟随视频命名").plan(
        [result(v, "ABP-123"), result(s, "ABP-123")]
    )
    targets = {p.src.name: p.dst for p in planned}
    assert targets["ABP-123.mp4"] == dst / "ABP-123" / "ABP-123.mp4"
    assert targets["中文字幕.srt"] == dst / "ABP-123" / "ABP-123.srt"


def test_plan_follow_video_with_code_naming(dirs):
    src, dst, _ = dirs
    v = make_file(src / "random name.mp4")
    s = make_file(src / "sub.srt")
    planned = make_processor(
        dst, attachment_naming="跟随视频命名", video_naming="按提取码命名",
    ).plan([result(v, "ABP-123"), result(s, "ABP-123")])
    targets = {p.src.name: p.dst for p in planned}
    assert targets["random name.mp4"] == dst / "ABP-123" / "ABP-123.mp4"
    assert targets["sub.srt"] == dst / "ABP-123" / "ABP-123.srt"


def test_plan_follow_video_falls_back_without_video(dirs):
    """同目录没有视频时，附件退回普通命名规则。"""
    src, dst, _ = dirs
    s = make_file(src / "sub.srt")
    (op,) = make_processor(dst, attachment_naming="跟随视频命名").plan([result(s, "ABP-123")])
    assert op.dst == dst / "ABP-123" / "sub.srt"


def test_plan_follow_video_falls_back_with_multiple_videos(dirs):
    """同目录多于一个视频时不配对，附件同样退回。"""
    src, dst, _ = dirs
    v1 = make_file(src / "ABP-123.mp4")
    v2 = make_file(src / "ABP-124.mp4")
    s = make_file(src / "sub.srt")
    planned = make_processor(dst, attachment_naming="跟随视频命名").plan(
        [result(v1, "ABP-123"), result(v2, "ABP-124"), result(s, "ABP-123")]
    )
    targets = {p.src.name: p.dst for p in planned}
    assert targets["ABP-123.mp4"] == dst / "ABP-123" / "ABP-123.mp4"
    assert targets["ABP-124.mp4"] == dst / "ABP-124" / "ABP-124.mp4"
    assert targets["sub.srt"] == dst / "ABP-123" / "sub.srt"


def test_plan_follow_video_does_not_cross_directories(dirs):
    src, dst, _ = dirs
    v = make_file(src / "a" / "ABP-123.mp4")
    s = make_file(src / "b" / "sub.srt")
    planned = make_processor(dst, attachment_naming="跟随视频命名").plan(
        [result(v, "ABP-123"), result(s, "ABP-123")]
    )
    targets = {p.src.name: p.dst for p in planned}
    assert targets["sub.srt"] == dst / "ABP-123" / "sub.srt"   # 没被 a/ 里的视频带走

# ---------------------------------------------------------------------------
# 4b. plan：跟随视频命名——目标目录兜底
# ---------------------------------------------------------------------------
def test_follow_video_falls_back_to_target_dir(dirs):
    """源目录没有视频，但目标目录里已有 → 附件跟随目标目录里的视频。"""
    src, dst, _ = dirs
    # 目标目录里已有一个视频（模拟"用户之前已经移过视频了"）
    make_file(dst / "ABP-123" / "ABP-123 某某标题.mp4")
    # 现在扫描的是附件
    s = make_file(src / "ABP-123-zh-CN.srt")
    proc = make_processor(dst, attachment_naming="跟随视频命名")
    (op,) = proc.plan([result(s, "ABP-123")])
    assert op.dst == dst / "ABP-123" / "ABP-123 某某标题.srt"


def test_follow_video_prefers_source_dir_over_target(dirs):
    """源目录和目标目录都有视频时，跟随源目录的。"""
    src, dst, _ = dirs
    make_file(dst / "ABP-123" / "OLD-NAME.mp4")     # 目标目录里的旧视频
    v = make_file(src / "NEW-NAME.mp4")             # 源目录里这次要移动的视频
    s = make_file(src / "sub.srt")
    proc = make_processor(dst, attachment_naming="跟随视频命名")
    planned = proc.plan([result(v, "ABP-123"), result(s, "ABP-123")])
    targets = {p.src.name: p.dst for p in planned}
    assert targets["sub.srt"] == dst / "ABP-123" / "NEW-NAME.srt"
    assert targets["NEW-NAME.mp4"] == dst / "ABP-123" / "NEW-NAME.mp4"


def test_follow_video_target_dir_multiple_videos_falls_back(dirs):
    """目标目录里有多个视频 → 不猜，退回保留原名。"""
    src, dst, _ = dirs
    make_file(dst / "ABP-123" / "part1.mp4")
    make_file(dst / "ABP-123" / "part2.mp4")
    s = make_file(src / "中文字幕.srt")
    proc = make_processor(dst, attachment_naming="跟随视频命名")
    (op,) = proc.plan([result(s, "ABP-123")])
    assert op.dst == dst / "ABP-123" / "中文字幕.srt"


def test_follow_video_target_dir_missing_folder_falls_back(dirs):
    """目标目录里连番号文件夹都没有 → 退回保留原名。"""
    src, dst, _ = dirs
    s = make_file(src / "中文字幕.srt")
    proc = make_processor(dst, attachment_naming="跟随视频命名")
    (op,) = proc.plan([result(s, "ABP-123")])
    assert op.dst == dst / "ABP-123" / "中文字幕.srt"


def test_follow_video_flat_mode_does_not_look_in_target(dirs):
    """平铺模式不查目标目录，即使里面有同名视频。"""
    src, dst, _ = dirs
    make_file(dst / "ABP-123.mp4")                  # 平铺在目标目录里
    s = make_file(src / "中文字幕.srt")
    proc = make_processor(
        dst, attachment_naming="跟随视频命名",
        move_to_extracted_folder=False,
    )
    (op,) = proc.plan([result(s, "ABP-123")])
    assert op.dst == dst / "中文字幕.srt"              # 没有跟随


def test_follow_video_target_lookup_is_cached(dirs):
    """同一番号的第二个附件不会再读一遍目标目录（读到的是缓存结果）。"""
    src, dst, _ = dirs
    make_file(dst / "ABP-123" / "video.mp4")
    make_file(src / "a.srt")
    make_file(src / "b.srt")
    proc = make_processor(dst, attachment_naming="跟随视频命名")

    cache: dict[str, Path | None] = {}
    first = proc._find_target_video("ABP-123", cache=cache)
    assert first is not None

    # 目标目录里又多出一个视频：没有缓存的话，再查就会变成"多个视频 → 不跟"
    make_file(dst / "ABP-123" / "video2.mp4")
    second = proc._find_target_video("ABP-123", cache=cache)
    assert second == first


# ---------------------------------------------------------------------------
# 5. execute
# ---------------------------------------------------------------------------
def test_execute_moves_files_and_records_operations(dirs):
    src, dst, _ = dirs
    a = make_file(src / "ABP-123.mp4", "aaa")
    b = make_file(src / "SSIS-456.mp4", "bbb")
    proc = make_processor(dst)
    ops, success, skipped, failed = proc.execute(
        proc.plan([result(a, "ABP-123"), result(b, "SSIS-456")])
    )

    assert (success, skipped, failed) == (2, 0, 0)
    assert not a.exists() and not b.exists()
    assert (dst / "ABP-123" / "ABP-123.mp4").read_text(encoding="utf-8") == "aaa"
    assert (dst / "SSIS-456" / "SSIS-456.mp4").read_text(encoding="utf-8") == "bbb"

    assert [o.original_filename for o in ops] == ["ABP-123.mp4", "SSIS-456.mp4"]
    assert [o.target_filename for o in ops] == ["ABP-123.mp4", "SSIS-456.mp4"]
    assert [o.extracted_code for o in ops] == ["ABP-123", "SSIS-456"]
    assert ops[0].original_path == str(a)
    assert ops[0].moved_to == str(dst / "ABP-123" / "ABP-123.mp4")


def test_execute_creates_missing_target_directories(dirs):
    src, dst, base = dirs
    a = make_file(src / "ABP-123.mp4")
    target = base / "not" / "created" / "yet"
    proc = make_processor(target)
    proc.execute(proc.plan([result(a, "ABP-123")]))
    assert (target / "ABP-123" / "ABP-123.mp4").exists()


def test_execute_skips_skip_status(dirs):
    src, dst, _ = dirs
    a = make_file(src / "ABP-123.mp4", "new")
    make_file(dst / "ABP-123" / "ABP-123.mp4", "old")
    proc = make_processor(dst, existing_file_handling="跳过")
    seen: list[str] = []
    ops, success, skipped, failed = proc.execute(
        proc.plan([result(a, "ABP-123")]),
        progress=lambda i, t, op, s: seen.append(s),
    )

    assert (success, skipped, failed) == (0, 1, 0)
    assert ops == []
    assert seen == ["skip"]
    assert a.exists()                                       # 源文件原封不动
    assert (dst / "ABP-123" / "ABP-123.mp4").read_text(encoding="utf-8") == "old"


def test_execute_counts_missing_source_as_failed(dirs):
    src, dst, _ = dirs
    ghost = src / "gone.mp4"                                # 源文件已不在
    planned = [PlannedOperation(
        src=ghost, dst=dst / "ABP-123" / "gone.mp4",
        status="move", extracted_code="ABP-123",
    )]
    proc = make_processor(dst)
    seen: list[str] = []
    ops, success, skipped, failed = proc.execute(
        planned, progress=lambda i, t, op, s: seen.append(s)
    )

    assert (success, skipped, failed) == (0, 0, 1)
    assert seen == ["missing"]


def test_execute_overwrite_replaces_existing_file(dirs):
    src, dst, _ = dirs
    a = make_file(src / "ABP-123.mp4", "new")
    make_file(dst / "ABP-123" / "ABP-123.mp4", "old")
    proc = make_processor(dst, existing_file_handling="覆盖")
    ops, success, skipped, failed = proc.execute(proc.plan([result(a, "ABP-123")]))

    assert (success, skipped, failed) == (1, 0, 0)
    assert (dst / "ABP-123" / "ABP-123.mp4").read_text(encoding="utf-8") == "new"
    assert len(list((dst / "ABP-123").iterdir())) == 1


def test_execute_reports_error_when_target_directory_is_blocked(dirs):
    """目标位置被同名文件占住：计入失败，源文件不受影响。"""
    src, dst, _ = dirs
    a = make_file(src / "ABP-123.mp4", "keep me")
    make_file(dst / "ABP-123")                              # 挡住目录位置
    proc = make_processor(dst)
    seen: list[str] = []
    ops, success, skipped, failed = proc.execute(
        proc.plan([result(a, "ABP-123")]),
        progress=lambda i, t, op, s: seen.append(s),
    )

    assert (success, skipped, failed) == (0, 0, 1)
    assert len(seen) == 1 and seen[0].startswith("error:")
    assert a.read_text(encoding="utf-8") == "keep me"


def test_execute_progress_sequence(dirs):
    src, dst, _ = dirs
    a = make_file(src / "ABP-123.mp4")
    b = make_file(src / "ABP-124.mp4")
    make_file(dst / "ABP-124" / "ABP-124.mp4")              # b 冲突 → skip
    proc = make_processor(dst, existing_file_handling="跳过")
    seen: list[tuple[int, int, str]] = []
    proc.execute(
        proc.plan([result(a, "ABP-123"), result(b, "ABP-124")]),
        progress=lambda i, t, op, s: seen.append((i, t, s)),
    )
    assert seen == [(1, 2, "ok"), (2, 2, "skip")]


def test_execute_on_moved_reports_every_successful_move(dirs):
    """每成功移动一个就回调一次：命令行靠它在中途 Ctrl+C 时保住已移动部分的记录。"""
    src, dst, _ = dirs
    a = make_file(src / "ABP-123.mp4")
    b = make_file(src / "SSIS-456.mp4")
    gone = src / "MIDE-789.mp4"                             # 计划里有，文件已经不在
    proc = make_processor(dst)
    planned = proc.plan([
        result(a, "ABP-123"), result(b, "SSIS-456"), result(gone, "MIDE-789"),
    ])
    seen: list[MoveOperation] = []

    ops, success, _skipped, failed = proc.execute(planned, on_moved=seen.append)

    assert (success, failed) == (2, 1)
    assert seen == ops                                      # 回调内容与返回值一致
    assert [o.original_filename for o in seen] == ["ABP-123.mp4", "SSIS-456.mp4"]


def test_execute_empty_plan(dirs):
    _, dst, _ = dirs
    assert make_processor(dst).execute([]) == ([], 0, 0, 0)


def test_execute_extracted_code_is_empty_for_flat_layout(dirs):
    src, dst, _ = dirs
    a = make_file(src / "ABP-123.mp4")
    proc = make_processor(dst, move_to_extracted_folder=False)
    ops, *_ = proc.execute(proc.plan([result(a, "ABP-123")]))
    assert ops[0].extracted_code == ""


# ---------------------------------------------------------------------------
# 6. 记录与撤回
# ---------------------------------------------------------------------------
def test_save_and_load_operations_round_trip(dirs):
    _, _, base = dirs
    ops = [MoveOperation(
        original_path=r"C:\src\中文字幕.srt",
        moved_to=r"D:\dst\ABP-123\ABP-123.srt",
        original_filename="中文字幕.srt",
        target_filename="ABP-123.srt",
        extracted_code="ABP-123",
    )]
    path = base / "sub" / "ops.json"                        # 父目录会被建出来
    FileProcessor.save_operations(ops, path)

    assert FileProcessor.load_operations(path) == ops
    assert "中文字幕.srt" in path.read_text(encoding="utf-8")   # 中文不被转义


def test_undo_restores_files_and_removes_record(dirs):
    src, dst, base = dirs
    a = make_file(src / "sub" / "ABP-123.mp4", "aaa")
    b = make_file(src / "SSIS-456.mp4", "bbb")
    proc = make_processor(dst)
    ops, *_ = proc.execute(proc.plan([result(a, "ABP-123"), result(b, "SSIS-456")]))
    ops_file = base / "ops.json"
    proc.save_operations(ops, ops_file)

    success, failed = proc.undo(ops_file)

    assert (success, failed) == (2, 0)
    assert a.read_text(encoding="utf-8") == "aaa"
    assert b.read_text(encoding="utf-8") == "bbb"
    assert not (dst / "ABP-123" / "ABP-123.mp4").exists()
    assert not ops_file.exists()                            # 全部成功 → 记录被删


def test_undo_recreates_original_directory(dirs):
    src, dst, base = dirs
    a = make_file(src / "sub" / "ABP-123.mp4", "aaa")
    proc = make_processor(dst)
    ops, *_ = proc.execute(proc.plan([result(a, "ABP-123")]))
    ops_file = base / "ops.json"
    proc.save_operations(ops, ops_file)
    shutil.rmtree(src / "sub")                              # 原目录已被删掉

    assert proc.undo(ops_file) == (1, 0)
    assert a.read_text(encoding="utf-8") == "aaa"


def test_undo_keeps_record_when_something_is_missing(dirs):
    src, dst, base = dirs
    a = make_file(src / "ABP-123.mp4", "aaa")
    b = make_file(src / "SSIS-456.mp4", "bbb")
    proc = make_processor(dst)
    ops, *_ = proc.execute(proc.plan([result(a, "ABP-123"), result(b, "SSIS-456")]))
    ops_file = base / "ops.json"
    proc.save_operations(ops, ops_file)
    (dst / "ABP-123" / "ABP-123.mp4").unlink()              # 有一个已不在目标位置

    seen: list[str] = []
    success, failed = proc.undo(ops_file, progress=lambda op, s: seen.append(s))

    assert (success, failed) == (1, 1)
    assert "missing" in seen
    assert ops_file.exists()                                # 有失败 → 保留记录可重试
    assert b.exists() and not (dst / "SSIS-456" / "SSIS-456.mp4").exists()


def test_undo_missing_record_raises(dirs):
    _, dst, base = dirs
    with pytest.raises(FileNotFoundError):
        make_processor(dst).undo(base / "no-such-ops.json")


def test_undo_empty_record_keeps_file(dirs):
    _, dst, base = dirs
    ops_file = base / "ops.json"
    FileProcessor.save_operations([], ops_file)
    assert make_processor(dst).undo(ops_file) == (0, 0)
    assert ops_file.exists()                                # 什么都没做 → 不删记录


def test_undo_skips_when_original_path_is_occupied(dirs):
    """原路径又被占用时不覆盖：计入失败、保留记录、原因写进日志，交给用户处理。"""
    src, dst, base = dirs
    a = make_file(src / "ABP-123.mp4", "moved content")
    proc = make_processor(dst)
    ops, *_ = proc.execute(proc.plan([result(a, "ABP-123")]))
    ops_file = base / "ops.json"
    proc.save_operations(ops, ops_file)
    make_file(a, "someone else wrote here")                 # 原路径又出现同名文件

    seen: list[str] = []
    success, failed = proc.undo(ops_file, progress=lambda op, s: seen.append(s))

    assert (success, failed) == (0, 1)
    assert seen == ["occupied"]
    assert a.read_text(encoding="utf-8") == "someone else wrote here"       # 没被覆盖
    assert (dst / "ABP-123" / "ABP-123.mp4").read_text(encoding="utf-8") == "moved content"
    assert ops_file.exists()                                # 记录保留，处理完冲突可重试


def test_undo_counts_already_restored_file_as_done(dirs):
    """文件已经在原位（上一次撤回被中断）：算完成，不碰它，记录才能收尾删掉。"""
    src, dst, base = dirs
    a = make_file(src / "ABP-123.mp4", "aaa")
    proc = make_processor(dst)
    ops, *_ = proc.execute(proc.plan([result(a, "ABP-123")]))
    ops_file = base / "ops.json"
    proc.save_operations(ops, ops_file)
    shutil.move(str(dst / "ABP-123" / "ABP-123.mp4"), str(a))   # 用户/上次中断搬回去了

    seen: list[str] = []
    success, failed = proc.undo(ops_file, progress=lambda op, s: seen.append(s))

    assert (success, failed) == (1, 0)
    assert seen == ["already"]
    assert a.read_text(encoding="utf-8") == "aaa"
    assert not ops_file.exists()                            # 没有失败 → 记录收尾删掉


def test_undo_can_be_retried_after_partial_failure(dirs):
    """先失败一次的记录，补好现场后再撤回一次就能收尾（撤回是幂等的）。"""
    src, dst, base = dirs
    a = make_file(src / "ABP-123.mp4", "aaa")
    b = make_file(src / "SSIS-456.mp4", "bbb")
    proc = make_processor(dst)
    ops, *_ = proc.execute(proc.plan([result(a, "ABP-123"), result(b, "SSIS-456")]))
    ops_file = base / "ops.json"
    proc.save_operations(ops, ops_file)
    moved_b = dst / "SSIS-456" / "SSIS-456.mp4"
    moved_b.unlink()                                        # b 在目标位置不见了

    assert proc.undo(ops_file) == (1, 1)
    assert ops_file.exists()

    make_file(moved_b, "bbb")                               # b 又回来了

    assert proc.undo(ops_file) == (2, 0)                    # a 走 already，b 真的搬回去
    assert a.read_text(encoding="utf-8") == "aaa"
    assert b.read_text(encoding="utf-8") == "bbb"
    assert not ops_file.exists()
