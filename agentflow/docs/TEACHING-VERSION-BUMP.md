# 抬提示词版本：哪些改动要抬，抬的时候同步什么

## 一、什么算改了“教法”或“工具面”

提示词是模型每一趟读到的正文、工具行与事实块的集合。`agent_prompts.PROMPT_VERSION`（当前 `p411`）是这一版提示词的名字；只要模型读到的字节变了，版本号就要抬一格。具体来说：改 `specs/<role>.py` 的 `SPEC`、`ACTIONS`、policy 或 `SEARCH_STYLE` 一类写死正文，要抬；改工具名、摘要、必填参数或副作用声明，要抬；改边表、写集、可召唤面，要抬；改技能索引行（slug、一句简介、何时用），要抬。只改技能手册正文而索引行不动，通常不要抬；改工具的 `returns=` 通常不要抬，但会动声明快照；改注释、docstring 与文档，不要抬。拿不准时的判据只有一条：模型读到的字节变了吗？变了就抬。

## 二、同一笔里要同步的位置

| # | 落点 | 改什么 | 命令或判据 |
|---|---|---|---|
| 1 | `src/agentflow/agent_prompts.py` | `PROMPT_VERSION` 从 `pNNN` 抬到下一格 | 源码里不再有旧版逐条版本账（行首 `#: pNNN` 风格），凝练沿革只在 `docs/PROMPT-HISTORY.md` |
| 2 | `tests/test_agent_prompts.py` | 十一格（10 个专家 + 主控 M）的冻结摘要逐格重算 | `python scripts/recompute_prompt_digests.py` 先只报，确认后加 `--write` |
| 3 | `tests/golden/agent_surface_snapshot.json` 与 `tests/golden/tool_surface_snapshot.json` | 角色面与工具面两份快照按现算重冻 | `python scripts/golden_diff.py` 逐格看差异，再 `python scripts/refreeze_goldens.py --write` |
| 4 | `docs/PROMPT-HISTORY.md` 账末 | 追加一节，标题写 `## pB`（或 `## pA–pB`，末号是当前版），正文说清动了哪几格、哪一格没动 | 判据 `test_the_prompt_history_is_the_only_ledger.py` 解析 `## pNNN` 节头，要求末节标题的末号等于 `PROMPT_VERSION`；只改号不落账或只落账不改号都会红 |
| 5 | `src/agentflow/promptstability.py` 与 `tests/test_prompt_stability.py` | 只有动了事实落点或键集时才动：在 `STEP_VOLATILE_FACTS` 与 `_VOLATILE_FACT_SETS` 末尾追加一格 | `volatile_facts_digest()` 用现算的 `count` 与 `keys_sha256`，不手抄 |
| 6 | `tests/fixtures/prompt_cache_warm.json` | 重跑两档真预热，重落新鲜度读数 | `python scripts/warm_prompt_cache.py`（会花钱；内置上限默认 0.10 美元） |

两份 golden 是判据的尺子，重冻等于换尺子，属于 FC-27 意义上的敏感动作：先看 `golden_diff.py` 的逐格差异，再由人确认。warm 是花真钱的上游调用，先预检再跑，未获批准时把 stale 记为待办。机器审计或人审的批准流程见 [`NOAI-GOVERNANCE.md`](NOAI-GOVERNANCE.md)。

旧版列过“重新生成 ROLE-GUIDE 与 SYSTEM-COMPONENTS 两份工具面文档”这一步。现在这两份是手写说明，不再由脚本整份生成，也不参与提示词摘要；版本抬格时按需人工核对其中写的工具数与动作数即可，不需要为它们跑生成器。

## 三、操作顺序

```powershell
# 0) 先看当前版本号与账末是否同一版
python -B -c "import sys;sys.path.insert(0,'src');from agentflow import agent_prompts as A;print(A.PROMPT_VERSION)"

# 1) 改教法或工具面：specs / tools / 技能索引行

# 2) 抬号：编辑 src/agentflow/agent_prompts.py 的 PROMPT_VERSION

# 3) 十一格摘要：先只报，再写回
python scripts/recompute_prompt_digests.py           # 0=一致 / 1=漂了 / 2=没查成
python scripts/recompute_prompt_digests.py --write

# 4) 两份 golden：先逐格 diff，再重冻
python scripts/refreeze_goldens.py
python scripts/golden_diff.py
python scripts/refreeze_goldens.py --write

# 5) 在 docs/PROMPT-HISTORY.md 账末追加一节，末行写 本笔 = pNNN

# 6) 如动了事实落点或键集，补 promptstability 的 volatile 账本

# 7) warm 两档真跑（花钱；未获批准时把这一步记为待办）
python scripts/warm_prompt_cache.py
```

收尾自检：`recompute_prompt_digests.py`、`refreeze_goldens.py` 不带 `--write` 时都应报告一致；再跑 `python -B -m pytest -q tests/test_agent_prompts.py tests/test_prompt_stability.py tests/test_the_prompt_history_is_the_only_ledger.py` 以及两份快照判据 `tests/test_agent_surface_snapshot.py`、`tests/test_tool_surface_snapshot.py`。

## 四、漏掉哪一处会在哪里红

| 漏掉 | 会红在 | 症状 |
|---|---|---|
| 号没抬 | `test_the_prompt_history_is_the_only_ledger` | 账末是 `pNNN`，而 `PROMPT_VERSION` 还是上一版 |
| 十一格没重算 | `test_agent_prompts` | 某几格“现算 ≠ 冻结” |
| golden 没重冻 | `test_agent_surface_snapshot`、`test_tool_surface_snapshot` | 冻结快照与现值逐字不同 |
| 账末没写 | 同第一行 | 版本抬了而账没落，或账落了而号没抬 |
| volatile 账本没跟 | `test_prompt_stability` | `_VOLATILE_FACT_SETS` 与 `STEP_VOLATILE_FACTS` 键集不等 |
| warm 没重跑 | `test_prompt_cache_warm` | 缓存读数 stale（是没重落，不是坏了） |

两件容易搞反的事：其一，版本号是这一版的名字，账末是它的落点，两件事必须同一笔完成，两个方向都会红；其二，即使“十一格只有一格变”也要整表重算，不能手改某一格。摘要函数里有夹具替换与归一化，手写一份就不再是同一条判据的尺子。

延伸阅读：版本账本体见 [`PROMPT-HISTORY.md`](PROMPT-HISTORY.md)，预测工具的读法见 `scripts/warm_prompt_cache.py`，快照判据见 `tests/test_agent_surface_snapshot.py` 与 `tests/test_tool_surface_snapshot.py`，术语见 [`GLOSSARY.md`](GLOSSARY.md)。
