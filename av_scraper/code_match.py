"""番号一致判断：两个番号是不是"同一个"。

核心本身就是处理番号的，匹配逻辑放在这里，插件共用（零第三方依赖，纯字符串函数）：

- **javDB**：搜索结果点击决策、行状态 / Excel 报告的 mismatch 列、封面命名；
- **SubtitleCat**：pick_best 在候选字幕里挑"番号一致"的；
- **Jellyfin NFO**：*不用*——文件夹名和 Excel 番号同出本软件生成的标准番号，
  正常逐字节一致，裸 dict 精确匹配即可；不一致会显示在 UI 上由用户手动处理。

三级判断（``is_consistent``），从强到弱依次尝试：

1. **提取器**：两边都能被 ``CodeExtractor`` 识别时，取标准形式再归一化比较
   （解决 ``ABP-123-C`` vs ``ABP-123-D`` 这类同番号不同后缀）；
2. **归一化直比**：``normalize_code`` 去分隔符/空格、统一大写、折叠 FC2PPV 后相等；
3. **双向包含 + 边界校验**：短的一方（归一化后）是长的一方的子串，且拼接处
   不越界——解决 ``4030-2090`` vs ``heydouga-4030-2090``。两个方向都查，
   "一致"是对称关系（旧版 javdb/parse.py 只查 target⊂scraped，反方向会漏）。

边界校验规则（沿用 f194d6b 调出来的实用主义版本，在**归一化后**的串上执行）：

- needle 以字母开头 → 前一字符不能是字母（``AB123`` 不匹配 ``XAB123``）；
- needle 以数字结尾 → 后一字符不能是数字（``4030-2090`` 不匹配 ``…-20901``）。

历史：第 1、3 级来自 javdb/parse.py 的 f194d6b（2026-10-31「优化javDB的番号
一致判断逻辑」），当时只有封面命名在用；本模块把它提升为核心组件，并补上
双向包含与统一归一化（去空格）。单测见 ``test/test_code_match.py``。
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # 运行期不需要，避免无谓的 import 链
    from .scraper import CodeExtractor

# 归一化时要去掉的分隔符与空白（用户拍板：统一去空格）
_SEPARATORS_RE = re.compile(r"[\s\-_]+")


def normalize_code(code: str) -> str:
    """番号归一化，用于比较。

    规则（全场唯一一份）：大写 → FC2PPV / FC2-PPV 折叠成 FC2 →
    去掉所有分隔符与空白（``-``、``_``、空格、制表符）。

    >>> normalize_code("abp-123") == normalize_code("ABP_123") == "ABP123"
    True
    >>> normalize_code("FC2PPV-1234567") == normalize_code("fc2-ppv-1234567")
    True
    """
    if not code:
        return ""
    s = str(code).upper()
    # 先折叠 FC2 变体（此时还带着分隔符，两种写法都要认）
    s = s.replace("FC2PPV", "FC2").replace("FC2-PPV", "FC2")
    return _SEPARATORS_RE.sub("", s)


def _contains_boundary(needle: str, haystack: str) -> bool:
    """needle 是否作为"完整番号"出现在 haystack 里（两者都已归一化）。

    边界规则见模块 docstring。找不到、或任一边界不过 → False。
    """
    if not needle or len(needle) > len(haystack):
        return False

    idx = haystack.find(needle)
    while idx != -1:
        left_ok = True
        if needle[0].isalpha() and idx > 0:
            if haystack[idx - 1].isalpha():
                left_ok = False

        right_ok = True
        end = idx + len(needle)
        if needle[-1].isdigit() and end < len(haystack):
            if haystack[end].isdigit():
                right_ok = False

        if left_ok and right_ok:
            return True
        idx = haystack.find(needle, idx + 1)
    return False


def is_consistent(
    target: str,
    scraped: str,
    extractor: CodeExtractor | None = None,
) -> bool:
    """综合判断目标番号和实际番号是否一致（三级，见模块 docstring）。

    ``extractor`` 可选：传了才走第①级（提取器标准化）；不传或某一边
    识别不出就落到第②、③级。任意一边为空串直接 False。
    """
    if not target or not scraped:
        return False

    # ① 提取器：两边都识别得出标准形式时，以标准形式为准
    if extractor is not None:
        t_code = extractor.extract(target)
        s_code = extractor.extract(scraped)
        if t_code and s_code:
            return normalize_code(t_code) == normalize_code(s_code)

    # ② 归一化直比
    t_norm = normalize_code(target)
    s_norm = normalize_code(scraped)
    if t_norm == s_norm:
        return True

    # ③ 双向包含 + 边界校验（对称：一致就该不分方向都成立）
    return (
        _contains_boundary(t_norm, s_norm)
        or _contains_boundary(s_norm, t_norm)
    )
