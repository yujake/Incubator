# 已知未接线的工具模块

## 背景：让“没接线”成为一个可判定的决定

`src/agentflow/tools/` 下的每个 `*_tools.py` 只有登记进 `src/agentflow/tools/__init__.py` 的 `_MODULES` 表，才会被 `tools.build_registry()` 装配并出现在角色的工具面上。一个写了却没登记的模块不会让导入失败，也不会让任何判据变红，只会让对应的工具在所有角色面前静默缺席；而“缺席”与“这个角色不需要它”在读数上完全一样。因此，本清单把“没接线”写成一条可机核的决定，使缺席不再被误读为遗漏或故障。

维护规则只有一条：新建 `*_tools.py` 而不装配它，就在下面的机器可读区块里点名；把它接入 `_MODULES` 之后，就同时把它从区块里删掉。`tests/test_known_unwired_modules.py` 逐条核对两件事：盘上未装配的模块集合与本清单相等（不漏、不多、不重复），以及清单里每一项都确实是盘上的模块且确实没有装配；它还用“扫描面非空”守住反真空，防止空清单恒绿。

## 当前状态

盘上有 19 个 `*_tools.py`，`_MODULES` 登记了 18 个，唯一未装配的模块是 `cache_tools`。机器可读区块如下，判据逐行读取，每行一个模块名，不带反引号和说明：

<!-- KNOWN-UNWIRED:BEGIN -->
cache_tools
<!-- KNOWN-UNWIRED:END -->

## `cache_tools`：两档提示词缓存的两件工具

`cache_tools` 提供 `cache.status` 与 `cache.warm` 两件工具。前者只读，返回两档（Lean 开、关）提示词前缀缓存的四格读数与换 key 提醒，零模型调用；后者真预热一档，缺省 `dry_run=true` 只给计划，真跑时会写读数文件并起 detached 子进程发请求，因而会花钱。两件工具都只挂给主控 `M`（`roles=("M",)`），实现转发到 `cachectl.py`；它们的声明同时写在 `src/agentflow/tools/cache_tools.py` 的模块说明里。

没有接入工具面，是因为这件事的用户面是命令行 `agentflow cache status|warm`（`inspect` 组）与网页上的缓存面板（`GET /api/cache` / `POST /api/cache/warm`）：用户要的是“看这一档缓存落没落地、要不要重落”，而不是让某个执行角色在对话里调用。`cache.status` 在 CLI 与网页上照常可用，所以本清单声明的是“未装配”，不是“坏了”。

如果以后决定把它接入主控工具面，需要改三处：在 `_MODULES` 加一行 `"cache_tools"`；按现算重冻两份快照（Lean 关 126 → 128、Lean 开 129 → 131 件工具，`tests/golden/tool_surface_snapshot.json` 与 `tests/golden/agent_surface_snapshot.json`，先用 `python scripts/golden_diff.py` 看差异、再用 `python scripts/refreeze_goldens.py --write`）；因为这会扩大 `M` 的权限面（其中 `cache.warm` 能花钱），按 FC-27 的规定走人工审查。

## 不在本清单里的情况

- **按开关刻意跳过的模块**：`formal_tools` 已经在 `_MODULES` 里，但 Lean 关闭时由 `leanscope.LEAN_ONLY_TOOL_MODULES` 排除，不装配。这是按用户开关做的决定，读数记在 `RegistryBuild.lean_off` 里，不是“写了没装配”；判据见 `tests/test_lean_switch.py`。
- **装配失败的模块**：`register()` 抛异常、`roles` 拼错被拒等，会出现在 `RegistryBuild.skipped` 里，使 `RegistryBuild.ok` 为假，`strict=True` 时直接抛出。那是缺陷，不是已知未接线，不能写进本清单。

需要确认时，可在 `agentflow/` 下运行 `python -B -m pytest -q tests/test_known_unwired_modules.py tests/test_cache_tools_are_known_unwired.py`；`_MODULES` 与工具总数的现算口径见 `src/agentflow/tools/__init__.py` 与 `tools.build_registry()`。
