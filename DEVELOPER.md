# AV 文件名刮削与整理工具 — 开发者文档

面向想阅读源码、扩展功能或自行构建的开发者。普通使用请看 **[README.md](README.md)**；具体插件的使用和实现见各插件目录下的文档。

---

## 目录

- [项目定位与设计原则](#项目定位与设计原则)
- [目录结构](#目录结构)
- [环境搭建](#环境搭建)
- [核心模块](#核心模块)
  - [scraper.py](#scraperpy)
  - [code_match.py](#codematchpy)
  - [processor.py](#processorpy)
  - [reports.py](#reportspy)
  - [fileio.py](#fileiopy)
  - [config.py](#configpy)
  - [paths.py](#pathspy)
  - [cli.py](#clipy)
  - [texts.py](#textspy)
- [Widgets 组件库](#widgets-组件库)
  - [ConfigForm](#configform)
  - [SortableTreeview](#sortabletreeview)
  - [Stopwatch](#stopwatch)
  - [HistoryPathInput](#historypathinput)
  - [ToolTip / QuestionMark / LabelWithTip](#tooltip-questionmark-labelwithtip)
- [GUI 层](#gui-层)
  - [主窗口](#主窗口)
  - [配置窗口](#配置窗口)
  - [Tab 通用模式](#tab-通用模式)
- [插件系统](#插件系统)
  - [接口约定](#接口约定)
  - [加载流程](#加载流程)
  - [plugin.json 格式](#pluginjson-格式)
  - [源（Source）子结构](#源source子结构)
  - [开发一个新插件](#开发一个新插件)
  - [内置插件一览](#内置插件一览)
- [构建与分发](#构建与分发)
  - [三个版本的区别](#三个版本的区别)
  - [核心版](#核心版)
  - [完整版](#完整版)
  - [命令行版（控制台）](#命令行版控制台)
  - [分发（7z 压缩包）](#分发7z-压缩包)
- [测试](#测试)
- [扩展点](#扩展点)
- [已知限制](#已知限制)
- [版本与兼容](#版本与兼容)

---

## 项目定位与设计原则

- **核心零依赖**。除标准库外不引入任何第三方包，核心版解压后约 37 MB（压缩包约 11 MB）。
- **发布形态是"多文件文件夹 + 压缩包"**。从 v0.5.0 起三个版本统一用 PyInstaller `-D`（目录模式）打包、7z 分发：单文件 exe 每次启动都要自解压，行为特征容易被 Windows Defender / SmartScreen 误拦；多文件目录误判明显更少，启动也更快。
- **核心与 GUI 解耦**。`scraper` / `processor` / `reports` 是纯逻辑，可单测、可 CLI、可接任意 GUI。
- **配置即数据**。所有可调项都是 dataclass 字段，GUI 依据 metadata 自动生成控件，加字段不改 UI 代码。
- **插件与核心彻底分离**。核心不 import 插件的任何业务模块，只通过 `plugin_api.py` 约定接口。
- **插件内部再分"源"**。一个插件可以包含多个独立的功能单元（如 `web_scraper` 下有 JavDB 信息和字幕猫两个源），源之间彼此隔离。
- **UI 组件化**。表格、配置表单、路径输入等重复结构抽成组件，放在 `widgets/` 目录供核心和插件共同使用。
- **单文件入口 + 打包脚本**。源码和打包共用同一份代码，通过 `run.py` / `run_full.py` 区分核心版与完整版。

---

## 目录结构

```
JAVscraper/
├── pyproject.toml
├── README.md                       # 面向用户
├── DEVELOPER.md                    # 面向开发者（本文件）
├── .gitignore
├── .vscode/
│   └── settings.json               # 需将 "plugins" 加入 analysis.extraPaths
│
├── run.py                          # 核心版入口（不带参数=图形界面，带参数=命令行）
├── run_full.py                     # 完整版入口（内置所有插件）
├── run_cli.py                      # 控制台版入口（只打命令行，不含 Tk）
├── 清除缓存.bat                     # 递归清理 __pycache__
│
├── config.json                     # 核心配置，首次运行自动生成
├── scraper_config.json             # 爬虫插件配置，自动生成
├── jellyfin_nfo_config.json        # Jellyfin NFO 插件配置，自动生成
├── log/                            # 输出与日志，自动生成
│
├── plugins/                        # 插件目录
│   ├── web_scraper/                # 爬虫插件
│   │   ├── plugin.json
│   │   ├── README.md               # 插件文档
│   │   ├── __init__.py
│   │   ├── config.py               # ScraperPluginConfig：各源子配置聚合
│   │   ├── tab.py                  # WebScraperPlugin：内部子 Notebook
│   │   ├── shared/                 # 插件内公共能力
│   │   │   ├── browser.py          # BrowserSession：Playwright 会话
│   │   │   └── notify.py           # 声音 / 系统通知
│   │   └── sources/                # 各个爬取源
│   │       ├── __init__.py         # Source 协议 + SOURCES 注册表
│   │       ├── javdb/              # JavDB 信息源
│   │       │   ├── __init__.py
│   │       │   ├── config.py       # JavdbSourceConfig
│   │       │   ├── fetch.py
│   │       │   ├── parse.py
│   │       │   ├── report.py
│   │       │   └── source.py       # JavdbSource（UI + Source 协议）
│   │       └── subtitlecat/        # 字幕猫源
│   │           ├── __init__.py
│   │           ├── config.py       # SubtitleCatConfig
│   │           ├── fetch.py
│   │           ├── parse.py
│   │           ├── report.py
│   │           └── source.py       # SubtitleCatSource
│   │
│   └── jellyfin_nfo/               # Jellyfin NFO 插件
│       ├── plugin.json
│       ├── README.md
│       ├── __init__.py
│       ├── config.py
│       ├── parser.py
│       ├── excel_reader.py
│       ├── image_extractor.py
│       ├── nfo_builder.py
│       ├── organizer.py
│       └── tab.py                  # 兼作插件与配置页提供者
│
├── test/                           # 测试与生成脚本
│   ├── conftest.py                 # 共用夹具（真实文件占用 / 可写临时目录）
│   ├── gen_test_files.py           # 造一批测试文件，用来验证扫描
│   ├── import_smoke.py             # 把所有模块 import 一遍（改注解 / import 后跑）
│   ├── test_scraper.py             # 番号提取 / 扫描的单元测试（pytest）
│   ├── test_processor.py           # 移动 / 撤回的单元测试（pytest）
│   ├── test_config.py              # 配置读写与"改了要提示"的单元测试
│   ├── test_gui_text.py            # 提醒 / 日志文案函数的单元测试
│   ├── test_fileio.py              # 原子写 / 占用识别 / 备选文件名的单元测试
│   ├── test_save_guard.py          # 保存失败三按钮处置流程的单元测试
│   ├── test_plugin_poll.py         # 插件轮询（重入 / 异常后仍能继续）的单元测试
│   ├── test_cli.py                 # 命令行模式（含 GBK 控制台安全）的单元测试
│   ├── test_plugin_config.py       # 插件配置原子写的单元测试
│   ├── test_config_form.py         # ConfigForm section 分块 / 分行逻辑的单元测试（不建窗口）
│   ├── test_jellyfin_progress.py   # Jellyfin 进度文案格式化的单元测试
│   ├── test_code_match.py          # 番号一致判断三级逻辑的单元测试
│   ├── test_ask_string.py          # ask_string 输入框（构建层）的单元测试
│   ├── test_plugin_loader.py       # 插件加载（版本来源）的单元测试
│   └── test_main.py                # 入口分发 + GUI 交接的单元测试
│
└── av_scraper/                     # 主包
    ├── __init__.py                 # __version__
    ├── __main__.py                 # 入口分发（无参数=GUI，有参数=CLI）
    ├── paths.py                    # 定位 config/log/plugins
    ├── defaults.py                 # 默认前缀与扩展名
    ├── config.py                   # AppConfig / ScraperConfig / ProcessorConfig
    ├── scraper.py                  # 文件名解析
    ├── code_match.py               # 番号一致判断（插件共用）
    ├── processor.py                # 文件移动 / 撤回
    ├── reports.py                  # JSON / TXT / CSV 导出
    ├── fileio.py                   # 写文件的公共处理（原子替换 / 占用识别）
    ├── texts.py                    # 窗口与命令行共用的文案
    ├── cli.py                      # 命令行模式（scan / move / undo / config）
    ├── plugin_api.py               # 插件接口定义（PluginContext）
    ├── plugin_loader.py            # 插件发现与加载
    ├── widgets/                    # 可复用 UI 组件
    │   ├── __init__.py
    │   ├── config_form.py          # ConfigForm / _split_blocks（section 分块）
    │   ├── history_path.py         # HistoryPathInput
    │   ├── save_guard.py           # 保存失败（文件被占用）的三按钮处置窗
    │   ├── sortable_treeview.py    # SortableTreeview / Column（列宽记忆、多行复制）
    │   ├── stopwatch.py            # Stopwatch（状态栏计时）
    │   └── tooltip.py              # ToolTip / QuestionMark / LabelWithTip
    └── gui/
        ├── __init__.py
        ├── common.py               # QueueLogHandler / human_size
        ├── app.py                  # 主窗口（含插件加载、状态栏）
        ├── config_window.py        # ConfigPage / ConfigWindow（统一配置窗口）
        ├── dialogs.py              # 关于窗口 / 检查更新 / ask_string 输入框
        ├── scan_tab.py
        └── move_tab.py
```

---

## 环境搭建

### 源码运行

```bash
git clone https://github.com/Font8036/JAVscraper.git
cd JAVscraper
pip install -e .
```

### 开发环境（含打包、测试）

```bash
pip install -e ".[dev]"
```

### 插件依赖

```bash
# 爬虫插件（包含 JavDB + 字幕猫）
pip install -e ".[web_scraper]"
playwright install msedge

# Jellyfin NFO 插件
pip install -e ".[jellyfin]"

# 所有插件
pip install -e ".[full]"
```

### VSCode 建议配置

`.vscode/settings.json`：

```json
{
  "python.analysis.extraPaths": [".", "plugins"],
  "python.defaultInterpreterPath": "<你的解释器路径>"
}
```

### 清理缓存

项目根目录的 `清除缓存.bat` 会递归清理所有 `__pycache__` 目录。**改了插件代码后，如果行为不符预期，先双击它一次再重启程序**——这是避免"改了代码但 Python 加载的还是旧 pyc"这类诡异问题的常用手段。

---

## 核心模块

### scraper.py

**职责**：从文件名提取标准代码。

**关键类**：`CodeExtractor(config: ScraperConfig)`

- 构造时预编译所有正则，`scan_directory` 里不再做编译；
- 三种识别策略，按优先级：FC2 → 字母前缀 → 6 位数字前缀；
- 前缀按**长度降序**匹配，保证最长优先（如 `ABCD` 优先于 `BCD`）；
- 前缀列表在构造时**去重**（`sorted(set(...))`），配置里可以有重复项；
- 大小写不敏感：匹配前输入被 `.upper()`，前缀也在编译时统一大写。

**数据类**：`ScrapeResult`

```python
@dataclass
class ScrapeResult:
    file_path: str
    filename: str
    extracted_code: str
    status: str         # "extracted" | "original"
    file_size: int
    inherited: bool = False   # 是否为父目录继承
```

**扫描接口**：

```python
def scan_directories(          # GUI 与 CLI 都走这个入口
    self,
    directories: Sequence[str | Path],
    recursive: bool | None = None,
    progress: Callable[[ScrapeResult], None] | None = None,
    on_total: Callable[[int], None] | None = None,
    on_skipped: Callable[[list[tuple[Path, Path]]], None] | None = None,
) -> list[ScrapeResult]: ...

def scan_directory(            # 单目录包装
    self,
    directory: str | Path,
    recursive: bool | None = None,
    progress: Callable[[ScrapeResult], None] | None = None,
    on_total: Callable[[int], None] | None = None,
) -> list[ScrapeResult]: ...
```

**注意点**：

- 目录遍历用 `os.scandir` 递归实现（`_collect_candidates`），比 `rglob` 快 3~5 倍；`entry.is_file()` 走系统缓存，尽量别对每个条目再 `stat` 一次；
- 总数回调 `on_total` 在收集完成后触发一次；单文件回调 `progress` 在每个文件处理完后触发；
- **多目录先裁剪再扫**：`scan_directories` 会规范化路径、去重，并把被上级目录包住的目录剔掉，一次性通过 `on_skipped(pairs)` 报出去——`pairs` 是 `list[tuple[Path, Path]]`，每项是 `(被跳过的目录, 覆盖它的目录)`（GUI 写日志、CLI 每个打一行 stderr 提醒）。不这么做，同一批文件会被扫两遍，`-partN` 编号和"父目录继承"都会算错；
- 从父目录继承番号：文件名匹配失败时，尝试用父文件夹名再匹配一次。这是为了处理 `ABP-123/xxx.mp4` 这种"文件夹带番号、文件名不带"的结构。继承来的结果同样算 `status == "extracted"`（`inherited=True` 只是标记来源），所以移动阶段照常处理。

**扩展识别规则**：

1. 在 `_compile_patterns` 里按需新增预编译正则集合；
2. 在 `extract()` 里按优先级调用新的匹配方法；
3. 注意返回的是标准化代码（如 `ABC-123`），大小写和分隔符统一。

---

### code_match.py

**职责**：番号一致判断——两个番号是不是"同一个"。插件共用，零第三方依赖、纯字符串函数。

**接口**：

```python
normalize_code(code) -> str
is_consistent(target, scraped, extractor=None) -> bool
```

- `normalize_code`：全场唯一一份归一化规则——大写 → FC2PPV / FC2-PPV 折叠成 FC2 → 去掉 `-`、`_`、空格、制表符；
- `is_consistent` 三级判断：① 两边都能被 `CodeExtractor` 识别时取标准形式再比（`ABP-123-C` vs `ABP-123-D`）——extractor 可选，不传或某边识别不出就落到下一级；② 归一化直比；③ **双向**包含 + 边界校验（needle 字母开头查左邻非字母、数字结尾查右邻非数字）——解决 `4030-2090` vs `heydouga-4030-2090`；
- "一致"是对称关系，两个方向都查（旧版 javdb/parse.py 只查 target⊂scraped，反方向会漏）。

**采纳地图**：

| 调用点 | 用法 |
|---|---|
| javDB fetch 点击决策 | `is_consistent(keyword, 列表项番号文本, extractor)`，第一条命中就点它 |
| javDB 行状态 / Excel mismatch 列 | `source._update_row`、`report.build_excel`（extractor 由调用方传入） |
| javDB 封面命名 | `get_cover_stem` / `find_existing_cover`（f194d6b 起就在用） |
| SubtitleCat pick_best | `is_consistent(target, title_clean, extractor)` 过滤候选 |
| Jellyfin NFO | **不接**——文件夹名与 Excel 番号同出本软件的标准番号，逐字节精确匹配即可；不一致显示在 UI 上由用户手动处理 |

**历史**：第①③级来自 f194d6b（2026-10-31）javdb/parse.py 的 `is_consistent` / `_check_contains`，当时只有封面命名在用；本次提升为核心组件，补上双向包含与统一归一化（去空格）。单测：`test/test_code_match.py`。

---

### processor.py

**职责**：按刮削结果规划并执行文件移动。

**关键类**：`FileProcessor(config: ProcessorConfig)`

**核心流程**：

```
results(JSON list) --plan--> [PlannedOperation] --execute--> [MoveOperation]
```

- `plan()` 是**纯计算**，不碰磁盘。冲突策略（`skip` / `overwrite` / `rename`）在此阶段决定；
- `execute()` 才真正动文件，并在执行后返回 `MoveOperation` 列表，供落盘供撤回；
- `undo()` 按 `move_operations.json` 记录逆向操作。

**数据类**：

```python
@dataclass
class PlannedOperation:
    src: Path
    dst: Path
    status: str               # "move" | "rename" | "skip" | "overwrite"
    extracted_code: str = ""  # 番号，供移动页表格显示

@dataclass
class MoveOperation:
    original_path: str
    moved_to: str
    original_filename: str
    target_filename: str
    extracted_code: str
```

**注意点**：

- `plan()` 里用 `taken: set[str]` 跟踪本次已规划的目标路径，避免同批次内的冲突；
- 撤回记录只保留最近一次，`undo()` 成功后会删除记录文件。**如果撤回部分失败，记录文件保留**，用户可以再次重试；
- 移动操作前会 `mkdir -p` 目标目录；`overwrite` 会先 `unlink` 再 `move`。

**执行与预览一致性**：

移动页的做法是"预览时把 `PlannedOperation` 列表缓存下来，执行时**直接用它**"，不再重新 plan。这样保证"执行的" = "看到的"。用户如果改了输入 JSON 但没重新预览，执行时用的是旧计划。

**附件跟随视频命名（follow_video）`FileProcessor._plan_follow_video` 的实现**：
```
按 src.parent 分组
↓
每组内：源目录里有几个视频？
├── 恰好一个 → 附件跟随它
└── 0 个 / 多个
↓
附件逐个查目标目录
↓
目标/<code>/ 里有几个视频？
├── 恰好一个 → 附件跟随它
└── 0 个 / 多个 → 退回 attachment_naming 的其他规则
```
**设计要点**：

- **源目录优先**：源目录里有视频时不会去看目标目录。理由：源目录里的是
  "这次正在处理的东西"，语义上比目标目录里的旧文件更贴近用户意图。
- **"恰好一个"是硬性条件**：多个视频意味着配对是模糊的（分段视频、
  误放），工具不做猜测。
- **平铺模式不查目标目录**：没有番号子文件夹，无从定位。
- **缓存**：`_find_target_video` 用 `code → Path | None` 缓存，
  每次 `plan()` 调用内有效。相同番号的多个附件只查一次目录。
- **文件扩展名判断**：视频 / 附件的分类依据是 `ScraperConfig` 的
  `video_extensions` / `attachment_extensions`（由 `MoveTab` 构造
  `FileProcessor` 时传入）。

**不处理的边界**：

| 情况 | 行为 |
|---|---|
| 目标目录不存在 | 退回保留原文件名 |
| 目标/<code>/ 不存在 | 退回保留原文件名 |
| 目标/<code>/ 里没有视频 | 退回保留原文件名 |
| 目标/<code>/ 里多个视频 | 退回保留原文件名 |
| 平铺模式 | 只跟随源目录视频，不查目标目录 |

**多附件文件支持 `config.multi_attachment`（默认开）**：

同一视频有多个同扩展名附件（常见于多来源下载的字幕）会撞到同一个目标名。开启后，撞车组里的每个附件改名为「视频名.附件剩余名」：

```
按源目录分组（跟随模式）/ 按目标路径分组（按提取码模式）
↓
组内基础目标相同的附件 ≥2 个 → 每个成员算剩余名：
    剩余名 = 附件 stem 剥掉自己的 extracted_code（大小写不敏感，
             掐头去尾的 - _ . 空格也掐掉；不含码则整个 stem 保留）
    剩余名非空 → 「基础目标 stem.剩余名.扩展名」
    剩余名为空（附件原名就是「视频名.扩展名」）→ 保留裸目标
↓
改完名照旧进 _resolve_conflict（.01 是安全网）
```

- **为什么是 `.` 分隔**：Jellyfin 关联外挂字幕要求文件名去扩展名后以视频 stem 为前缀、且紧跟字符是 `.`（分隔符只认 `.`）。`ABP-123_01.srt` 挂不上视频（孤儿文件）；`ABP-123.zh-CN.srt` / `ABP-123.eng.srt` 都挂得上——`eng` 还会被 Jellyfin 认成语言码（ISO 639-2），`zh-CN` 不认（jellyfin#6302）落为标题残留，但不再是孤儿、来源信息保留；
- **只剥提取码**：用记录自带的 `extracted_code`（扫描页产生的），不引入新的边界猜测；`_strip_code` 是模块级纯函数；
- **分组按源目录**（跟随模式，与 `_plan_follow_video` 的「每个源目录独立处理」哲学一致）：别的目录单独来的一个字幕保留原名/裸名；
- **按提取码命名模式**走 `_plan_by_code`，全批按目标路径分组；
- **保留原文件名模式不生效**（不改附件名）；门禁在 `_multi_attachment_on`；
- **单字幕 / 不同扩展名**不撞车 → 零行为变化；
- 多分段时附件跟 part1 的 stem 做主干（`ABP-123-part1.zh.srt`）。

测试：`test_strip_code_variants` + `test_processor.py` 的 3c 节 17 条。

---

### reports.py

**职责**：扫描结果导出。

**函数**：

- `make_run_directory(base) -> Path`：按 `YYYYMMDD_HHMMSS` 建时间戳目录；
- `save_json(results, path)`
- `save_text_report(results, path)`
- `save_csv(results, path)`
- `cleanup_old_runs(base, max_runs)`：只删 `base` 下**命名符合 `YYYYMMDD_HHMMSS`（15 字符）的目录**，按名字倒序保留最新 `max_runs` 个；`max_runs <= 0` 直接返回（= 不清理）。`shutil.rmtree(..., ignore_errors=True)`，删不掉就算了。GUI 的扫描完成和 CLI 的 `scan` 都调它。

**输出格式**：

| 文件 | 内容 |
|---|---|
| `scraper_results.json` | 供 processor 读取的完整结果（文件名取 `scraper.output_filename`，该配置项已隐藏，但字段仍然存在） |
| `extraction_report.txt` | 人可读，含统计、明细与图例（`✓` 提取 / `↳` 继承 / `✎` 手动修改 / `✗` 未识别） |
| `extraction_table.csv` | 三列（文件名 / 提取码 / 来源）+ 统计信息，来源区分"文件名 / 父目录继承 / 手动修改" |

---

### fileio.py

写文件的公共处理（纯标准库、不依赖 Tk，核心与插件共用）：

- `write_via_temp()`：先写同目录临时文件，再 `os.replace` 替换。写到一半崩了也不会留下半截文件 —— 配置保存、报告导出用它就够。
- `temp_path_for()` + `publish()`：**拆开的两步**，给"用户可能开着看"的文件用（爬虫的 xlsx）。生成（慢，留在 worker 线程）与发布（毫秒级）分开之后，遇到文件被占用时**重试只需要重做发布**，不必重新爬一遍。
- `classify_save_error()`：把失败归类成"被占用 / 磁盘满 / 其它"，好让上层用人话告诉用户；它会解包 xlsxwriter 包在 `args[0]` 里的 `FileCreateError`。
- `timestamped_path()`：目标被占用时的备选名（原名 + 时间戳，重名再加 `_2`）。
- `discard()`：尽力删临时文件，失败不抛错（worker 线程里清理失败不该让任务无声死掉）。

配套界面在 `widgets/save_guard.py`：`resolve_locked_target()` 在主线程弹三按钮窗（重试 / 换文件名保存 / 另存为…），按用户选择重试**同一份已经生成好的临时文件**。它的 `ask` / `choose_path` / `timestamp` 都可注入，所以这套分支不开窗口也能单测（见 `test/test_save_guard.py`）。

用它的地方：核心的配置保存与报告导出（`config.py` / `reports.py`）、两个爬虫源生成的 xlsx、以及**三个插件自己的配置类**（`plugins/*/config.py` 的 `save()`）。

> ⚠️ Windows 事实（实测）：目标文件被 Excel / WPS 独占打开时，**`os.replace` 一样会失败**（WinError 5 / 32）。原子替换解决的是"别把旧文件写坏"，不是"绕过占用" —— 占用只能交给用户处置。

### config.py

**职责**：配置的数据模型与 JSON 读写。

**数据类结构**：

```
AppConfig
├── scraper: ScraperConfig
│   ├── output_directory / output_filename(隐藏) / max_scan_history
│   ├── recursive_processing / inherit_from_parent
│   ├── active_extension_group / extension_groups(隐藏)
│   ├── separators / video_extensions / attachment_extensions
│   ├── known_alpha_prefixes
│   └── recent_scan_dirs(隐藏) / scan_directories(隐藏)
├── processor: ProcessorConfig
│   ├── target_directory / move_to_extracted_folder
│   ├── video_naming / attachment_naming / multipart_naming / multi_attachment
│   ├── existing_file_handling
│   └── recent_target_dirs(隐藏) / input_json(隐藏)
├── confirm_on_close / auto_check_update / max_recent_dirs
├── log_height / table_height / ui_scale
├── table_column_weights(隐藏) / window_geometries(隐藏) / window_topmost(隐藏)
└── (插件配置由各插件自行管理)
```

**扩展名分组**：`active_extension_group`（可见下拉）+ `extension_groups`（隐藏 dict，形如
`{"默认": {"video": [...], "attachment": [...]}}`）。管理入口在配置窗口「扩展名分组」旁的「管理」
（新建 / 删除 / 重命名，「默认」组不可删改；新建/重命名的弹出框走 `gui/dialogs.py` 的 `ask_string`——simpledialog 的替代品，带软件图标与中文按钮）。切换分组时先把当前文本框写回旧分组、再载入新组；
老配置没有 `extension_groups` 时，`load` 会用现有的 `video_extensions` / `attachment_extensions`
初始化「默认」组。**扫描与移动永远只读 `video_extensions` / `attachment_extensions`**，分组只是编辑器。

**自动记忆类字段**：`window_geometries`（各窗口尺寸/位置）、`table_column_weights`（表格列宽占比）、
`window_topmost`（置顶状态）都由 GUI 在关闭窗口时写入，不在配置窗展示；被写到屏幕外的坐标会在恢复时丢弃。

**字段声明方式**：

```python
@dataclass
class ScraperConfig:
    output_directory: str = field(
        default="",
        metadata={"label": "输出目录", "kind": "dir"},
    )
    ...
```

`metadata` 字段约定：

| key | 取值 | 说明 |
|---|---|---|
| `label` | str | 界面显示的标签 |
| `kind` | `str` / `dir` / `file` / `save` / `bool` / `choice` / `int` / `float` / `list` | 控件类型 |
| `choices` | list | `kind="choice"` 时的选项 |
| `big` | bool | `kind="list"` 时是否用高文本框 |
| `hidden` | bool | 是否在配置页隐藏（如历史记录、嵌套 dataclass） |
| `row_group` | str | 相邻且同名的字段排在同一行，不写则单独一行 |
| `section` | str / None | 字段所属的分组框：不写 → 隐式继承上一个块；显式写（哪怕同名）→ 强制切断；`"Null"`（大小写不敏感）→ 无名框；`""` / `None` → 平铺。详见 [ConfigForm](#configform) |
| `tooltip` | str | 悬停提示 |
| `ext` | str | `kind="file"` / `"save"` 时的扩展名过滤与自动补全 |
| `width` | int | 输入框宽度 |

**加字段后的自动行为**：

- 配置窗口自动出现对应控件（`ConfigForm._build` 遍历 dataclass fields）；
- `_collect` 用当前实例值填充 `hidden` 字段，避免被默认值覆盖；
- `AppConfig.load` 用 `dataclasses.fields()` 过滤未知键，向后兼容。

**列表解析规则**：每行按换行拆，再按逗号拆，去空白去引号。

---

### paths.py

**职责**：统一路径定位。

```python
def app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent

def config_path() -> Path: ...
def log_dir() -> Path: ...
```

**关键**：源码运行时返回**项目根目录**（`av_scraper/paths.py` 的上两级），与 cwd 无关。打包后返回 exe 同级。

---

### cli.py

**职责**：命令行模式（`scan` / `move` / `undo` / `config`）。

**它不是"另一套逻辑"**，而是和 GUI 平级的第二个前端：同一个 `CodeExtractor`、同一个 `FileProcessor`、同一份 `config.json`、同一份移动记录（`log/move_operations.json`）。所以命令行移的文件能回窗口点「撤回移动」，界面移的也能用命令撤。

**分层**（为了不开终端也能测）：

| 层 | 内容 |
|---|---|
| 纯函数 | `format_scan_summary` / `format_plan_preview` / `format_undo_preview` / `format_config` / `apply_overrides` / `filter_planned` / `resolve_report_paths`——只拼字符串、算路径，不碰 IO |
| `Console` | 唯一的输入输出口：`out_line`（给人看，`-q` 时闭嘴）/ `err_line`（错误，永远打印）/ `data_line`（`--json -` 的数据出口）/ `confirm`。测试注入 `StringIO` + 假的 `ask` + `interactive=False` 就能全流程跑 |
| `cmd_*` | 每个子命令一个函数，签名统一 `(args, ui) -> int`，返回值就是进程退出码 |

**几条硬约定**：

- **不 import tkinter**。`av_scraper/__main__.py` 只在不带参数时才 import `gui`；控制台版 exe（`run_cli.py`）根本不 import `gui`，所以产物里没有 Tk。
- **输出只用 GBK 能编码的字符**。Windows 中文控制台是 cp936，`✓` `✗` `↳` `⚠` 编不出来会直接抛 `UnicodeEncodeError`（实测），所以命令行一律用文字表达（`→` `「」` `……` 是安全的）。另外 `run()` 会给 stdout/stderr 加 `errors="replace"`，防止文件名里的生僻字把整条命令搞崩。`test_cli.py` 有一条用例把三种输出的每个字符都 `encode("gbk")` 跑一遍。
- **危险动作默认先预览再确认**：`--dry-run` 不动文件；真动文件前要回 `y`，非交互环境（stdin 不是 tty）必须显式 `--yes`，否则以退出码 2 直接拒绝。
- **提示语写 stderr、数据写 stdout**。`--json -` 时连摘要都挪到 stderr，管道里拿到的就是纯 JSON（可以直接喂给别的工具）。
- **边移动边落盘记录**：`execute(on_moved=...)` 每成功一个回调一次，命令行每 200 个写一次记录。中途 Ctrl+C 时已经移动的文件仍然在记录里，可以 `undo`——这是"命令行比界面更容易被打断"换来的要求。
- 命令行**不写配置**（`config` 是只读子命令）。目标目录的缺省值取 `target_directory`，为空则取 `recent_target_dirs[0]`，与界面预填的逻辑保持一致。
- **`scan` 一次可以给多个目录**：先把所有目录校验一遍（有一个不是目录就一个都不扫、退出码 1），再交给核心的 `scan_directories`；嵌套目录由 `on_skipped` 回调告知，命令行在 stderr 打「……在……里面，已跳过」——这是提醒，不是错误，退出码不受影响。
- **分段命名用 `--part-naming` / `--no-part-naming` 覆盖配置**（默认跟 `multipart_naming`）。改名结果落在 `PlannedOperation.dst` 上，所以 `-v` 的明细里能直接看到 `XXX-cd1.mp4 → ABP-123-part1.mp4`；预览摘要只多一行「分段命名 启用/关闭」，不另开一个清单。
- **多附件文件支持用 `--multi-attachment` / `--no-multi-attachment` 覆盖配置**（默认跟 `multi_attachment`）；预览摘要同样只多一行「多附件 启用/关闭」。
- **保留上限复用核心的 `reports.cleanup_old_runs`**：只有走"时间戳运行目录"时才清理（`--flat` 和显式 `--json` 是用户自己指定的位置，不去动）；次数取配置的 `max_scan_history`，可用 `--keep N` 临时覆盖（0 = 不清理）。
- **跨盘检测与界面同一套判定**：取源/目标"最近的已存在祖先"的 `st_dev` 比较，`skip` 不计；只把数量写进预览摘要（「跨盘移动」一行）并在 stderr 给一条带示例的提醒，确认问句也会带上跨盘数量——命令行没有"取消/继续"的额外弹窗，`--yes` 就是一次确认。

### 入口分发与 GUI 交接（`__main__.py`）

`run.py` / `run_full.py` / `python -m av_scraper` 都走 `av_scraper.__main__.main()`：

```
无参数 → _gui_handoff_on_console() → DPI 感知 + launch_gui()
有参数 → cli.run(argv)
```

**核心版/完整版和 CLI 版一样按控制台子系统（`-c` / console=True）打包**——
这是 2026-12-19 晚几轮真机折腾后的结论。从终端起时 Windows 在创建进程时
就把 exe 挂到那个终端（Windows Terminal 的 ConPTY 或 conhost）上：带参数
→ 输出直接进当前页签、shell 等进程退出、退出码可用，和 CLI 版一模一样，
不需要任何运行时保障代码。

> 为什么不是窗口化（`-w`）+ `AttachConsole`：窗口化 exe 的 std 流是
> None/lost（`sys.stdout is None`），得运行时挂回父控制台才能写。普通用户
> 令牌下 `AttachConsole(-1)` / `AttachConsole(父 pid)` 一律返回 0、
> GetLastError=5（ACCESS_DENIED）；Win11 26H2 实测：WT 的 PowerShell/cmd、
> 自建 ConPTY 实验台都这样。**DSH 沙箱的受限令牌下反而能挂上**，害我们
> 误判了好几轮（曾误以为是 WT 的 ConPTY 在拒）。最终改成控制台子系统：
> 系统在创建时就挂好，天然有 std 流。原先的五道闸门（流可用 / 有窗口 /
> 无窗口关联重开 / attach / alloc）连同诊断代码一起删了。

无参（GUI）时，控制台子系统会先被系统带出一个控制台。`_gui_handoff_on_console()`
把它还回去（仅冻结 exe 生效；源码 `python run.py` 不动）：

- `GetConsoleWindow()` 为 0 → 没有控制台，直接跑 GUI；
- `GetConsoleProcessList()` 数 == 1（Explorer 双击带出来的全新控制台）→
  `FreeConsole()`，终端窗口随最后一个客户端脱离而关闭，GUI 留在本进程；
- 数 > 1（终端里敲无参 exe，控制台和 shell 共享）→ 起一个 `DETACHED_PROCESS`
  的后台 GUI 子进程（环境变量 `JAVSCRAPER_GUI_CHILD=1` 防递归），自己退出
  → 提示符立刻回来；
- 失败 → 记 `log\cli_console.log`（`gui-handoff failed: …`），退回原地跑 GUI。

> 副作用：Explorer 双击控制台子系统 exe 时会先闪一下终端窗口（随后
> `FreeConsole` 关掉再出 GUI）。真机确认可接受。带参数从 Win+R 之类无终端
> 的地方跑会和普通命令行程序一样一闪而过——带参数是终端里的用法。

### texts.py

**职责**：窗口与命令行共用的文案，只拼字符串、不依赖 tkinter。

- `build_collision_message(collisions, tail=...)`：预览阶段的"批内重名"提醒；`tail` 用来换补救方式（界面说"勾选"，命令行说 `--only`）。
- `move_status_text(op, status)` / `undo_status_text(op, status)`：移动 / 撤回过程中值得写进日志的一行，正常完成返回空串。
- `short_path(path)`：`上级目录/文件名`，用来区分同名文件。

`gui/move_tab.py` 只是 import 它们，于是 **GUI 和 CLI 对同一件事说的是同一句话**（`test_gui_text.py` 和 `test_cli.py` 分别从两侧验证）。

---

## Widgets 组件库

`av_scraper/widgets/` 下的组件对核心 Tab 和插件 Tab 一视同仁。设计原则：**只依赖 tkinter，不 import `gui/` 或 `plugins/`，不感知具体配置类**。

### ConfigForm

**职责**：按 dataclass 定义自动渲染一组配置控件。

**接口**：

```python
form = ConfigForm(parent, config_cls, instance=None)
form.load_from(instance)          # 从实例填充控件
new_cfg = form.collect(base=None) # 从控件读值，返回新实例（hidden 字段从 base 保留）
form.get_row_frame(field_name)    # 拿到某字段所在行，可往里追加控件
form.get_widget(field_name)       # 拿到底层控件 / 变量（StringVar、Text 等）
form.update_choices(field, list)  # 动态更新下拉框选项（扩展名分组联动用）
```

**行为**：

- 遍历 dataclass 字段，跳过 `hidden=True` 的；
- **section 分块**（`_split_blocks`，纯函数、可单测）：不写 `section` 的字段隐式继承上一个块；显式写了就强制切断（哪怕与上一个同名，会切成两个框）；`"Null"`（大小写不敏感）→ 有框无标题；`""` / `None` → 平铺（直接渲染在父容器上）。核心配置页不用它——`config_window` 的页面自己套 LabelFrame、每个 dataclass 一个 ConfigForm；插件配置页靠它把单个 dataclass 分成几个框；
- 按 `kind` 决定控件类型：`str/dir/file/save` → 输入框（`dir`/`file`/`save` 带「浏览…」）；`bool` → 勾选框；`choice` → 下拉框；`int` / `float` → Spinbox；`list` → Text；
- `row_group` 相同的**相邻**字段排在一行（同一行只能含相同 kind，或 `bool` 一组），不写则单独一行；
- 每个块**独立**计算标签宽度（`_calc_label_width`）——只按块内有独立左侧标签的字段算，跳过 `bool`（文字在按钮右侧）、`list`（标签在顶部）和 `row_group` 内的字段，下限 6；CJK 字符按 1.8 个字符宽计；
- `bool` 行有 2 字符缩进，短字段（`int` / `float` / `choice`）也有同样缩进，长条输入框贴左。

**扩展点**：

- 加新 kind：在 `_make_widget` 里加分支，并同步 `_read_widget` / `_write_widget`；
- 加"字段提示行"这类非配置元素：用 `get_row_frame` 往对应行追加控件，或改外层容器；
- 分块规则的单测见 `test/test_config_form.py`（不建窗口，直接调静态方法）。

### SortableTreeview

**职责**：带排序、搜索、勾选框的 Treeview 封装。

**接口**：

```python
stv = SortableTreeview(
    parent,
    columns=[Column(...), ...],
    key=lambda d: ...,          # 稳定 id，默认 str(id(d))
    row_tags=lambda d: (...),   # 每行的 tag
    tag_configure={...},
    height=...,
    searchable=True,
    on_sort_changed=...,
    on_selection_changed=...,
)
stv.set_data(rows, select_all=True)
stv.append_row(row, scroll=True, select=None)
stv.update_row(row)
stv.see_row(row)
stv.clear()
stv.get_selected()        # 全部勾选的数据
stv.get_selected_visible() # 当前可见且勾选
stv.set_all_selected(True/False)
stv.tree                   # 底层 ttk.Treeview
```

**排序三态**：点表头 → 升序 → 降序 → 原始顺序 → 升序…

**搜索**：

- 搜索栏由 `searchable=True` 生成；
- 列选择下拉可切到"全部列"、"某个列名"、"正则"；
- 勾选框开启时，下拉里额外多"已勾选"、"未勾选"两个筛选选项（**通过 `filter_var` 下拉实现，不在列选择下拉里**——当前实现用独立的筛选下拉）。

**勾选框**：

- `Column(kind="checkbox")` 声明一个勾选列；
- 符号 `☑` / `☐` / `▣`，点击整行切换；
- 表头点击 = 对**当前可见行**全选/全不选；
- 已勾选行自动加 `__checked__` tag（浅蓝背景）；
- 勾选变化会触发 `on_selection_changed`。

**数据是黑盒**：组件不感知数据结构，`Column.display` / `Column.sort` 回调负责把数据翻译成显示值和排序键。

### Stopwatch

**职责**：状态栏里的轻量计时器（扫描、Jellyfin 的提取/生成都用它显示耗时）。

```python
sw = Stopwatch(root, target_var, prefix="扫描中…")
sw.start(prefix="正在统计文件数…")   # 重新开始；prefix 可省略
sw.set_prefix("扫描中 12/340（3.5%）")
elapsed = sw.stop()                   # 停止并返回秒数
Stopwatch.fmt_compact(elapsed)        # "01:23"，状态栏用（宽度稳定，不抖动）
Stopwatch.fmt_readable(elapsed)       # "1 分 23.4 秒"，日志用
```

纯 Tk `after()` 轮询，没有线程；`stop()` 会取消挂起的回调。

### HistoryPathInput

**职责**：带历史下拉的路径输入框。

**接口**：

```python
inp = HistoryPathInput(
    parent,
    label="扫描目录:",
    kind="dir",
    get_value=lambda: ...,
    set_value=lambda v: ...,
    get_history=lambda: [...],
    set_history=lambda h: ...,
    get_limit=lambda: 5,
    save=lambda: ...,
    label_width=0,       # 0 = 贴左；>0 = 固定宽度右对齐
    tooltip="...",
)
inp.get()       # 取值
inp.commit()    # 把当前值记入历史
inp.refresh()   # 从配置重读历史
```

**设计**：通过回调读写，不 import 任何具体配置类。核心和插件都能用。

**行为**：

- 点击输入框任意位置都展开下拉；
- `commit_on_browse=True` 时，用户点「浏览…」选出的目录会立刻进历史；
- `label_width=0` 时标签贴左；传了值则固定宽度、右对齐（多字段对齐时用）。

### ToolTip / QuestionMark / LabelWithTip

**职责**：悬停提示。

**用法**：

```python
from av_scraper.widgets import ToolTip, QuestionMark, LabelWithTip

ToolTip(某个控件, "悬停时显示的说明")
QuestionMark(parent, "这是一段说明")   # 一个蓝色 ?
LabelWithTip(parent, "输出目录:", tip="...")  # 标签 + ?
```

- `ToolTip` 挂在任意 widget 上，鼠标停留 400ms 后弹出浅黄色提示框；
- `QuestionMark` 是一个蓝色 `?` 标签，用于"字段旁放个提示入口"的常见场景；
- `LabelWithTip` 把标签和可选的 `?` 组合成一行，`ConfigForm` 内部用它渲染字段标签。

样式统一：改 `QuestionMark` 的字体、颜色、图标会全局生效（因为所有 `?` 都由它生成）。

---

## GUI 层

**窗口闪现（经典问题，全项目通用规则）**：新建 Toplevel 一律先 `withdraw()` 隐藏，布局与几何全部就绪后再 `deiconify()` 显示——否则窗口会先在默认位置闪一帧再跳到正确位置。主窗口、配置窗口、关于窗、save_guard 处置窗、扩展名分组管理窗都遵守这条；`gui/common.py` 的 `center_and_show`（update_idletasks → geometry → deiconify）就是标准实现，新写窗口直接用它或照这个套路。

**第二条教训（2026-12-10，ask_string 弹窗实测）**：`transient()` / `grab_set()` 这类 Win32 层面的窗口操作也要在显示**之前**做完——deiconify 之后再设会触发原地重栈闪烁（用户看到弹窗抖两闪、位置大小都没变）。管理窗与 save_guard 都是这个路数：一切就绪，最后才 deiconify。

### 主窗口

`gui/app.py` 的 `App`：

- 两个核心 Tab：`ScanTab` / `MoveTab`；
- 状态栏：左侧显示状态文本，右侧有「📌 置顶」勾选框、「关于」「配置」按钮；
- 窗口位置/大小与置顶状态会持久化：`gui/common.py` 的 `restore_window_state` / `save_window_state` / `apply_topmost_state` / `save_topmost_state`，数据存在 `AppConfig.window_geometries` / `window_topmost`；屏幕外的旧坐标会被丢弃，只恢复尺寸；
- 配置里开了「启动时检查更新」时，启动 3 秒后后台静默查询 GitHub releases：有新版本弹窗（带更新说明和下载链接），已是最新则只在状态栏提示；关于对话框里也有「检查更新」按钮；
- 加载插件：`_load_plugins(notebook)` 遍历 `discover_plugins()` 返回的 `PluginSpec` 列表；
- 每个插件失败都会显示一个**错误提示 Tab**，不阻塞核心；
- 顶部状态栏的 Tab 编号从核心 Tab 之后接续（插件从 3 开始编号）。

**打开配置窗口**：

```python
def _open_config_window(self) -> None:
    pages = self._core_config_pages()          # 至少一个核心配置页
    for plugin in self._loaded_plugins:
        getter = getattr(plugin, "config_pages", None)
        if callable(getter):
            pages.extend(getter())              # 有插件的加上
    ConfigWindow(self, pages)
```

**无插件**时 `pages` 只有一项，配置窗口仍能正常打开。

**关闭时确认**：

`App._on_close` 检查 `app_config.confirm_on_close`，弹窗询问后再 `destroy`。

### 配置窗口

`gui/config_window.py`：

**`ConfigPage` 数据类**（每个标签页一个）：

```python
@dataclass
class ConfigPage:
    title: str
    build: Callable[[ttk.Frame], ttk.Frame]
    load: Callable[[Any], None]
    collect: Callable[[], Any]
    save: Callable[[Any], None]
    current: Callable[[], Any]
    default: Callable[[], Any]
```

**`ConfigWindow`**：

- 顶部 `ttk.Notebook` 容纳多个标签页；
- 底部固定按钮栏：`[重置] [重新加载]` …… `[确定] [取消] [应用]`；
- 每个 Tab 内含滚动区（Canvas + Scrollbar），内容超出窗口高度时可滚轮滚动；
- **先 `withdraw` 再 `deiconify`**，避免打开时在左上角闪现；
- **不调 `transient`，不调 `grab_set`**，允许用户同时操作主窗口和配置窗口。

**按钮语义**：

| 按钮 | 行为 |
|---|---|
| 重置 | 对每个页调 `default()` 拿到默认对象，`load()` 到 UI，`save()` 落盘（弹二次确认） |
| 重新加载 | 对每个页调 `load(current())`，放弃未保存的改动 |
| 应用 | 对每个页调 `collect()` → `save()`；出错汇总报告 |
| 确定 | 同"应用"，但成功后关闭窗口；有失败时询问用户是否强制关闭 |
| 取消 | 直接关闭，不保存 |

**保存失败的处理**：每个页独立 try/except，最后把失败的页名和错误信息汇总到一个 messagebox 里。不做事务性回滚——对个人工具没必要。

### Tab 通用模式

所有 Tab（核心的和插件的）都遵循同一套并发模型：

```
用户点击 → 主线程禁用按钮 → 启动后台线程 →
  线程把消息 put 到 queue →
  主线程 after(80, poll) 消费 queue → 更新 UI
```

**铁律**：只有主线程能碰 tkinter 控件。后台线程不得直接调用 `.insert()` / `.configure()` 等。跨线程通信一律走 `queue.Queue`。

**日志输出**：后台线程用 `QueueLogHandler` 把 `logging` 记录推入 queue，主线程消费后写入 Text 控件。

**可选的 `apply_layout` 方法**：Tab 如果实现了这个方法，App 在配置保存后会调用一次，用来刷新"日志区高度""表格区高度"等运行时布局偏好。

---

## 插件系统

### 接口约定

定义在 `av_scraper/plugin_api.py`：

```python
@dataclass
class PluginContext:
    app: Any                          # 主窗口
    app_config: Any                   # AppConfig 实例
    config_path: Path                 # config.json
    log_dir: Path                     # log/
    plugin_dir: Path                  # 插件目录
    save_config: Callable[[], None]   # 触发核心保存配置


class Plugin(Protocol):
    name: str
    version: str        # plugin_loader 实例化时从 plugin.json 盖上（manifest 是唯一来源）

    def __init__(self, ctx: PluginContext) -> None: ...

    def create_tab(self, notebook) -> Any:
        """返回一个 tkinter Frame；返回 None 则不添加标签页。"""
        ...

    def config_pages(self) -> list[ConfigPage]:
        """返回本插件提供的配置页。可选实现。"""
        ...
```

### 加载流程

`plugin_loader.py` 里的逻辑：

1. **扫描候选目录**（按优先级）：
   - `user_plugins_root()`：exe 同级 / 项目根的 `plugins/`
   - `bundled_plugins_root()`：`_MEIPASS/plugins/`（完整版打包时用 `--add-data` 塞入）
   - 同名插件以用户目录为准。

2. **读 `plugin.json`**，拿到 `name` / `version` / `entry` / `dependencies`；

3. **依赖检查**（`_missing_dependencies`）：
   - 用 `importlib.import_module` 逐条尝试 import，不用 `importlib.metadata`；
   - **这是为了兼容 PyInstaller**：打包后 `pkg_resources` / `importlib.metadata` 可能失效，但 `import` 一定有效；
   - 包名到 import 名的映射表：`pillow → PIL`、`beautifulsoup4 → bs4` 等。

4. **动态加载**：
   - 把插件目录的父目录加入 `sys.path`；
   - 按 `<plugin_dir.name>.<entry_module>` 导入，取到类。

5. **实例化**：
   - 用 `PluginContext` 构造实例；
   - **把 `spec.version` 盖到实例的 `version` 上**——manifest 是版本号的唯一来源（关于页等消费者读实例属性；tab.py 不再定义 `version` 类属性）；
   - 调用 `plugin.create_tab(notebook)`，把返回的 Frame 加到 Notebook。

6. **配置页收集**：App 打开配置窗口时，遍历所有已加载插件，调用 `config_pages()` 收集它们的配置页。

### `plugin.json` 格式

```json
{
  "name": "插件显示名",
  "version": "1.0.0",
  "entry": "tab:PluginClass",
  "description": "简介",
  "dependencies": ["playwright", "openpyxl"]
}
```

### 源（Source）子结构

`web_scraper` 这类"包含多个功能单元"的插件，内部用"源"来组织。每个源实现一个 `Source` 协议：

```python
class Source(Protocol):
    name: str

    def __init__(self, plugin: Any, ctx: Any) -> None: ...

    def build_tab(self, parent) -> ttk.Frame: ...

    def config_page(self) -> ConfigPage | None: ...

    def is_busy(self) -> bool: ...

    def sync_from_config(self) -> None: ...  # 可选

    def apply_layout(self) -> None: ...      # 可选
```

**顶层插件 tab.py** 的职责：

```python
class WebScraperPlugin:
    def create_tab(self, notebook):
        root = ttk.Frame(notebook)
        inner = ttk.Notebook(root)
        inner.pack(fill="both", expand=True)
        self._sources = []
        for SourceCls in SOURCES:
            source = SourceCls(self, self.ctx)
            frame = source.build_tab(inner)
            inner.add(frame, text=source.name)
            self._sources.append(source)
        return root

    def config_pages(self):
        return [p for s in self._sources
                if (p := s.config_page()) is not None]

    def sync_from_config(self):
        for s in self._sources:
            s.sync_from_config()

    def apply_layout(self):
        for s in self._sources:
            s.apply_layout()
```

**好处**：加一个新源 = 加一个目录 + 在 `sources/__init__.py` 的 `SOURCES` 列表里加一行。主界面、配置窗口、`app.py`、`plugin_loader.py` 全都不用动。

**配置组织**：

- 顶层 `ScraperPluginConfig` 里聚合各源的子配置：
  ```python
  @dataclass
  class ScraperPluginConfig:
      javdb: JavdbSourceConfig = field(default_factory=JavdbSourceConfig)
      subtitlecat: SubtitleCatConfig = field(default_factory=SubtitleCatConfig)
  ```
- 存到 `scraper_config.json`；
- 每个源通过 `self.plugin.config.javdb` / `self.plugin.config.subtitlecat` 访问自己的那一段；
- 保存时顶层插件负责一次性写盘。

### 开发一个新插件

```
plugins/
└── my_plugin/
    ├── plugin.json
    ├── README.md       # 文档（必须）
    ├── __init__.py
    ├── tab.py          # GUI 入口，实现 Plugin 协议
    └── config.py       # 可选，插件自己的配置
```

**单功能插件**（不分子源）的 `tab.py` 模板：

```python
from av_scraper.gui.config_window import ConfigPage
from av_scraper.plugin_api import PluginContext
from av_scraper.widgets import ConfigForm


class MyPlugin:
    name = "我的插件"
    # version 不用写——plugin_loader 实例化时从 plugin.json 盖上

    def __init__(self, ctx: PluginContext) -> None:
        self.ctx = ctx
        self.config = MyConfig.load(...)

    def create_tab(self, notebook):
        import tkinter as tk
        from tkinter import ttk

        frame = ttk.Frame(notebook, padding=8)
        ttk.Label(frame, text=f"Hello from {self.name}").pack()
        return frame

    def config_pages(self):
        forms = {}

        def build(parent):
            frame = ttk.Frame(parent)
            form = ConfigForm(frame, MyConfig)
            form.pack(fill="both", expand=True)
            forms["main"] = form
            return frame

        return [ConfigPage(
            title=self.name,
            build=build,
            load=lambda c: forms["main"].load_from(c),
            collect=lambda: forms["main"].collect(),
            save=lambda c: (c.save(self.config_path), setattr(self, "config", c)),
            current=lambda: self.config,
            default=lambda: MyConfig(),
        )]
```

**多功能插件**：照 `web_scraper` 的结构，用 `Source` 协议分子源。

### 内置插件一览

| 插件 | 功能 | 实现文档 |
|---|---|---|
| **web_scraper / JavDB 信息** | Playwright 爬取 javdb.com，生成带封面嵌入的 Excel | [plugins/web_scraper/README.md](plugins/web_scraper/README.md) |
| **web_scraper / 字幕猫** | Playwright 爬取 subtitlecat.com，下载字幕，生成结果 Excel | 同上 |
| **jellyfin_nfo** | 从刮削表格提取封面，生成 Jellyfin 兼容的 `.nfo` | [plugins/jellyfin_nfo/README.md](plugins/jellyfin_nfo/README.md) |

---

## 构建与分发

### 前置：确保依赖装齐

打包前先在环境里装好：

```bash
conda activate <env>
pip install playwright xlsxwriter httpx Pillow openpyxl
playwright install msedge
python -c "import playwright, xlsxwriter, httpx, PIL, openpyxl; print('OK')"
```

`python -c` 那一步必须输出 `OK` 才能继续。**不要用 pandas/numpy**——它们会引入 MKL，让打包体积暴涨 400 MB。

### 打包前清理

```cmd
for /d /r plugins %%d in (__pycache__) do @if exist "%%d" rmdir /s /q "%%d" 2>nul
```

或者直接双击根目录的 `清除缓存.bat`。

### 三个版本的区别

| 版本 | 入口 | 子系统 | 额外参数 | 产物目录 | 压缩包 / 解压后 |
|---|---|---|---|---|---|
| 核心版 | `run.py` | 控制台（`-c`） | `--add-data "assets;assets"` | `dist/JAVscraper_core_<版本>_win64/` | 约 11.3 MB / 37 MB |
| 完整版 | `run_full.py` | 控制台（`-c`） | assets + plugins + playwright | `dist/JAVscraper_full_<版本>_win64/` | 约 41.5 MB / 148 MB |
| 命令行版 | `run_cli.py` | 控制台（`-c`） | 无（不读 assets、不用插件） | `dist/JAVscraper_cli/` | 约 6.3 MB / 20 MB |

> **从 v0.5.0 起三个版本统一用 `-D` 目录模式**，不再发单文件 exe：单文件每次启动都要把自身解压到临时目录，行为特征很像恶意程序，更容易被 Windows Defender / SmartScreen 拦下来；多文件目录误判明显更少，启动也更快。代价是必须整个文件夹一起分发。
>
> 本地仓库根目录保留同名 `.spec`（gitignore，不进版本库）；`pyinstaller XXX.spec` 与下表命令等价，但**下表命令才是权威**，改参数时两边同步。
>
> **ffi.dll 与构建环境**：`_ctypes.pyd` 的导入表指向 `ffi.dll`（MSYS2 无版本名，conda 的 `Library\bin` 里），PyInstaller 的依赖分析**靠 PATH 找它**——Anaconda Prompt（激活了环境）里构建会自动收进 `_internal`；**没激活环境构建会漏**（实测：沙箱里构建漏收，PATH 补上 `Library\bin` 后收到）。漏收的后果是静默的：ctypes 加载失败 → GUI 交接失效 + DPI 感知失效（两处都在 try/except 里）。拿不准就查 `_internal\ffi.dll`，缺了补 `--add-binary "<环境>\Library\bin\ffi.dll;."`。详见「入口分发与 GUI 交接」一节。

### 核心版

```cmd
pyinstaller -D -c -n JAVscraper_core_v0.5.29_win64 ^
    --icon=assets/icon.ico ^
    --add-data "assets;assets" ^
    --paths . ^
    --clean ^
    run.py
```

产物：`dist/JAVscraper_core_v0.5.29_win64/`，里面有同名 exe（目录约 37 MB）。

### 完整版

```cmd
pyinstaller -D -c -n JAVscraper_full_v0.5.29_win64 ^
    --icon=assets/icon.ico ^
    --add-data "assets;assets" ^
    --paths . ^
    --paths plugins ^
    --add-data "plugins;plugins" ^
    --collect-all playwright ^
    --collect-submodules web_scraper ^
    --collect-submodules jellyfin_nfo ^
    --clean ^
    run_full.py
```

产物：`dist/JAVscraper_full_v0.5.29_win64/`（约 148 MB）。

| 参数 | 作用 |
|---|---|
| `-D` | 目录模式（**三个版本都用它**，见上） |
| `--paths plugins` | 让 PyInstaller 静态分析到插件包 |
| `--add-data "plugins;plugins"` | 把 `plugins/` 目录打进 `_internal`（Windows 用 `;`，Linux/macOS 用 `:`） |
| `--collect-all playwright` | 收集 Playwright 的 Node 驱动和所有子模块 |
| `--collect-submodules web_scraper` | 递归收集 `web_scraper` 包下所有子模块，**加新源时不用改打包命令** |

### 命令行版（控制台）

```cmd
pyinstaller -D -c -n JAVscraper_cli ^
    --paths . ^
    --clean ^
    run_cli.py
```

产物：`dist/JAVscraper_cli/`（约 20 MB，里面是 `JAVscraper_cli.exe`）。

| 参数 | 作用 |
|---|---|
| `-c` | 控制台子系统（核心版/完整版也是用它）。`-w` 的窗口子系统没有 stdout，在终端里跑 CLI 看不到输出 |
| 不 `--add-data` | 命令行不读 `assets/`，也不用插件 |
| 入口是 `run_cli.py` | 它只 import `av_scraper.cli`，不 import `gui`，所以打出来的包里没有 Tk |

exe 名**不带版本号**（方便加进 PATH、反复敲），版本用 `JAVscraper_cli.exe --version` 看；核心版/完整版的 exe 与文件夹带版本号，便于同时保留多个版本对照。

### 分发（7z 压缩包）

1. 先按下一节删掉插件私有配置；
2. 把 `dist/` 下的**整个文件夹**压成 7z：

```cmd
cd dist
7z a -t7z JAVscraper_core_v0.5.29_win64.7z JAVscraper_core_v0.5.29_win64
7z a -t7z JAVscraper_full_v0.5.29_win64.7z JAVscraper_full_v0.5.29_win64
7z a -t7z JAVscraper_cli.7z JAVscraper_cli
```

3. **发版前自检**：解压一次 → 双击 exe 能启动 → 「关于」里的版本号正确 → 核心版看不到爬虫页、完整版能看到 → CLI 版 `--version` 正确。

| 包 | 压缩后 | 解压后 |
|---|---|---|---|
| `JAVscraper_cli.7z` | 约 6.3 MB | 约 20 MB |
| `JAVscraper_core_vX.Y.Z_win64.7z` | 约 11.3 MB | 约 37 MB |
| `JAVscraper_full_vX.Y.Z_win64.7z` | 约 41.5 MB | 约 148 MB |

### 打包前删除私人配置

完整版打包时，插件目录下的 `config.json` 会被一起复制到 exe 内部。虽然运行期插件读的是 exe 同级的配置文件，这些内部副本不会生效，但仍会**泄漏你本机的路径**。

在打包后手动删除：

```cmd
del /q dist\JAVscraper_full_v0.5.29_win64\_internal\plugins\web_scraper\config.json
del /q dist\JAVscraper_full_v0.5.29_win64\_internal\plugins\jellyfin_nfo\config.json
```

或者干脆在打包前把源码里的插件 `config.json` 临时移走。

### 调试打包问题

```cmd
:: 带控制台的调试版，能看到完整 traceback
pyinstaller -D -c --debug=imports -n JAVscraper_full_debug ^
    --paths . --paths plugins ^
    --add-data "plugins;plugins" ^
    --collect-all playwright ^
    --collect-submodules web_scraper ^
    --collect-submodules jellyfin_nfo ^
    run_full.py
```

常见问题：

| 现象 | 原因 |
|---|---|
| 完整版大小和核心版一样 | 打包环境没装插件依赖，`--collect-all playwright` 静默失败 |
| 有标签页但没有某个插件 | spec 里的 `datas` 丢了 `('plugins', 'plugins')`，或漏了 `--collect-submodules` |
| 启动慢 | 用了 `-F`（单文件每次启动都要自解压）；本项目已统一改 `-D` |
| 杀软误报 | 常见，`-D` 模式误报率明显低于 `-F` |
| 插件报 `No module named 'xxx'` | 该依赖不在 `run_full.py` 的 import 列表里，也不在 `--collect-submodules` 覆盖范围内 |

---

## 测试

### 生成测试文件

`test/gen_test_files.py`：

```bash
# 10000 个空文件，默认输出到 test/files/
python test/gen_test_files.py

# 10 万个
python test/gen_test_files.py --count 100000

# 带 1KB 内容
python test/gen_test_files.py --count 10000 --size 1024

# 清理
python test/gen_test_files.py --clean
```

生成的文件名混合了字母前缀、FC2、数字前缀和噪声，用于验证扫描的识别率、进度显示和排序。

### 手工测试清单

改动核心逻辑后，建议验证：

- [ ] 扫描 1 万文件，进度条正常递增，成功率约 90%
- [ ] 排序：点表头，成功/失败分组正确
- [ ] 移动预览：绿色 / 灰色 / 红色分类正确
- [ ] 移动执行：冲突策略 `skip` / `overwrite` / `rename` 行为符合预期
- [ ] 撤回：移动后能完整还原
- [ ] 预览重名提醒：一批里有两个同码同名的文件时，预览后应弹窗，且文案说明「覆盖」会丢文件
- [ ] 撤回冲突：往原路径放一个同名文件后再撤回，应跳过该文件、日志给出原因、记录文件保留
- [ ] 启动配置提示：把 `config.json` 里的 `existing_file_handling` 改成非法值后重启，应弹窗说明已被改回默认
- [ ] 报告被占用：用 Excel 打开上次生成的 xlsx，再点「生成 Excel」→ 应弹三按钮窗；点「换文件名保存」应生成带时间戳的新文件
- [ ] 占用后重试：保持 Excel 打开点「重试」应再次弹窗；关掉 Excel 再点「重试」应写回原路径
- [ ] 关掉处置窗：直接关窗口 → 日志里应给出临时文件路径，已生成的内容不丢
- [ ] 配置保存：改前缀 → 保存 → 重开 → 生效
- [ ] 配置窗口：「应用」立即生效，不需要重启
- [ ] 扩展名分组弹窗：管理窗口里点「新建」/「重命名」，弹出框应有软件图标、按钮为中文「确定 / 取消」
- [ ] 表格/日志高度：改完立即生效于所有 Tab
- [ ] 插件加载：完整版能看到插件标签页，核心版看不到
- [ ] 插件错误处理：手动删掉某个插件的依赖，应显示错误标签页而非崩溃
- [ ] 命令行中文显示：在 cmd（cp936）里跑 `JAVscraper_cli.exe --help` 和 `scan <目录>`，中文应正常显示，不能是乱码、更不能崩
- [ ] 命令行与界面共用记录：命令行 `move ... -y` 之后，回界面点「撤回移动」应能把文件还原
- [ ] 命令行多目录：`JAVscraper_cli.exe scan D:\a D:\a\sub` 应只扫一遍，并在 stderr 提示「……在……里面，已跳过」
- [ ] 命令行分段命名：`move ... -y --part-naming` 后分段文件应成 `-part1`、`-part2`，附件跟随第一段；`undo` 后原文件名应恢复
- [ ] 冻结 exe 的 CLI 模式（核心版/完整版是控制台子系统）：在 Windows Terminal 的 PowerShell / cmd 里跑 `JAVscraper_core_vX.exe -h` → help 直接打在**当前页签**、无新窗口、提示符随后回来；`scan D:\videos` 正常；`move` 不加 `-y` 应问一次；双击 exe 仍启动 GUI（系统会先闪一下终端窗口再关掉）；终端里敲无参 exe → 提示符立刻回来 + GUI 出现
- [ ] 完整版（`JAVscraper_full_vX.exe`）同上：带参数 -h / scan 输出进当前终端；双击/无参仍起 GUI（带插件）
- [ ] 多附件文件支持：同目录两个同扩展名字幕（如 `ABP-123-zh-CN.srt` + `ABP-123-eng.srt`）移动后应成 `ABP-123.zh-CN.srt` / `ABP-123.eng.srt`，Jellyfin 重扫后两个字幕都在；单字幕不受影响；配置窗口「移动」段应有「多附件文件支持」开关

### 单元测试

当前 **301 个用例**全绿：

```bash
python -m pytest -q                        # 全部
python -m pytest test/test_scraper.py -q   # 只跑番号提取
```

- `test/test_scraper.py`：`CodeExtractor` 的提取规则与边界、文件分类、`scan_directory` / `scan_directories`
- `test/test_code_match.py`：番号一致判断三级逻辑（归一化 / 提取器标准形式 / 双向包含边界），含 heydouga BUG 用例与反方向
- `test/test_processor.py`：目标路径规划与三种冲突处理、"跟随视频命名"、多附件文件支持（区分名、`.01` 兜底、生效门禁、`_strip_code`）、移动执行的统计与进度回调（`progress` / `on_moved`）、移动记录的读写与撤回（含"撤回可重复执行"）
- `test/test_config.py`：配置读写、旧字段迁移、非法选项回退，以及"程序改过配置要报告出来"
- `test/test_gui_text.py`：预览重名提醒与失败日志的文案（纯字符串函数，不建窗口）
- `test/test_config_form.py`：ConfigForm 的 section 分块 / row_group 分行 / 标签宽度计算（都是不碰 Tk 的静态方法，直接挂类上调用），含 JavDB、Jellyfin 两个真实配置类的布局集成断言
- `test/test_jellyfin_progress.py`：Jellyfin 进度文案「n/total（p%）」的格式化（纯函数，不建窗口；百分比两位小数、全角括号）
- `test/test_ask_string.py`：ask_string 输入框的构建层（标题/预填、中文按钮钉桩、Return 确认 / Escape 取消）；建真 Tk root 但只测 `_build_input_dialog`，不走阻塞路径——合成按键经焦点窗口派发，需 deiconify + focus_force
- `test/test_fileio.py`：临时文件写入、原子替换、错误分类、时间戳备选名
- `test/test_save_guard.py`：占用处置状态机（重试 / 换名 / 另存为 / 关窗口），全部注入假弹窗
- `test/test_plugin_poll.py`：插件轮询的顺序处理、重入拦截、异常后仍能继续
- `test/test_cli.py`：真建文件、真移文件的命令行测试；重点是"不动文件的预览"、"非交互必须 `--yes`"、"`--json -` 只吐 JSON"、"输出能用 GBK 编码"
- `test/test_plugin_config.py`：三个插件配置类的往返读写、覆盖后不留 `.saving` 临时文件、替换失败时旧配置完好
- `test/test_plugin_loader.py`：插件版本来源（manifest 盖过 tab.py 类属性 / 缺 version 兜底 0.0.0）
- `test/test_main.py`：入口分发（无参 GUI / 有参 CLI）+ 控制台子系统构建的 GUI 交接（未冻结不动、无控制台直接跑、全新控制台 FreeConsole、共享控制台起后台子进程、环境变量防递归）
- `test/conftest.py`：`locker` 夹具用 ctypes 的 `dwShareMode=0` 造**真实的文件占用**，`work_dir` 提供临时目录

用例自带夹具、不依赖 `tmp_path`，所以在写入受限的环境里也能跑（那种环境可再加 `-p no:cacheprovider` 跳过 pytest 缓存）。

### 代码检查（ruff）

```bash
python -m ruff check .                  # 核心 + 入口脚本（当前全绿）
python -m ruff check plugins test       # 插件与测试：配置里默认排除，要显式指定
```

- **`plugins/` 与 `test/` 默认不检查**（`[tool.ruff] exclude`）。这两个目录下还有约 100 条纯风格提示（`UP045` / `E701` 等），2026-11-21 已拍板**不纳入**，保持现状。
- **`run_full.py` 豁免了 `E402` 与 `I001`**（`[tool.ruff.lint.per-file-ignores]`）。那个文件必须先把 `plugins/` 塞进 `sys.path` 再 import，import 又按插件分组排列（好让 PyInstaller 静态分析不漏），这两条是结构性的，不是随手写的。
- **`UP045`（`Optional[X]` → `X | None`）在这些文件里是安全的**，因为每个文件都有 `from __future__ import annotations`：注解根本不会被求值。改注解时**别漏掉这个前提**，项目要求 Python 3.9，`X | None` 在运行期求值会直接 `TypeError`。
- 注解变成"字符串"之后，写错名字的注解**不会**在 import 时报错，所以光靠 pytest 验证不够：改完跑一遍 `python test/import_smoke.py`（把 `av_scraper` 与 `plugins` 下所有模块 import 一遍，GUI 的几个模块平时没有测试直接 import）。

---

## 扩展点

### 加一个核心配置项

在 `av_scraper/config.py` 对应 dataclass 加一行 field，带 `metadata`。配置窗口自动渲染，无需改 `config_window.py`。

如果新字段是**全局行为**（如日志高度），加在 `AppConfig` 顶层；如果是**模块专属**（如扫描参数），加到对应的子 dataclass。

### 加一种识别模式

在 `scraper.CodeExtractor._compile_patterns` 里加预编译正则集合，在 `extract()` 里按优先级调用。

### 加一种导出格式

在 `reports.py` 加一个函数，然后 `scan_tab._worker` 里调用。

### 加一个爬取源

1. 在 `plugins/web_scraper/sources/` 下新建目录 `my_source/`；
2. 写 `config.py`（dataclass）和 `source.py`（实现 `Source` 协议）；
3. 在 `sources/__init__.py` 的 `SOURCES` 列表里加一行 `MySource`；
4. 在 `web_scraper/config.py` 的 `ScraperPluginConfig` 里加对应子配置字段；
5. 在 `_sub_config_class` 里加一行分支；
6. 在 `run_full.py` 里加对应的 `import`（保证打包时不漏）。

**主界面、配置窗口、`app.py` 都不用改**。

### 加一个独立插件

见 [开发一个新插件](#开发一个新插件)。

### 换 GUI

`scraper.py` / `processor.py` / `reports.py` 都不依赖 tkinter。可以：

```python
from av_scraper.config import AppConfig
from av_scraper.paths import config_path
from av_scraper.scraper import CodeExtractor

cfg = AppConfig.load(config_path())
ext = CodeExtractor(cfg.scraper)
results = ext.scan_directory("D:/videos")
```

接入 FastAPI、PySide6、Rich CLI 都可以。`cli.py` 就是照这个思路做的现成例子：命令行前端与 GUI 平级，共用同一套核心、同一份配置、同一份移动记录。

---

## 已知限制

- **插件不能热重载**。改插件代码需要重启程序；如果行为不符预期，先清 `__pycache__`。
- **撤回仅保留最近一次**。连续执行多次移动只撤回最后一次。
- **扫描结果默认只留最近 20 次**（`max_scan_history`，0 = 永久保留）。清理只碰符合 `YYYYMMDD_HHMMSS` 命名的目录，输出目录里其他文件不动。
- **全盘遍历仍是单线程**。用 `os.scandir` 递归，本地盘 1 万个文件通常 1~2 秒；网络盘、机械盘会明显慢，扫描期间状态栏一直有进度和耗时。
- **完整版体积大**。解压后约 148 MB（压缩包约 41.5 MB），绝大部分是 Playwright 的 Node 驱动（`node.exe` 约 93 MB）。
- **发布包都是多文件文件夹**。从 v0.5.0 起不出单文件 exe；用户必须解压并保留整个文件夹，不能只拿 exe。
- **跨盘移动无法暂停**。而且判定依据是物理卷（`st_dev`），同一物理盘上不同盘符的挂载点会被判成同盘，反之亦然。
- **Playwright 打包兼容性**。PyInstaller 打 Playwright 需要 `--collect-all`，不同版本之间略有差异，升级前先在测试目录试打。
- **`plugin_loader` 依赖 `importlib.import_module` 检查依赖**，不读 `importlib.metadata`。这意味着无法做版本约束（如 `openpyxl>=3.1`），只能判断"有没有"。
- **`web_scraper` 的启动慢是正常的**。它加载了 Playwright，首屏会慢 1~2 秒。这是完整版体积和功能换来的。
- **文件被占用只能由用户处置**。Excel / WPS 开着报告时，写入和替换都会失败（Windows 共享模式决定的，`os.replace` 也不例外），程序只能弹窗让用户选择重试 / 换文件名 / 另存为。见 `fileio.py` 与 `widgets/save_guard.py`。
- **命令行输出能用的字符受限**。Windows 中文控制台是 cp936，`✓` `✗` `↳` `⚠` 编不出来（会抛 `UnicodeEncodeError`），命令行一律用文字表达，另加 `errors="replace"` 兜底。写 CLI 文案时不要用这四个符号。

---

## 版本与兼容

- **核心 API（`plugin_api.py`）以 `PluginContext` 字段为准**。如果插件要读 `app_config` 的字段，需要注意核心升级可能带来的字段变动；
- **`plugin.json` 的 `min_core_version`** 字段已预留但未启用，将来若做兼容性检查会在此实现；
- **插件配置文件分散**：每个插件一个 `.json`，独立读写。用户升级程序版本时，旧配置文件不会自动删除；
- **主版本号变更**时（如 `0.x → 1.x`），核心 API 可能不兼容，届时插件需要同步更新；
- **`config.json` 结构向后兼容**：新增字段用 dataclass 默认值填充；删除字段被 `dataclasses.fields()` 过滤。