# tests/golden —— 冻结快照（生成物，禁改区）

> 四份快照冻结的是"改前 = 改后"的**可比对象**。它们不是文档，是判据的尺子：
> 重冻一次，就等于换了一把尺子 —— 所以重冻必须由人逐格看过 diff。
> 这些文件在 `.noai-paths` 里登记为 `eval-criteria` 的 FC-27 禁改区，改它们要 2 名 reviewer。

## 谁读

要重冻快照的人（先看 diff）、以及排查"判据为什么红"的人。

## 四份快照

| 文件 | 冻结了什么 | 读它的判据 | 怎么重生成 |
|---|---|---|---|
| `agent_surface_snapshot.json` | 角色"面"：每个角色拿到的动作与工具 | `tests/test_agent_surface_snapshot.py`、`tests/test_action_face_has_no_dangling_handlers.py` | `python scripts/refreeze_goldens.py --write` |
| `tool_surface_snapshot.json` | 工具面：工具名 / 角色 / 两根轴 / CLI 输出 | `tests/test_tool_surface_snapshot.py` | `python scripts/refreeze_goldens.py --write` |
| `run_topic_snapshot.json` | 一次 `runflow.run_topic` 的全部可观察后果（六件产物、四张表、公开签名） | `tests/test_runflow_snapshot.py`、`tests/test_run_topic_snapshot_is_registered.py` | `python -B tests/test_runflow_snapshot.py --write` |
| `verify_all_snapshot.json` | `verify.verify_all` 对一批夹具工作区的审计结论（时间戳遮成 `<TS>`） | `tests/test_verify_snapshot.py` | `python -B tests/test_verify_snapshot.py --write` |

`scripts/refreeze_goldens.py` **只覆盖前两份**（另外两份要跑真实工作区，代价与落盘面不同）。

## 重冻的正确顺序

```powershell
# 1) 先只报差异（0 = 与现值一致 / 1 = 有差异 / 2 = 没查成）
python scripts/refreeze_goldens.py

# 2) 逐格 diff —— 这是"这一改到底动了哪一格"的唯一机器读数，必须人读
python scripts/golden_diff.py

# 3) 确认改动是想要的，再重冻（禁改区动作；写完仍要人逐格看过）
python scripts/refreeze_goldens.py --write
```

## 邻居

上游：`src/agentflow/` 的声明与装配（快照由它们现算）。下游：`scripts/golden_diff.py`
与发布门。快照的 sha256 还要与 `.noai-approvals.json` 对齐：`noai_gate --check-approvals`
会判 `stale`（登记过、版本漂了）或 `unregistered`（从没登记）—— 两者必须分得开。
