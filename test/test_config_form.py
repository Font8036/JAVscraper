"""ConfigForm 分块 / 分行逻辑的单元测试（不创建窗口）。

``_split_blocks`` / ``_group_row_fields`` / ``_calc_label_width`` 都是不碰 Tk
的纯函数，直接挂在类上调用即可，不需要实例化 Frame。渲染本身（LabelFrame、
pack）由打开配置窗口目测；这里测的是容易改坏的划分规则：

- 隐式继承：不写 ``section`` 的字段跟随上一个块；
- 强制切断：显式写了 ``section``，哪怕与上一个同名也切;
- ``"Null"``（大小写不敏感）→ 无名框；``""`` / ``None`` → 平铺；
- hidden 字段在分块**之前**被过滤（``_build`` 的约定）；
- ``row_group`` 只把**相邻且同名**的字段聚成一行。

最后两条用真实的插件配置类做集成断言：JavDB 的首字段不写 section（平铺在
最上面），Jellyfin 的首字段就写 section（没有平铺块）——两种写法都要认。

对应的调用点见 widgets/config_form.py 的 ``_build``。
"""

from __future__ import annotations

import dataclasses
import importlib

from av_scraper.widgets.config_form import ConfigForm


# ---------------------------------------------------------------------------
# 工具：用 (字段名, metadata) 列表快速造一个临时 dataclass
# ---------------------------------------------------------------------------
def _spec_cls(name: str, specs: list[tuple[str, dict]]):
    ns = {
        fname: dataclasses.field(default="", metadata=meta)
        for fname, meta in specs
    }
    return dataclasses.make_dataclass(
        name, [(fname, str) for fname, _ in specs], namespace=ns,
    )


def _visible(cls):
    """与 ``ConfigForm._build`` 相同的过滤：hidden 字段不参与分块。"""
    return [f for f in dataclasses.fields(cls) if not f.metadata.get("hidden")]


def _blocks(cls) -> list[tuple[str, str, list[str]]]:
    """跑一遍分块，返回 [(类型, 名称, [字段名...]), ...] 方便断言。"""
    return [
        (kind, title, [f.name for f in fs])
        for kind, title, fs in ConfigForm._split_blocks(_visible(cls))
    ]


# ---------------------------------------------------------------------------
# _split_blocks：section 分块规则
# ---------------------------------------------------------------------------
def test_no_section_written_is_one_flat_block():
    cls = _spec_cls("A", [("a", {}), ("b", {}), ("c", {})])
    assert _blocks(cls) == [("flat", "", ["a", "b", "c"])]


def test_hidden_fields_are_filtered_before_splitting():
    # hidden 字段即使写了 section，也不该参与分块（_build 先过滤）
    cls = _spec_cls("B", [
        ("a", {}),
        ("h1", {"hidden": True, "section": "不该出现"}),
        ("b", {}),
    ])
    assert _blocks(cls) == [("flat", "", ["a", "b"])]


def test_explicit_section_starts_titled_block_and_later_fields_inherit():
    cls = _spec_cls("C", [
        ("a", {"section": "路径"}),
        ("b", {}),          # 隐式继承「路径」
        ("c", {}),
    ])
    assert _blocks(cls) == [("titled", "路径", ["a", "b", "c"])]


def test_fields_before_first_section_stay_flat():
    cls = _spec_cls("D", [
        ("a", {}),                       # 第一个字段没写 section → 平铺块
        ("b", {"section": "路径"}),      # 显式 section 把上面的平铺块切断
        ("c", {}),
    ])
    assert _blocks(cls) == [
        ("flat", "", ["a"]),
        ("titled", "路径", ["b", "c"]),
    ]


def test_empty_string_and_none_return_to_flat():
    cls = _spec_cls("E", [
        ("a", {"section": "X"}),
        ("b", {}),
        ("c", {"section": ""}),          # 显式空串 → 切回平铺
        ("d", {}),                       # 继承平铺块
    ])
    assert _blocks(cls) == [
        ("titled", "X", ["a", "b"]),
        ("flat", "", ["c", "d"]),
    ]

    cls2 = _spec_cls("E2", [("a", {"section": None})])
    assert _blocks(cls2) == [("flat", "", ["a"])]


def test_null_is_untitled_case_insensitive():
    cls = _spec_cls("F", [
        ("a", {"section": "Null"}),
        ("b", {}),
        ("c", {"section": "null"}),      # 大小写不敏感，但仍是显式 section → 切断
        ("d", {"section": "NULL"}),
    ])
    assert _blocks(cls) == [
        ("untitled", "", ["a", "b"]),
        ("untitled", "", ["c"]),
        ("untitled", "", ["d"]),
    ]


def test_same_name_written_twice_splits_into_two_blocks():
    # 文档约定：连续写两次同名 section，强制切成两个独立的框
    cls = _spec_cls("G", [
        ("a", {"section": "参数"}),
        ("b", {}),
        ("c", {"section": "参数"}),      # 同名也切断
    ])
    assert _blocks(cls) == [
        ("titled", "参数", ["a", "b"]),
        ("titled", "参数", ["c"]),
    ]


# ---------------------------------------------------------------------------
# 真实插件配置的集成断言（import 放在用例内部，避免收集阶段拉 Tk/playwright）
# ---------------------------------------------------------------------------
def test_javdb_config_real_layout():
    cls = getattr(
        importlib.import_module("web_scraper.sources.javdb.config"),
        "JavdbSourceConfig",
    )
    # base_url 不写 section → 平铺在最上面；之后两个具名框
    assert _blocks(cls) == [
        ("flat", "", ["base_url"]),
        ("titled", "路径", [
            "input_excel", "cover_dir", "output_csv", "output_excel",
            "state_file",
        ]),
        ("titled", "参数", [
            "show_browser", "browser_channel", "request_delay",
            "page_timeout", "max_retries", "skip_existing_covers",
            "save_state_on_exit", "notify_sound", "notify_toast",
        ]),
    ]


def test_jellyfin_config_real_layout():
    cls = getattr(
        importlib.import_module("jellyfin_nfo.config"),
        "JellyfinNfoConfig",
    )
    # 首字段就写了 section → 没有平铺块，三个具名框
    assert _blocks(cls) == [
        ("titled", "路径", ["input_excel", "movie_root", "cover_source_dir"]),
        ("titled", "Excel 解析", [
            "sheet_index", "header_row", "code_column", "cover_column",
            "title_column", "actor_columns", "rating_columns",
            "genre_columns", "personal_comment_columns",
            "user_comment_columns",
        ]),
        ("titled", "NFO 选项", [
            "nfo_mode", "cover_naming", "copy_cover", "overwrite_existing",
            "skip_existing_covers",
        ]),
    ]


# ---------------------------------------------------------------------------
# _group_row_fields：row_group 只聚相邻同名字段
# ---------------------------------------------------------------------------
def test_group_row_fields_groups_adjacent_same_name():
    cls = _spec_cls("H", [
        ("a", {"row_group": "x"}),
        ("b", {"row_group": "x"}),       # 相邻同名 → 同一行
        ("c", {}),                        # 无组 → 单独一行，并切断缓冲
        ("d", {"row_group": "x"}),       # 同名但不相邻 → 另起一行
    ])
    rows = ConfigForm._group_row_fields(_visible(cls))
    assert [[f.name for f in row] for row in rows] == [
        ["a", "b"], ["c"], ["d"],
    ]


# ---------------------------------------------------------------------------
# _calc_label_width：只按独立成行的长条输入框字段计算
# ---------------------------------------------------------------------------
def test_calc_label_width_skips_bool_list_and_row_grouped():
    cls = _spec_cls("I", [
        ("a", {"label": "站点地址", "kind": "str"}),          # 参与：4 CJK + ":"
        ("b", {"label": "很长很长的布尔标签", "kind": "bool"}),  # bool 跳过
        ("c", {"label": "清单", "kind": "list"}),               # list 跳过
        ("d", {"label": "超时", "kind": "int",                  # row_group 跳过
               "row_group": "g"}),
    ])
    # "站点地址:" = 4×1.8 + 1 = 8.2 → int() = 8
    assert ConfigForm._calc_label_width(_visible(cls)) == 8


def test_calc_label_width_has_a_floor():
    cls = _spec_cls("J", [("a", {"label": "x", "kind": "bool"})])
    assert ConfigForm._calc_label_width(_visible(cls)) == 6