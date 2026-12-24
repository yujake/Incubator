# DEVELOPMENT —— 改代码之前先读什么

这个文件只做一件事：把要改代码的人送到 [`docs/DEVELOPMENT-SPEC.md`](docs/DEVELOPMENT-SPEC.md) 的对应章节，并说明本仓库改动的硬边界。规范本身只在 `DEVELOPMENT-SPEC.md` 里写一次；这里不重复规则，只给入口。文档的基准是当前源码 `src/agentflow/` 与本地测试 `tests/`；`docs/` 下的说明是手写的延伸阅读，不替代代码与判据。

## 一、先读哪几节

| 顺序 | 读哪节 | 什么时候读 | 关键内容 |
|---:|---|---|---|
| 1 | [`DEVELOPMENT-SPEC.md`](docs/DEVELOPMENT-SPEC.md) **§4 六条硬纪律** | 每次改动 | 三态、单一来源、fail-closed、证据等级、拒绝≠失败、派生态不当输入 |
| 2 | 同文 **§8 禁止模式清单** | 每次改动 | 静态可查的坏形态（lint 规则 R001–R012 盯住其中多数） |
| 3 | 同文 **§5 Definition of Done** | 按改动类型选读 | 改表 / 字段 / 工具 / 交互 / 角色 / 验证门各要做什么、怎么验 |
| — | 同文 **§1 计数类数字的写法**、**§16 当前设计要点** | 要写文档或读数时 | 数字是读数不是规格；最新设计（p410/p411、S-4、D-1/D-4、F5/F7/F8 等）的落点 |

## 二、按改动落点加读

- **改某个角色**：读 [`docs/ROLE-SPECS.md`](docs/ROLE-SPECS.md) 该角色一节，再核对 `src/agentflow/specs/<角色>.py` 的 `ACTIONS` / `SPEC` 与 `capabilities.py` 的边表、写集、`tests/test_agent_spec_reconciliation.py` 等一致性判据。
- **改工具层**：读 SPEC §2 的分层与 §5 的 DoD，核对 `src/agentflow/tools/`（`tools/base.py` 的装配、`tools/__init__.py` 的 `_MODULES`、各 `*_tools.py` 的 `ToolSpec`）以及 `docs/ROLE-SPECS-APPENDIX.md` 的核对表（动作/工具数按当前代码现算）。
- **改 Web / 用户端**：读 `src/agentflow/webui/`（`routes.py`、`readers.py`、`writes.py`、`server.py`、`sse.py`）与 `ui/src/main.tsx`，运行 `tests/test_webui*.py`；页面/接口/权限口径见 [`docs/USER-GUIDE-WEB.md`](docs/USER-GUIDE-WEB.md)。
- **改提示词/教法**：读 [`docs/TEACHING-VERSION-BUMP.md`](docs/TEACHING-VERSION-BUMP.md) 的同步清单与 [`docs/PROMPT-HISTORY.md`](docs/PROMPT-HISTORY.md)；`PROMPT_VERSION` 在 `agent_prompts.py`，改必须同步重冻摘要/golden/历史/缓存。
- **改禁 AI 区里的任何文件**：先读 [`AGENTS.md`](AGENTS.md)（FC-27，唯一主题），命中即停——需要人工逐行审查并 2 名 reviewer；`scripts/noai_gate.py` 判门。禁区清单在 `.noai-paths`。
- **写仓库文本产物（报告/文档/章节/台账）**：读 SPEC **§18 写盘纪律**（仓库脚本用 `tools/write_lf.py::write_lf`，产品代码显式 `newline="\n"`；用 `python tools/eol_gate.py --root .` 复算），避免 CRLF 混入。
- **要当前读数**：不要相信任何抄在散文里的数字；用 `python -m agentflow --help`、`python -m agentflow tools`、`python -B scripts/check_doc_refs.py`、`python -B scripts/check_doc_numbers.py`、`python -B -m pytest --collect-only -q tests` 等现算，文中数字以源码为准。
- **判断优先级/该不该这么改**：读 SPEC **§15**（读数让位于能力，最小改法让位于治本）与 **§16**（最近设计要点）。

## 三、开发门的边界

`agentflow/tests/` 是本机开发门，**不随仓库交付**（业主 2026-11-21 裁定）：干净 clone 没有 `tests/`，而 `import agentflow`、`agentflow --version` 与产品运行都不依赖它。因此发布检查中依赖 `tests/` 的项目在没有测试目录时记 `unknown`（不是 pass，也不是崩溃）。仓库内仍然可以运行的检查包括：`python -m agentflow --root <ws> closing`、`verify`、`scripts/lint_rules.py`、`scripts/noai_gate.py`、`python -m agentflow doctor` 等。

## 四、一句话

**规矩写在 `DEVELOPMENT-SPEC.md`；代码是最终事实；改完用对应测试与现算命令验证，不靠记忆。**
