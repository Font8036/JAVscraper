"""code_match 单元测试：归一化规则 + 三级一致判断。

重点钉住的行为（都是真实踩过的）：

- **用户报的 BUG**：目标 ``4030-2090``、实际 ``heydouga-4030-2090`` 应判一致
  （提取器两边都认不出 → 靠第③级包含；旧版只查 target⊂scraped，
  反方向会漏，所以双向也要钉）；
- 归一化**去空格**（2026-12-10 拍板的新规则，旧 javdb/parse.py 不去）；
- 第①级提取器的"提前返回"语义：两边都识别得出时以标准形式为准——
  ``ABP-123-C`` vs ``ABP-123-D`` 有提取器判一致、没有判不一致；
- 边界校验的松紧：数字结尾查右邻（``…20901`` 拒绝）、字母开头查左邻
  （``XABP123`` 拒绝）；数字开头的目标不查左邻（实用主义，钉住现状）。

提取器用默认 ``ScraperConfig()`` 构造（532 个已知前缀），模块级建一次。
"""

from __future__ import annotations

from av_scraper.code_match import is_consistent, normalize_code
from av_scraper.config import ScraperConfig
from av_scraper.scraper import CodeExtractor

_EX = CodeExtractor(ScraperConfig())


# ---------------------------------------------------------------------------
# normalize_code：全场唯一一份归一化规则
# ---------------------------------------------------------------------------
def test_normalize_folds_case_and_separators():
    assert normalize_code("abp-123") == "ABP123"
    assert normalize_code("ABP_123") == "ABP123"
    # 空格也去（新规则；旧 javdb/parse.py 版本会留下空格）
    assert normalize_code("ABP 123") == "ABP123"
    assert normalize_code("abp\t123") == "ABP123"   # 制表符同理（\s）


def test_normalize_fc2_variants_fold_together():
    a = normalize_code("FC2PPV-1234567")
    b = normalize_code("FC2-PPV-1234567")
    c = normalize_code("fc2ppv1234567")
    d = normalize_code("FC2-1234567")
    assert a == b == c == d == "FC21234567"


def test_normalize_empty():
    assert normalize_code("") == ""


# ---------------------------------------------------------------------------
# is_consistent：无提取器（第②③级）
# ---------------------------------------------------------------------------
def test_bug_case_heydouga_is_consistent():
    # 用户报的 BUG：表格曾显示"不一致"。提取器两边都认不出，靠包含判定
    assert is_consistent("4030-2090", "heydouga-4030-2090") is True


def test_bug_case_reverse_direction_also_consistent():
    # 对称性：一致就该不分方向。旧版 _check_contains 只查 target⊂scraped，
    # 反方向（Excel 长、页面短）会漏——双向包含是这次组件化的决定之一
    assert is_consistent("heydouga-4030-2090", "4030-2090") is True


def test_space_variant_is_consistent():
    # normalize_code 去空格后第②级就能接住（不再依赖 _check_contains 的转横线）
    assert is_consistent("4030-2090", "HEYDOUGA 4030-2090") is True


def test_separator_and_case_differences():
    assert is_consistent("ABP-123", "abp123") is True
    assert is_consistent("FC2PPV-1234567", "FC2-1234567") is True


def test_unrelated_codes_are_not_consistent():
    assert is_consistent("ABP-123", "SW-456") is False


def test_empty_or_blank_inputs():
    assert is_consistent("", "ABP-123") is False
    assert is_consistent("ABP-123", "") is False
    # 纯空白：过了"非空"守卫，但归一化后是空串，不该崩也不该判一致
    assert is_consistent("ABP-123", "   ") is False


# ---------------------------------------------------------------------------
# 边界校验的松紧（钉住现状）
# ---------------------------------------------------------------------------
def test_right_digit_boundary_rejects():
    # 右邻是数字 → 那是另一个更长的番号，拒绝
    assert is_consistent("4030-2090", "heydouga-4030-20901") is False


def test_left_alpha_boundary_rejects():
    # 左邻是字母 → 前缀粘连的另一个番号，拒绝（两个方向都不成立）
    assert is_consistent("ABP-123", "XABP-123") is False


def test_digit_start_target_skips_left_check():
    # 数字开头的目标不查左邻——实用主义规则，钉住现状：
    # 目标来自 Excel 的完整番号，"2090" 出现在长串里也算一致
    assert is_consistent("2090", "heydouga-4030-2090") is True


# ---------------------------------------------------------------------------
# is_consistent：带提取器（第①级）
# ---------------------------------------------------------------------------
def test_extractor_stage_canonizes_suffix_variants():
    # 两边都识别得出 → 以标准形式为准：ABP-123-C / ABP-123-D 都是 ABP-123
    assert is_consistent("ABP-123-C", "ABP-123-D", _EX) is True
    # 没有提取器时第①级缺席，②③级都接不住这对 → False（钉住两级的差别）
    assert is_consistent("ABP-123-C", "ABP-123-D") is False


def test_extractor_stage_skipped_when_one_side_unrecognized():
    # extract("abp123") 是 None（没分隔符）→ 第①级跳过，落到第③级包含
    assert is_consistent("ABP-123-C", "abp123", _EX) is True


def test_bug_case_with_extractor_still_consistent():
    # heydouga 类番号提取器两边都认不出 → 第①级让路，第③级接住
    assert is_consistent("4030-2090", "heydouga-4030-2090", _EX) is True