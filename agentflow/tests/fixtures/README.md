# tests/fixtures —— 判据夹具（素材，不是判据）

> 这里的文件是**判据要读的素材**：冻结的提示词字面量、可重放的工作区、有代表性的行数据、
> 一份文本层乱码的 PDF。判据本体在 `tests/test_*.py`；这里的文件不改行为，只提供输入。

## 谁读

改判据的人（找"这条判据吃的输入在哪"）、以及复核历史读数的人。
**这些文件大多是从真实事故现场导出的，不要为了让某条判据变绿而改它们** ——
要改先读引用它的那条判据的 docstring。

## 逐文件

| 文件 | 是什么 | 引用它的判据 |
|---|---|---|
| `98b_replay/` | 一份可重放的旧工作区（5 份稿 + 7 行验证台账），见 [`98b_replay/README.md`](98b_replay/README.md) | `test_98b_replay_reads_zero_signed_and_no_lock.py` |
| `f_prompt_literals.json` | F 的提示词字面量冻结副本 | `test_the_f_prompt_literals_are_frozen.py` |
| `garbled-symbol-layer.pdf` | 一份文本层乱码的 PDF（验证"可读性判据"在真乱码上判红） | `test_garbledchk_readability_one_body.py` |
| `mp3_r3_lit_candidates_48rows.json` | mp3 第三轮 48 行待裁文献候选（三态读数的真实输入） | `test_pending_list_is_three_state.py` |
| `p3-verify2-dependencies-8rows.json` | 8 行依赖分组数据（二维分组） | `test_two_dimensional_dependency_grouping.py` |
| `paper_rewrite_86_reviewed_bit.json` | paper-rewrite-86 的 `reviewed` 位快照 | `_two_axes.py`（被两条轴判据共用） |
| `prompt_cache_warm.json` | 一次缓存预热读数（提示词冻结表的对照） | `test_agent_prompts.py` |
| `public_dead_baseline.json` | "公开面死项"基线 | `test_clean_invariant.py` |
| `tool_declaration_baseline.json` | 工具声明基线（账骨架渲染用） | `_skeleton.py` |
| `two_axes_scene.json` | 等级/档位两根轴的现场横表输入 | `_two_axes.py` |

名单以 `git ls-files tests/fixtures` 为准；别的分支/在飞的工作可能再往这里加素材，
新增时请在上面这张表里补一行并写清引用它的判据。

## 怎么用

```powershell
# 跑引用某个夹具的判据（在 agentflow/ 下）
python -m pytest -q tests/test_98b_replay_reads_zero_signed_and_no_lock.py
```

## 邻居

上游：判据文件与历史真机导出。下游：`tests/test_*.py`。与 `tests/golden/` 的分工：
**`golden/` 是"冻结的可比对象"（重冻要人审、在禁改区）；`fixtures/` 是"判据的输入素材"**。
