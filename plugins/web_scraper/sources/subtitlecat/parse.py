"""解析搜索结果、语言映射、优先级排序。"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

from av_scraper.code_match import is_consistent


# ---- 语言映射 ----
_LANG_MAP = {
    "chinese": "中文",
    "chinese (simplified)": "简体中文",
    "chinese (traditional)": "繁体中文",
    "english": "英语",
    "japanese": "日语",
    "korean": "韩语",
    "spanish": "西班牙语",
    "french": "法语",
    "german": "德语",
    "russian": "俄语",
    "thai": "泰语",
    "vietnamese": "越南语",
    "italian": "意大利语",
    "portuguese": "葡萄牙语",
    "arabic": "阿拉伯语",
    "dutch": "荷兰语",
    "polish": "波兰语",
    "turkish": "土耳其语",
    "indonesian": "印尼语",
    "malay": "马来语",
}


def translate_lang(raw: str) -> str:
    if not raw:
        return ""
    key = raw.strip().lower()
    return _LANG_MAP.get(key, raw.strip())


# ---- 正则 ----
_TRANSLATED_RE = re.compile(
    r"\(\s*translated\s+from\s+([^)]+?)\s*\)",
    re.IGNORECASE,
)
_COUNT_RE = re.compile(
    r"(\d+)\s+subtitles?\s+found",
    re.IGNORECASE,
)


# ---- 数据类 ----
@dataclass
class SearchResult:
    title: str                    # 完整文本
    title_clean: str              # 去掉 (translated from Xxx) 后缀
    source_lang_raw: str          # 原始语言名，如 "Chinese"
    source_lang: str              # 映射后中文，如 "中文"
    translated_from_chinese: bool # 是否 translated from Chinese
    has_thumbs_up: bool
    downloads: int
    languages: int
    href: str


# ---- 工具函数 ----
def extract_result_count(text: str) -> int:
    if not text:
        return 0
    m = _COUNT_RE.search(text)
    return int(m.group(1)) if m else 0


def parse_title(raw: str) -> tuple[str, str, str, bool]:
    """返回 (去掉后缀的标题, 源语言原文, 源语言中文, 是否 from Chinese)。"""
    if not raw:
        return "", "", "", False
    m = _TRANSLATED_RE.search(raw)
    if not m:
        return raw.strip(), "", "", False

    lang_raw = m.group(1).strip()
    lang_cn = translate_lang(lang_raw)
    is_chinese = bool(re.search(r"\bChinese\b", lang_raw, re.IGNORECASE))

    clean = _TRANSLATED_RE.sub("", raw).strip()
    clean = re.sub(r"\s+", " ", clean).strip()
    return clean, lang_raw, lang_cn, is_chinese


# ---- 选择最佳结果 ----
def pick_best(
    results: list[SearchResult],
    target_code: str,
    extractor,  # CodeExtractor
) -> Optional[SearchResult]:
    """在「番号一致」的候选里挑最优。

    匹配走核心 code_match.is_consistent 的三级判断（提取器 → 归一化 →
    双向包含），比旧版"提取器 + 归一化直比"宽容：heydouga 这类提取器
    认不出的番号也能靠包含判一致。一条都不匹配时返回 None——调用方跳过下载。
    排序优先级：👍 > translated from Chinese > 下载量。
    """
    if not results:
        return None

    matched = [
        r for r in results
        if is_consistent(target_code, r.title_clean, extractor)
    ]
    if not matched:
        return None

    def sort_key(r: SearchResult):
        level2 = 1 if r.has_thumbs_up else 0
        level3 = 1 if r.translated_from_chinese else 0
        level4 = r.downloads
        return (level2, level3, level4)

    return max(matched, key=sort_key)