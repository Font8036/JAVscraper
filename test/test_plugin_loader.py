"""av_scraper.plugin_loader 的单元测试。

重点：版本号的来源——plugin.json（manifest）是唯一来源，
`instantiate_plugin` 实例化后把 `spec.version` 盖到实例属性上
（tab.py 的 version 类属性已删；关于页读的就是这个实例属性）。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from av_scraper.plugin_api import PluginContext
from av_scraper.plugin_loader import _load_spec, instantiate_plugin


def _make_plugin(work_dir: Path, name: str) -> Path:
    """造一个假插件目录：manifest + 只有 name 类属性的 tab.py。"""
    pdir = work_dir / "plugins" / name
    pdir.mkdir(parents=True)
    manifest = {
        "name": name,
        "version": "9.9.9",
        "entry": "tab:FakePlugin",
        "dependencies": [],
    }
    (pdir / "plugin.json").write_text(
        json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
    (pdir / "tab.py").write_text(
        "class FakePlugin:\n"
        "    name = 'Fake'\n"
        "\n"
        "    def __init__(self, ctx):\n"
        "        self.ctx = ctx\n",
        encoding="utf-8",
    )
    return pdir


def _ctx(pdir: Path) -> PluginContext:
    return PluginContext(
        app=None, app_config=None,
        config_path=pdir / "config.json",
        log_dir=pdir, plugin_dir=pdir,
        save_config=lambda: None,
    )


def _cleanup(name: str) -> None:
    sys.modules.pop(f"{name}.tab", None)
    sys.modules.pop(name, None)


def test_instantiate_stamps_manifest_version(work_dir):
    """插件类没有 version 类属性 → 实例的 version 来自 manifest。"""
    pdir = _make_plugin(work_dir, "fakeplug_a")
    try:
        spec = _load_spec(pdir)
        assert spec is not None
        assert spec.error is None
        assert spec.version == "9.9.9"

        plugin = instantiate_plugin(spec, _ctx(pdir))
        assert plugin is not None
        assert plugin.version == "9.9.9"
        # 类上没定义——拿到的是加载时盖的实例属性
        assert "version" not in type(plugin).__dict__
    finally:
        _cleanup("fakeplug_a")


def test_manifest_version_overrides_class_attribute(work_dir):
    """插件类自带旧式 version 类属性时，manifest 盖过它。"""
    pdir = _make_plugin(work_dir, "fakeplug_b")
    (pdir / "tab.py").write_text(
        "class FakePlugin:\n"
        "    name = 'Fake'\n"
        "    version = '0.0.1'      # 旧式类属性\n"
        "\n"
        "    def __init__(self, ctx):\n"
        "        self.ctx = ctx\n",
        encoding="utf-8",
    )
    try:
        spec = _load_spec(pdir)
        assert spec is not None
        plugin = instantiate_plugin(spec, _ctx(pdir))
        assert plugin.version == "9.9.9"
    finally:
        _cleanup("fakeplug_b")


def test_missing_version_falls_back_to_zero(work_dir):
    """manifest 没有 version 字段 → PluginSpec 默认 0.0.0，盖的也是它。"""
    pdir = _make_plugin(work_dir, "fakeplug_c")
    data = json.loads((pdir / "plugin.json").read_text(encoding="utf-8"))
    del data["version"]
    (pdir / "plugin.json").write_text(json.dumps(data), encoding="utf-8")
    try:
        spec = _load_spec(pdir)
        assert spec is not None
        assert spec.version == "0.0.0"
        plugin = instantiate_plugin(spec, _ctx(pdir))
        assert plugin.version == "0.0.0"
    finally:
        _cleanup("fakeplug_c")