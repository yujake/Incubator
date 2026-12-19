# -*- coding: utf-8 -*-
"""停机的唯一实现：优雅停止与强制停止，以及"把子进程一起停掉"。

## 为什么要有这一个模块

用户口径：优雅停止还要提醒那些 Agent 把发起的进程一起停掉，强制停止是直接杀掉；
两档都应该是主控 M 的 tool。

"停机"这件事散在三处、且「没有一处管得住子进程」：

- `conductor.stop`（工具，M 专用）：优雅停止 —— 喊停 → 有界收尾 → 合成终态 → 落续跑简报，
  但它「不停 M 自己的步循环」，也「不管 E 起的那条实验子进程」（一个 600 s 的枚举实验会
  继续把这 600 s 跑完）；
- `--stop-file`：单趟 `run-agent` 要靠步循环顶上看一眼才看得到它；
- 多轮自主跑：`autonomy._stop_before_round` 在每轮之间看一次。

现在三处共用本模块的「一个停机文件 + 一份子进程登记」：

```text
<工作区>/.agentflow-stop           停机开关（JSON：谁在什么时候、因为什么、是不是强制）
<工作区>/runs/<role>-<sid>.pid     这一趟起的进程（pid + 启动时间 + 角色 + sid）
```

## 三态纪律（这个模块的每一格都要能分开）

| 状态 | 读数 |
|---|---|
| 没人叫停 | `stop_state()` 返回 `None`（不是 `{}`、不是"空文件"） |
| 叫停、优雅 | `{"force": false, "reason": …, "by": …}` |
| 叫停、强制 | `{"force": true, …}` —— 强制那条路会「先落记录再杀进程树」 |

## 子进程为什么要登记而不是"随父进程一起死"

在 Windows 上杀掉父进程「不会」带走子进程（`job_kill` 之后 python 子进程照旧把那一趟跑完）。
所以要：① 起进程时登记 pid；② 强制停止时按登记逐个 `taskkill /T /F`（`/T` 连子孙一起）；
③ 优雅停止时把停机文件给子进程看见 —— E 的脚本等待循环每 0.2 s 看一次它。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping

#: 停机开关的文件名（在工作区根下）。
STOP_FILE_NAME = ".agentflow-stop"
#: 子进程登记的目录（`<工作区>/runs/`）。
PID_DIR_NAME = "runs"
#: 停机开关缺省的理由码（与 `conductor` 的取消词表同源，见 `CANCEL_CODES`）。
DEFAULT_REASON = "user"
#: 墓碑的文件名（`<工作区>/runs/` 下）：删掉开关之后留下"停过"这件事。
STOP_CLOSED_NAME = "stop-closed.jsonl"
#: 开关负载里的作用面清单键：一份开关可以同时管多支（多支并列）。
#:
#: 为什么不是"一个文件一支"：开关文件是"谁在什么时候为什么叫停"的唯一审计面，
#: 拆成 N 份就要读侧自己聚合 N 个文件，而那 N 份互相矛盾的形态没有任何判据能拦
#: （同一时刻两把开关、一支被撤另一支还在）。清单落在同一份负载里，读侧仍只有一个
#: 读口（`read_stop` + `stop_scope`），"多支"是这份负载里的一个字段而不是第二套读法。
SCOPES_KEY = "root_task_ids"
#: 每一支的落盘留痕（谁按的 / 何时 / 为什么 / 是不是强停）—— 按 scope 幂等。
#:
#: 为什么留痕要逐支记：顶层那几格（`reason` / `by` / `at`）说的是第一支那一次的请求；
#: 第二支的请求若只写进清单、不写留痕，"第二个停"就只剩一个编号 —— 事后读不出它是
#: 谁在什么时候按的、按的是什么理由。
SCOPE_LOG_KEY = "scope_log"


def stop_path(root: str | Path, explicit: str | Path | None = None) -> Path:
    """停机开关落在哪：显式给了就用它，否则 `<工作区>/.agentflow-stop`。"""
    if explicit:
        return Path(explicit)
    return Path(root) / STOP_FILE_NAME


# ====================================================================== 写路径上的可选钩子
#
# 与 `sessions.py` / `userio.py` 同一族（`sse.attach()` 把三个模块的钩子接成
# "发对应 kind 的事件"），同三条纪律：
#
# 1. 缺省 `None` ⇒ 既有行为逐字节不变；
# 2. 监听器是旁路：它坏掉不许把停机路径带坏（接住异常并记进 `stop_hook_problem()`，
#    不是静默吞掉 —— 三态纪律：不许把"没查成"折成"没发生"）；
# 3. 只有开关真的变了才通知 —— `created`（新写）、`upgraded`（升级成强制）与
#    `scoped`（同一个开关上多并列了一支作用面）算变，
#    `existing`（盘上已有一把、这次什么都没改）与"没开关可撤"不算。
#    理由与 `request_stop_detail` 把"结局"单独返回是同一条：把"喊了一声但什么都没变"
#    也报成变化，读的人就分不出"谁真的叫停过"。
#
#: 停机开关变化后的监听器：`(root, action, payload) -> None`；
#: `action` 是 `"created"` / `"upgraded"` / `"scoped"` / `"cleared"` 四档，`payload` 是
#: 开关里那份内容（`cleared` 时是那次撤掉之前读到的那一份，读不到就是 `{}`）。
_STOP_HOOK: "Callable[[Any, str, Mapping[str, Any]], None] | None" = None
#: 上一次监听器抛出的问题（空串 = 没出过问题）。
_STOP_HOOK_PROBLEM: str = ""


def set_stop_hook(hook: "Callable[[Any, str, Mapping[str, Any]], None] | None"
                  ) -> "Callable[[Any, str, Mapping[str, Any]], None] | None":
    """装上/撤掉"停机开关变化之后"的监听器；返回被替换掉的那一个。"""
    global _STOP_HOOK  # noqa: PLW0603 - 一个进程一个槽，与 sessions 那一族同形
    previous, _STOP_HOOK = _STOP_HOOK, hook
    return previous


def stop_hook_problem() -> str:
    """监听器上一次抛出的问题（空串 = 没出过问题）。"""
    return _STOP_HOOK_PROBLEM


def _notify_stop(root: str | Path, action: str,
                 payload: Mapping[str, Any]) -> None:
    """把"开关变了"交给监听器（没装 ⇒ 立刻返回）；接住异常并记一条读数。"""
    global _STOP_HOOK_PROBLEM  # noqa: PLW0603 - 只记最近一条
    hook = _STOP_HOOK
    if hook is None:
        return
    try:
        hook(root, action, payload)
    except Exception as exc:  # noqa: BLE001 - 旁路：见上面那一节的第 2 条
        _STOP_HOOK_PROBLEM = f"{type(exc).__name__}: {exc}"
    else:
        _STOP_HOOK_PROBLEM = ""


def _write_stop_payload(path: Path, payload: Mapping[str, Any]) -> None:
    """把一份开关负载原子地写回盘上（换行固定 `\\n`，与既有写点逐字同形）。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(dict(payload), ensure_ascii=False, indent=2, default=str) + "\n",
                    encoding="utf-8", newline="\n")


def _scope_log_entries(state: Mapping[str, Any] | None) -> list[dict[str, Any]]:
    """开关负载 → 作用面留痕（每一支一条，按落盘顺序、按编号去重）。

    老负载（只有 `root_task_id` 一格、没有 `scope_log`）补成一条：顶层那几个格
    （`reason` / `by` / `at` / `force`）本来就是那一次的留痕，不另造读数。
    读不懂的键一律跳过（不让一个坏格把整份作用面读空）。
    """
    if not isinstance(state, Mapping):
        return []
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    raw = state.get(SCOPE_LOG_KEY)
    if isinstance(raw, (list, tuple)):
        for item in raw:
            if not isinstance(item, Mapping):
                continue
            rid = str(item.get("root_task_id") or "")
            if not rid or rid in seen:
                continue
            seen.add(rid)
            out.append({"root_task_id": rid,
                        "reason": str(item.get("reason") or state.get("reason")
                                      or DEFAULT_REASON),
                        "by": str(item.get("by") or state.get("by") or "user"),
                        "at": str(item.get("at") or state.get("at") or ""),
                        "force": bool(item.get("force", state.get("force")))})
    ids = state.get(SCOPES_KEY)
    if not isinstance(ids, (list, tuple)):
        one = str(state.get("root_task_id") or "")
        ids = [one] if one else []
    for value in ids:
        rid = str(value or "")
        if not rid or rid in seen:
            continue
        seen.add(rid)
        out.append({"root_task_id": rid,
                    "reason": str(state.get("reason") or DEFAULT_REASON),
                    "by": str(state.get("by") or "user"),
                    "at": str(state.get("at") or ""),
                    "force": bool(state.get("force"))})
    return out


def stop_scopes(state: Mapping[str, Any] | None) -> list[str]:
    """这把开关管哪几支（有序、去重）；空表 = 全工作区（或负载读不懂）。

    读侧的唯一入口：`stop_scope` 与 `stop_hits` 都从这里取清单，调用方不许自己
    去摸 `root_task_ids` / `scope_log` 的键（摸出第二套读法，就是下一次漂移的现场）。
    老负载只有 `root_task_id` 一格 ⇒ 清单就是那一支，行为与改前逐字相同。
    """
    if not isinstance(state, Mapping) or "unreadable" in state:
        return []
    return [str(e["root_task_id"]) for e in _scope_log_entries(state)]


def request_stop_detail(root: str | Path, *, reason: str = DEFAULT_REASON, by: str = "user",
                        force: bool = False, sid: str | None = None,
                        explicit: str | Path | None = None,
                        root_task_id: str = "") -> tuple[dict[str, Any], str]:
    """写下停机开关，并回答"这把开关是谁的"。

    返回 `(负载, 结局)`，结局四态：

    - `"created"` —— 这次调用新写了开关（调用方可以清）；
    - `"upgraded"` —— 盘上已有一把别人写的开关，这次只追加了 `force` 升级（不许清）；
    - `"scoped"` —— 盘上已有一把别的支的开关，这次把这一支并列写进作用面
      （不许清；这不是"什么都没改"：新的那一支从这一刻起也在作用面里）；
    - `"existing"` —— 盘上已有的开关原样返回（这次什么都没改，不许清）。

    为什么要把"结局"与"负载"分开返回（而不是塞进负载）：负载是写进开关文件的内容，
    它是"谁在什么时候为什么叫停"的审计面；把调用方的结局塞进去会让下一次读它的人
    把"上一次是谁写的"与"这一次是谁在问"混起来。驱动器按这个结局决定要不要清：
    只有 `created` 才清（`upgraded` / `scoped` / `existing` 一律不动别人的痕迹）。

    ## `root_task_id`：这把开关管哪一支

    缺省（空串）= 全工作区（老行为逐字不变）；给了台账里的一个实例号 ⇒ 只对
    那一支（它自己 + 它的子孙）生效 —— 于是"停 D 那一支"不必停掉整个工作区。

    ## 多支并列（2026-12-12 修：第二个停不许被静默吞掉）

    改前这里对已存在的开关一律 `existing`（先到先得）：15:21:27 落了 `t-000003`
    那一次之后，16:30 再停 `t-000659` 时开关一个字节都没变 —— 盘上只剩
    "只管 t-000003 那一支"，而任务行 detail 写着"因只停 t-000659 那一支而终止"，
    两处读数互相矛盾（D3 自己的 notes 反复写"这把开关只管 t-000003 那一支，
    我不在那一支里"，而它那一行正是被 `t-000659` 那次 dispose 收的）。

    现在作用面是并列的：同一份负载里 `root_task_ids` 是清单、`scope_log` 是每一支的
    落盘留痕。同一支再请求 ⇒ 幂等（`existing`，不新增一条留痕）；不同的支 ⇒ 追加
    （`scoped`）。全工作区开关仍在场时不许被后来的请求窄化成某一支（作用面只许变宽，
    不许变窄）：`force` 仍可以升级；若升级请求同时点名了清单外的新支，同一笔
    把新支追加进作用面（结局仍记 `upgraded`，不因这一追加改结局词表）。
    """
    path = stop_path(root, explicit)
    want = str(root_task_id or "")
    existing = read_stop(root, explicit=explicit)
    if existing is not None and "unreadable" not in existing:
        if force and not bool(existing.get("force")):
            upgraded = dict(existing)
            upgraded.update({"force": True, "escalated_at": _now_iso(),
                             "escalated_by": str(by or "user")})
            entries = _scope_log_entries(existing)
            scopes = [str(e["root_task_id"]) for e in entries]
            for entry in entries:
                if not want or entry["root_task_id"] == want:
                    entry["force"] = True
            # 作用面只许变宽：force 升级这一笔若点名了清单外的新支，同笔把它并进来。
            # 否则 `upgraded` 早退回会让第二支的作用面被静默吞掉（与 :244-257 同一口径）。
            if want and scopes and want not in scopes:
                entries.append({"root_task_id": want,
                                "reason": str(reason or DEFAULT_REASON),
                                "by": str(by or "user"), "force": True,
                                "at": _now_iso()})
                upgraded[SCOPES_KEY] = scopes + [want]
                upgraded["root_task_id"] = scopes[0]
            if entries:
                upgraded[SCOPE_LOG_KEY] = entries
            _write_stop_payload(path, upgraded)
            _notify_stop(root, "upgraded", upgraded)
            return upgraded, "upgraded"
        scopes = stop_scopes(existing)
        if want and scopes and want not in scopes:
            added = dict(existing)
            entries = _scope_log_entries(existing)
            entries.append({"root_task_id": want,
                            "reason": str(reason or DEFAULT_REASON),
                            "by": str(by or "user"), "force": bool(force),
                            "at": _now_iso()})
            added[SCOPE_LOG_KEY] = entries
            added[SCOPES_KEY] = scopes + [want]
            added["root_task_id"] = scopes[0]
            _write_stop_payload(path, added)
            _notify_stop(root, "scoped", added)
            return added, "scoped"
        return existing, "existing"
    payload: dict[str, Any] = {"reason": str(reason or DEFAULT_REASON),
                               "by": str(by or "user"),
                               "force": bool(force), "at": _now_iso(),
                               "sid": str(sid or ""), "path": str(path)}
    if want:
        payload["root_task_id"] = want
        payload[SCOPES_KEY] = [want]
        payload[SCOPE_LOG_KEY] = [{"root_task_id": want,
                                   "reason": payload["reason"],
                                   "by": payload["by"], "force": bool(force),
                                   "at": payload["at"]}]
    _write_stop_payload(path, payload)
    _notify_stop(root, "created", payload)
    return payload, "created"


def stop_scope(state: Mapping[str, Any] | None) -> dict[str, Any]:
    """这把开关的作用面：`{"checked","scope","root_task_id","root_task_ids","reason"}`。

    - `scope="all"`：全工作区（老行为；缺省那一档）；
    - `scope="subtree"`：只管 `root_task_ids` 里那几支（多支并列）；
    - `checked=False`：读不成（`state` 不是 Mapping）⇒ 判不了，不许折成"全工作区"
      （那会把一把子树开关变成全停）。

    `root_task_id` 仍给第一支：只认单支的老读侧（与历史记录）照旧读得懂；
    判"这一支管不管我"请用 :func:`stop_hits`（它对清单里每一支都判一次），
    别拿 `root_task_id` 当唯一作用面 —— 那会把第二支静默漏掉。
    """
    if not isinstance(state, Mapping):
        return {"checked": False, "scope": "", "root_task_id": "",
                "root_task_ids": [], "reason": "没有开关负载 ⇒ 作用面判不了"}
    ids = stop_scopes(state)
    return {"checked": True, "scope": "subtree" if ids else "all",
            "root_task_id": ids[0] if ids else "", "root_task_ids": ids,
            "reason": ""}


def stop_hits(state: Mapping[str, Any] | None, *, task_id: str,
              inside: "Callable[[str, str], Mapping[str, Any]] | None" = None
              ) -> dict[str, Any]:
    """这把开关管不管 `task_id`（多支作用面的唯一读侧判据）。

    返回 `{checked, applies, decided, scopes, matched, why}`：

    | 字段 | 含义 |
    |---|---|
    | `checked` | 作用面读成了没有（负载读不懂 / 没负载 ⇒ False） |
    | `applies` | 这一支在不在作用面里（全工作区开关恒 True） |
    | `decided` | 这条结论是"判出来的"还是"判不了"（判不了 ≠ 不适用） |
    | `scopes` | 作用面清单（空表 = 全工作区） |
    | `matched` | 命中的那一支（`applies=True` 且是子树开关时） |

    多支的判法：清单里任一支把 `task_id` 判成"在里面"⇒ 停；每一支都判成"不在里面"
    ⇒ 不停（`decided=True`，这是"查过了、不适用"）；出现"判不了"且没有命中 ⇒
    不停但 `decided=False`（不许把"没查成"折成"不适用"，也不许折成"适用"）。

    为什么单起一条判据、而不让每个调用方各写一遍循环：`agent_loop` 的步首判据与
    `dispatch_stop_reading` 的派活前判据是同一件事的两个入口，各写一遍时
    "只判了第一支"不会有任何东西变红 —— 而它正是第二支被静默漏掉的形态。
    """
    out: dict[str, Any] = {"checked": False, "applies": False, "decided": False,
                           "scopes": [], "matched": "", "why": ""}
    scope = stop_scope(state)
    if not scope.get("checked"):
        out["why"] = f"作用面判不了（{scope.get('reason')}）⇒ 不停（判不了 ≠ 适用）"
        return out
    ids = [str(x) for x in (scope.get("root_task_ids") or [])]
    out["checked"] = True
    out["scopes"] = ids
    if not ids:
        out.update(applies=True, decided=True,
                   why="停机开关在（全工作区）⇒ 谁都停")
        return out
    me = str(task_id or "")
    if not me:
        out["why"] = ("这是一把只管某一支的开关，而这一层没有自己的台账号 ⇒ "
                      "判不了我在不在里面（判不了 ≠ 适用）")
        return out
    if not callable(inside):
        out["why"] = ("这是一把只管某一支的开关，但这一层没有「我这一支在不在里面」"
                      "的判据 ⇒ 不停（判不了 ≠ 适用）")
        return out
    problems: list[str] = []
    decided = True
    for rid in ids:
        try:
            got = dict(inside(rid, me) or {})
        except Exception as exc:  # noqa: BLE001 —— 判不成不是"在里面"，也不是"不在"
            problems.append(f"判 {me} 在不在 {rid} 那一支里时出错"
                            f"（{type(exc).__name__}: {exc}）")
            decided = False
            continue
        if not got.get("checked"):
            problems.append(f"判不了 {me} 在不在 {rid} 那一支里（{got.get('reason')}）")
            decided = False
            continue
        if got.get("inside"):
            out.update(applies=True, decided=True, matched=rid,
                       why=f"停机开关在（只管 {rid} 那一支，我在里面）")
            return out
    out["decided"] = decided
    if problems:
        out["why"] = ("；".join(problems) + " ⇒ 不停（判不了 ≠ 适用）"
                      if not decided else "；".join(problems))
    else:
        out["why"] = (f"这把开关只管 {'、'.join(ids)} 那一支，{me} 不在那一支里 ⇒ 不停"
                      "（子树开关不许变成全停）")
    return out


def _closure_reading(root: str | Path) -> dict[str, Any]:
    """墓碑三态的安全读法：`stop_closure` 不抛时原样返回，抛了也降级成 `unknown`。

    为什么派活判据要单独包一层：`dispatch_stop_reading` 是"派活前问一句"的读口，
    它的契约是不因为它读的东西坏了而抛（读不成要留读数，见下面 `checked=False`
    那一档）。墓碑是历史，不是当前开关 —— 历史读不出来不许连累"这一趟能不能派活"，
    但也绝不许折成"没停过"（三态纪律）。
    """
    try:
        return stop_closure(root)
    except Exception as exc:  # noqa: BLE001 —— 读历史失败不是"没有历史"
        return {"checked": False, "state": "unknown", "count": 0, "last": {},
                "path": str(closed_path(root)), "problems": [],
                "why": (f"停机历史读不成（{type(exc).__name__}: {exc}）⇒ 这一格没查成；"
                        "别把它读成「没停过」")}


def dispatch_stop_reading(root: str | Path, *, parent_task_id: str = "",
                          inside: "Callable[[str, str], Mapping[str, Any]] | None" = None,
                          explicit: str | Path | None = None) -> dict[str, Any]:
    """派活前问一句：现在有一把作用于这一支的停机开关吗（A / B2 的唯一判据）。

    与步首那道判据同一把尺：`read_stop` + `stop_scope` + `stop_reason_of`（`agent_loop`
    的 `_user_stop_reason` 也是这三个），不新造第二套。差别只在"我是谁"的取法：步首
    问"我是哪一趟"，这里问"我要往哪一支派活"（`parent_task_id`）。

    返回 `{checked, stopped, state, reason, path, why, closure}`：

    | `state` | `stopped` | 含义 |
    |---|---|---|
    | `none` | False | 盘上没有开关 ⇒ 照常派 |
    | `applies` | True | 全工作区开关，或子树开关且这一支在里面 |
    | `unreadable` | True | 开关在盘上但读不懂 ⇒ 与步首同向：读不懂不等于没人叫停 |
    | `other_branch` | False | 子树开关只管别的支（"停 D 那一支"不许停到 E） |
    | `unknown_scope` | False | 子树开关、但判不了在不在那一支 ⇒ 不停（判不了 ≠ 适用） |

    `checked=False` 是第四态：连开关都读不成（异常）⇒ 不停，但 `why` 里说明没查成。

    `closure` 是墓碑三态读口（`stop_closure`）的读数，不是对当前开关的又一次判定：
    开关被消费掉之后 `read_stop()` 返回 `None`，与"从来没人叫停"同形；`closure` 就是
    补那一格的。所以 `state="none"` 有两档，`why` 会分开说："没有停机记录" 与
    "开关已消费、这个工作区停过 N 次（历史）"。`unknown` 那一档也照实说"历史没查成"。
    """
    closure = _closure_reading(root)
    out: dict[str, Any] = {"checked": False, "stopped": False, "state": "unknown_scope",
                           "reason": "", "path": str(stop_path(root, explicit)), "why": "",
                           "closure": closure}
    try:
        state = read_stop(root, explicit=explicit)
    except Exception as exc:  # noqa: BLE001 —— 读不成不是"没人叫停"，要留读数
        out["why"] = (f"停机开关读不成（{type(exc).__name__}: {exc}）⇒ 这一格没查成；"
                      "不据此拦派活，但别把它读成「没有开关」")
        return out
    out["checked"] = True
    if state is None:
        closure_state = str(closure.get("state") or "")
        if closure_state == "closed":
            out.update(state="none",
                       why=(f"盘上没有停机开关 ⇒ 照常派活；但这个工作区停过 "
                            f"{closure.get('count')} 次并已消费（最后一次 "
                            f"{dict(closure.get('last') or {}).get('closed_at') or '?'}）"
                            "—— 那是停机历史，不是当前开关"))
        elif closure_state == "unknown":
            out.update(state="none",
                       why=("盘上没有停机开关 ⇒ 照常派活；但墓碑在盘上却读不出来 ⇒ "
                            "停机历史没查成，别读成「没停过」"))
        else:
            out.update(state="none",
                       why="盘上没有停机开关 ⇒ 照常派活；这个工作区也没有停机记录")
        return out
    out["reason"] = stop_reason_of(state)
    if "unreadable" in state:
        out.update(state="unreadable", stopped=True,
                   why=(f"停机开关在盘上但读不懂（{state.get('unreadable')}）⇒ "
                        "按「停机」处理（读不懂不等于没人叫停）"))
        return out
    scope = stop_scope(state)
    if not scope.get("checked"):
        out.update(state="unknown_scope",
                   why=f"开关作用面判不了（{scope.get('reason')}）⇒ 不停（判不了 ≠ 适用）")
        return out
    if scope.get("scope") != "subtree":
        out.update(state="applies", stopped=True,
                   why=(f"停机开关在（{out['reason'] or 'stop_file'}，全工作区）⇒ "
                        "不派新活"))
        return out
    ids = [str(x) for x in (scope.get("root_task_ids") or [])]
    me = str(parent_task_id or "")
    if not me:
        out.update(state="other_branch",
                   why=(f"这是一把只管 {'、'.join(ids)} 那一支的开关，派活方是树根"
                        "（没有父任务）⇒ 不在那一支里，不停（子树开关不许变成全停）"))
        return out
    hits = stop_hits(state, task_id=me, inside=inside)
    if hits.get("applies"):
        matched = str(hits.get("matched") or "")
        out.update(state="applies", stopped=True,
                   why=(f"停机开关在（{out['reason'] or 'stop_file'}，只管 {matched} "
                        f"那一支，我在里面）⇒ 不派新活"))
        return out
    if not hits.get("checked") or not hits.get("decided"):
        out.update(state="unknown_scope",
                   why=f"{hits.get('why') or '这一支在不在作用面里判不了'} ⇒ 不停（判不了 ≠ 适用）")
        return out
    out.update(state="other_branch",
               why=str(hits.get("why") or "这一支不在这把开关的作用面里 ⇒ 不停"))
    return out


# ============================================================ 单个子代理的中断信号（S-H）
#
# 为什么它不与上面那把开关共用一个文件（这是一处刻意的落位差异，理由要说清）：
# 工作区那把开关的语义是"先到先得、后来者原样返回 existing"
# （`request_stop_detail` 的注释逐字：「第一次写下的那份不许被后来的请求覆盖」）。
# 一个文件只能装一个目标 ⇒ 第二个被叫停的孩子会被读成 `existing` 而静默不停，
# 那正是"报告没写成"与"不用报告"长得一样的那一族。
# 所以"停某一个孩子"是一份信号一个目标：`runs/interrupts/<台账号>.json`，N 个目标 N 份。
# 三态照旧：读不懂 ⇒ `unreadable`（不许当成"没人叫停"）。

#: 中断信号目录（`<工作区>/runs/interrupts/`）。
INTERRUPT_DIR_NAME = "interrupts"
#: 中断信号的审计流水（与 `stop-history.jsonl` 同一个 `runs/` 目录）。
INTERRUPT_HISTORY_NAME = "interrupt-history.jsonl"
#: 逐子代理中断的理由码：它就是循环里那条停止理由的逐字同一个词（`agent_loop` 读它）。
INTERRUPT_REASON = "interrupted_by_parent"

#: 「停意是外面的人下的」那一族理由码（D19 的单一真身；`cli.EXIT_CODE_BY_STOP` 把它们
#: 全归 4，与 `budget` 同档但不同族 —— `budget` 是钱到顶，不是有人叫停）。
#:
#: 为什么要有一份显式的族表，而不是各处写 `== "stop_file"`：多轮驱动层在「下一轮开跑前」
#: 要判"上一轮是不是被用户叫停的"，而它只认 `waiting_for_user` / `escalated` 两档的话 ——
#: 于是上一轮以 `stop_file` 收工之后，第二轮照开（D19 的最深那一层）。三档分散在
#: `agent_loop._user_stop_reason`、`cli.EXIT_CODE_BY_STOP` 与这里各写一遍时，
#: 少写一档不会有任何东西变红；现在它们读同一份。
#:
#: 强停与父叫停为什么在同一族：对"这一趟还要不要往下跑"这个问题，三者的答案是同一个
#: （有一个比这一层更大的意思说"停"），区别只在审计面的理由码与是否杀进程树。
USER_STOP_REASONS: tuple[str, ...] = ("stop_file", "force_stop", INTERRUPT_REASON)


def interrupt_dir(root: str | Path) -> Path:
    """中断信号目录。"""
    return Path(root) / PID_DIR_NAME / INTERRUPT_DIR_NAME


def interrupt_path(root: str | Path, task_id: str) -> Path:
    """某一个子代理的中断信号落在哪（一个目标一份文件，见上面那段理由）。"""
    safe = "".join(c if c.isalnum() or c in "-_." else "_" for c in str(task_id or ""))
    return interrupt_dir(root) / f"{safe or '_'}.json"


def request_interrupt(root: str | Path, task_id: str, *,
                      reason: str = INTERRUPT_REASON, by: str = "",
                      by_task_id: str = "") -> dict[str, Any]:
    """写下"停这一个孩子当前那一轮"的信号。返回信号里那份负载。

    幂等（同一个目标已有一份 ⇒ 原样返回 `existing`）：与工作区那把开关同一条纪律 ——
    "谁在什么时候为什么叫停"只能有第一次那一份。
    """
    path = interrupt_path(root, task_id)
    existing = read_interrupt(root, task_id)
    if existing is not None and "unreadable" not in existing:
        return existing
    payload = {"reason": str(reason or INTERRUPT_REASON), "by": str(by or "?"),
               "by_task_id": str(by_task_id or ""), "target_task_id": str(task_id or ""),
               "at": _now_iso(), "path": str(path)}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str) + "\n",
                    encoding="utf-8", newline="\n")
    return payload


def read_interrupt(root: str | Path, task_id: str) -> dict[str, Any] | None:
    """读某一个目标的中断信号：没叫停 ⇒ `None`；叫停了但读不懂 ⇒ 带 `unreadable` 的负载。"""
    path = interrupt_path(root, task_id)
    if not path.is_file():
        return None
    try:
        raw = path.read_text(encoding="utf-8")
        data = json.loads(raw) if raw.strip() else {}
        if not isinstance(data, dict):
            raise ValueError(f"顶层不是对象（{type(data).__name__}）")
    except Exception as exc:  # noqa: BLE001 —— 读不懂就是读不懂（三态：不许折成"没叫停"）
        return {"reason": INTERRUPT_REASON, "by": "?", "by_task_id": "",
                "target_task_id": str(task_id or ""), "at": "", "path": str(path),
                "unreadable": f"{type(exc).__name__}: {exc}"}
    data.setdefault("reason", INTERRUPT_REASON)
    data.setdefault("by", "?")
    data.setdefault("target_task_id", str(task_id or ""))
    data.setdefault("path", str(path))
    return data


def interrupt_applies(state: Mapping[str, Any] | None, my_task_id: str) -> dict[str, Any]:
    """这份信号管不管我：`{"checked","applies","reason"}`。

    只有精确的那一个目标才停（DSH `interrupt_agent` 的授权面：目标必须是后代，
    而停止只落在目标自己那一轮）。别人名字的信号对我不适用，而且那是"查过了、
    不适用"，不是"没查成" —— 两者分得开正是这个函数存在的理由。
    """
    if not isinstance(state, Mapping):
        return {"checked": False, "applies": False, "reason": "没有信号负载 ⇒ 判不了"}
    target = str(state.get("target_task_id") or "")
    me = str(my_task_id or "")
    if not target or not me:
        return {"checked": False, "applies": False,
                "reason": "没有目标编号或我没有台账号 ⇒ 判不了（判不了 ≠ 适用）"}
    return {"checked": True, "applies": target == me,
            "reason": "" if target == me else f"这份信号是给 {target} 的，不是我（{me}）"}


def consume_interrupt(root: str | Path, task_id: str, *, sid: str | None = None,
                      level: str = INTERRUPT_REASON) -> dict[str, Any]:
    """撤走这一份信号并把审计写进 `runs/interrupt-history.jsonl`（一次性信号）。"""
    path = interrupt_path(root, task_id)
    state = read_interrupt(root, task_id) or {}
    entry = {"at": _now_iso(), "level": str(level), "target_task_id": str(task_id or ""),
             "sid": str(sid or ""), "reason": str(state.get("reason") or ""),
             "by": str(state.get("by") or ""), "by_task_id": str(state.get("by_task_id") or "")}
    try:
        hist = interrupt_dir(root) / INTERRUPT_HISTORY_NAME
        hist.parent.mkdir(parents=True, exist_ok=True)
        with hist.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False, default=str) + "\n")
    except OSError:
        pass        # 审计写不成不改变"信号已撤走"这件事（返回到调用方去读 `removed`）
    try:
        if path.is_file():
            path.unlink()
            return {**entry, "removed": True}
    except OSError:
        return {**entry, "removed": False}
    return {**entry, "removed": False}


def interrupt_history(root: str | Path, limit: int = 5) -> list[dict[str, Any]]:
    """最近几条中断审计（读不成返回空表 —— 调用方要自己判"没有"与"读不到"）。"""
    hist = interrupt_dir(root) / INTERRUPT_HISTORY_NAME
    if not hist.is_file():
        return []
    out: list[dict[str, Any]] = []
    try:
        for line in hist.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line:
                out.append(json.loads(line))
    except Exception:  # noqa: BLE001 —— 坏行不许让整个历史读不出来
        return out
    return out[-max(1, int(limit)):]


def request_stop(root: str | Path, *, reason: str = DEFAULT_REASON, by: str = "user",
                 force: bool = False, sid: str | None = None,
                 explicit: str | Path | None = None,
                 root_task_id: str = "") -> dict[str, Any]:
    """写下停机开关（幂等：已经有了就原样返回，不改第一次的理由）。

    返回开关里那份负载（`{reason, by, force, at, sid, path}`，给了子树根时多一格
    `root_task_id`）。
    为什么把理由与"谁说的"写进「文件内容」而不是只建一个空文件：
    "谁在什么时候为什么叫停"是事后唯一能回答"这一趟为什么停"的东西，
    而空文件只能回答"停过"。第一次写下的那份不许被后来的请求覆盖
    （同一趟里 M 与用户都可能叫停，先到先得 —— 与 `conductor` 的终态口径一致）。

    需要知道"这把开关是不是我写的"（退出码 `0/3/4`）时用 :func:`request_stop_detail`：
    这里刻意保持旧签名与旧返回，免得调用方为了一个读数去改一遍。
    """
    return request_stop_detail(root, reason=reason, by=by, force=force, sid=sid,
                               explicit=explicit, root_task_id=root_task_id)[0]


def read_stop(root: str | Path, *, explicit: str | Path | None = None) -> dict[str, Any] | None:
    """读停机开关。没叫停 ⇒ `None`；叫停了但读不懂 ⇒ 带 `unreadable` 的负载（不许读成"没叫停"）。

    第三态为什么要单列：一个坏掉的开关文件被读成"没人叫停"，等于「停机请求消失」 ——
    而"没查成"与"查过了没问题"必须分得开（本项目的三态纪律）。

    开关的生命周期见 `consume_stop`：它是一份"信号"，
    被一趟运行消费之后就撤走，审计留在 `runs/stop-history.jsonl` 里。全工作区那一档
    是树根在那一趟收尾时才撤（业主裁定「M 停整棵树」：读的时候谁都不删，
    见 `AgentLoop._consume_stop_at_teardown`），不是"第一个读到的"。
    """
    path = stop_path(root, explicit)
    if not path.is_file():
        return None
    try:
        raw = path.read_text(encoding="utf-8")
        data = json.loads(raw) if raw.strip() else {}
        if not isinstance(data, dict):
            raise ValueError(f"顶层不是对象（{type(data).__name__}）")
    except Exception as exc:  # noqa: BLE001 —— 读不懂就是读不懂，不许当成"没叫停"
        return {"reason": DEFAULT_REASON, "by": "?", "force": False,
                "at": "", "sid": "", "path": str(path),
                "unreadable": f"{type(exc).__name__}: {exc}"}
    data.setdefault("reason", DEFAULT_REASON)
    data.setdefault("by", "?")
    data.setdefault("force", False)
    data.setdefault("path", str(path))
    return data


def stop_reason_of(state: Mapping[str, Any] | None) -> str:
    """开关负载 → 循环的停止理由码（`force_stop` / `stop_file`；没开关 = 空串）。

    为什么把它收成一处：这个三行判断若在 `agent_loop._user_stop_reason` 里写两遍、
    在 `autonomy` 与 `cli` 又要各写一遍。四处各写一份时，"强制那一档被少写一次"不会
    有任何东西变红，而它正是"用户要它立刻停、它却按优雅停收工"的那种错。

    三态：`state` 不是 Mapping ⇒ 空串（判不了 ⇒ 不当成叫停，由调用方自己的读数承担）；
    盘上有开关且 `force=true` ⇒ `force_stop`；否则 `stop_file`。
    """
    if not isinstance(state, Mapping) or not state:
        return ""
    return "force_stop" if bool(state.get("force")) else "stop_file"


def stop_attribution_of(state: Mapping[str, Any] | None) -> dict[str, Any]:
    """开关负载 → 「谁在叫停、为什么」的人话（不改 :func:`stop_reason_of` 的理由码）。

    为什么另开一格：`stop_reason_of` 回答的是"哪一档停止"（它决定退出码与
    `USER_STOP_REASONS` 的分类），而"谁按的、按的是什么理由"只写在开关负载的
    `by` / `reason` 里。把两者折成一格，要么改掉退出码语义、要么把负载丢掉 ——
    真机 lp-ball-9 的末行就是这么写的：`by=M`、`reason=budget`（主控自己按
    $1.00 保留线叫停），而 `agent_loop._stop_note` 只有一个 `stop_file` 码，
    于是渲染成「用户叫停」。这里把负载原样翻成人话，理由码一个字不动。

    三态：不是 Mapping / 空 ⇒ `checked=False`（"没读到" ≠ "用户叫停"）。
    """
    if not isinstance(state, Mapping) or not state:
        return {"checked": False, "by": "", "reason": "", "actor": "", "label": ""}
    by = str(state.get("by") or "?")
    reason = str(state.get("reason") or DEFAULT_REASON)
    if by in ("user", "?"):
        actor = "用户"
    elif by == "M":
        actor = "主控 M 自己"
    else:
        actor = f"{by} 自己"
    label = f"{actor}叫停"
    if reason == "budget":
        # 这一档是"按钱叫停"：真机是 M 自设的 $1.00 保留线，不是框架预算耗尽。
        label = f"{actor}按预算保留线叫停"
    return {"checked": True, "by": by, "reason": reason, "actor": actor, "label": label}


def history_path(root: str | Path) -> Path:
    """停机历史（每一次"被消费掉的叫停"一行 JSON）——审计记录不随开关一起消失。"""
    return Path(root) / PID_DIR_NAME / "stop-history.jsonl"


def _append_history(root: str | Path, record: Mapping[str, Any]) -> bool:
    """把一条消费记录追加进 `runs/stop-history.jsonl`（写不下去 ⇒ False，不抛）。

    唯一写点：整份撤掉与"逐支撤"两路都要留同一形状的账，各写一份 JSON 序列化迟早
    在缩进/`default=` 上分叉。
    """
    try:
        hist = history_path(root)
        hist.parent.mkdir(parents=True, exist_ok=True)
        with hist.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
    except OSError:
        return False
    return True


def consume_stop(root: str | Path, *, sid: str | None = None, level: str = "stop_file",
                 explicit: str | Path | None = None, remove: bool = True,
                 programs: Mapping[str, Any] | None = None,
                 scope: str = "") -> dict[str, Any]:
    """消费掉这一把开关：把"谁在什么时候为什么叫停、被哪一趟用掉"记进历史，然后撤掉它。

    ## 为什么必须撤

    开关若留在盘上：`conductor.stop` 停了一趟之后，紧接着的 `--resume` 在第 0 步
    就被同一把开关停掉（0 步、0 次模型调用），而同一个工具的产物里写着"可续跑的步检查点 +
    续跑简报" —— 两件事互相拆台；连带 E 的实验子进程也会一出现就被它杀掉。
    所以开关是一次性信号（停一趟、记一笔、撤走），下一次叫停要重新写一份
    （`request_stop` 于是不会把"用户第二次叫停"当成幂等请求吃掉）。

    ## `remove=False`（S4 子树开关 + 业主裁定的「整棵树」）

    一档上多个循环（同一棵树里并行的子孙、或同一支上的多个循环）各自都要读到
    这把开关，所以只有「撤它有责任的那一个」撤它 —— 全工作区开关是树根
    （`AgentLoop._is_tree_root`：没有台账号 / 没有父任务的那一趟），子树开关是
    那一支的根（`my_task_id == root_task_id`）；别的人都只记一笔
    （`removed=False`，`level` 里带自己是哪一档）。否则"先读到的那个把开关吃掉"，
    后面的成员下一刻读到的就是"没人叫停"、静默继续跑
    （与"开关留在盘上"同一族，只是方向反过来）。

    读的时候连树根也不删（业主裁定「M 停整棵树」的删除半）：树根的删除推迟到
    这一趟自己的收尾（`AgentLoop._consume_stop_at_teardown`，排在 `agent_run_end`
    之后），因为树根也是"先读到的那一个"—— 读到即删，还没走到步边界的兄弟/子孙
    下一刻读到的同样是"没人叫停"。所以本函数的调用分两处：成员在读取时以
    `remove=False` 记一笔，树根在收工时以 `remove=True` 记这一笔并撤走文件。
    撤不掉/写不进历史都不改变"这一趟已收工"这个事实（照旧返回负载）。

    ## 为什么审计不丢

    历史行落在 `runs/stop-history.jsonl`（append-only）：`{…开关负载…, consumed_at,
    consumed_by_sid, level, remove_requested, removed}`；`agentflow stop --status`
    在开关不在时会把它读出来。

    ## `remove_requested` 与 `removed` 为什么要分开（B4，2026-11-15）

    改前这里先写 `record["removed"] = bool(remove)`、再去 `path.unlink()`，而
    `unlink` 失败被 `except OSError: pass` 吞掉 ⇒ 撤不掉（Windows 上被别的进程
    `open()` 占着就够）时历史仍写 `removed=true`：审计与盘上事实相反，而开关还在
    盘上 ⇒ 下一趟被同一把开关再停一次（正是 `draft/37` §140 那个 bug 的反向复发）。

    现在两格分开记：`remove_requested` = 调用方要求撤，`removed` = 撤完之后复查
    盘上确实没有（不是"unlink 没抛异常"）；成功多记 `removed_at`，失败多记
    `remove_problem`（原话）。读侧只把 `removed=true` 当删除，老记录（只有请求值、
    没有 `remove_requested`）读作 `unknown_legacy` —— 见 :func:`consumption_outcome`。

    代价（如实写在这里）：为了让 `removed` 记结局，删除必须排在写历史之前；于是
    "历史写不进去"从"审计在、开关还在"变成"开关已撤、审计没落"（改前那条 `except
    OSError: pass` 的方向反过来）。返回值仍带真实结局，且删除胜利是这一笔的主结局
    —— 三态纪律选择把"盘上事实"放在第一位。

    ## `programs`（停机对程序做了什么）

    `stop_programs` 的读数（强停杀了哪几个、优雅停在宽限里点了谁的名、或者"程序状态
    没查成"）随这一笔一起落盘。没有这一格，"这一停对程序做了什么"在审计面上完全看不见。
    不给（`None`）就一个字节都不多写：与"特意写了空"分开。

    ## 墓碑（B5，2026-11-15）：删掉之后要留下"停过"这件事

    改前删掉开关之后 `read_stop()` 返回 `None` —— 与"从来没有人叫停"同形，停机之后
    往同一个工作区写盘既不拦也不标记（反例③，真机 22:54 那三份产物就归不到账上）。
    现在真删掉时会追加一行墓碑 `runs/stop-closed.jsonl`（时间 + 理由 + 哪一趟：sid /
    level），读口 :func:`stop_closure` 用三态回答"停过没有"：没文件 = `none`、
    有可读墓碑 = `closed`、文件在但读不出来 = `unknown`（不许当"没停过"）。
    墓碑只在确实删掉的那一笔写；成员只记一笔（`remove=False`）不写墓碑 —— 开关还在
    盘上，那不是"停了并已消费"。

    ## `scope`（多支并列时的"只撤我这一支"）

    `scope` 给了 ⇒ 只把这一支从作用面清单里撤掉：开关文件改写（其余支原样留着，
    上下文那几格与它们的留痕一起留），历史记一笔 `consumed_scope` /
    `scopes_remaining`，`removed=False`（盘上那份开关还在，这不是"撤不掉"）。
    清单里只剩这一支时走老路：删文件 + 写墓碑。不给 `scope` ⇒ 整份撤掉（老行为）。

    为什么必须逐支撤：多支并列之后，"读到的那一支的根把整份文件删掉"会让另一支
    下一刻读到"没人叫停" —— 那正是 §140 的反向形态。逐支撤把撤销责任仍然留在
    "该为这一支负责的那一个"身上。
    """
    path = stop_path(root, explicit)
    state = read_stop(root, explicit=explicit)
    if state is None:
        # 没有开关可消费 ⇒ 空表（这不是"记了一笔空的"：什么都没发生，
        # 调用方据此知道"没有人叫停过"；要区分的那一档是"读了但读不懂"，
        # 那一支不返回 None 而是带 `unreadable` 的负载，照常被消费掉）。
        return {}
    want = str(scope or "")
    scopes = stop_scopes(state)
    remaining = [s for s in scopes if s != want] if want else []
    if want and want in scopes and remaining:
        # ---- 只撤这一支的作用面：开关仍在盘上（其余支还要读到它）--------------
        #
        # 这不是"没撤成"：请求撤的那一支确实从清单里没了（`scopes_remaining` 是证据），
        # 而文件还在是设计（别的支还没读到）。所以 `removed=False` + 单独一格
        # `consumed_scope`，让 `consumption_outcome` 读得出这是"逐支撤"而不是"撤不掉"。
        kept = [e for e in _scope_log_entries(state) if e["root_task_id"] != want]
        payload = dict(state)
        payload[SCOPES_KEY] = remaining
        payload[SCOPE_LOG_KEY] = kept
        payload["root_task_id"] = remaining[0]
        _write_stop_payload(path, payload)
        record = dict(state)
        record.update({"consumed_at": _now_iso(), "consumed_by_sid": str(sid or ""),
                       "level": str(level or "stop_file"),
                       "remove_requested": bool(remove), "removed": False,
                       "consumed_scope": want, "scopes_remaining": remaining})
        if isinstance(programs, Mapping) and programs:
            record["programs"] = dict(programs)
        _append_history(root, record)
        return record
    # ---- 先删、再记结局（B4）：`removed` 记的是"确实已删"，不是"请求删"。
    #
    # 顺序是判据的一部分：要在一行里同时给出"请求了什么"与"结局是什么"，只能先做
    # 再做复查。改前先写 `removed=bool(remove)` 再 unlink、失败还被吞掉 ⇒ 审计说谎。
    remove_requested = bool(remove)
    removed = False
    removed_at = ""
    remove_problem = ""
    if remove_requested:
        try:
            path.unlink()
        except OSError as exc:
            remove_problem = f"{type(exc).__name__}: {exc}"
        removed = not path.is_file()      # 复查盘上事实，不信"unlink 没抛异常"
        if removed:
            removed_at = _now_iso()
        elif not remove_problem:
            remove_problem = "unlink 没报错，但文件仍在盘上（被占着 / 只读）"
    record = dict(state)
    record.update({"consumed_at": _now_iso(), "consumed_by_sid": str(sid or ""),
                   "level": str(level or "stop_file"),
                   "remove_requested": remove_requested, "removed": removed})
    if removed:
        record["removed_at"] = removed_at
    elif remove_problem:
        record["remove_problem"] = remove_problem
    if isinstance(programs, Mapping) and programs:
        record["programs"] = dict(programs)
    if removed:
        # ---- B5 墓碑：删掉之后要留一条"停过"的记录 -------------------------------
        #
        # 位置在 `removed` 确认之后、写历史之前：只有真删掉才有墓碑。写失败不改变
        # "这一趟已收工"，但必须在返回值里读得出来（`tombstone_problem`）——
        # 静默失败正是 B5 要消灭的那一档。
        logged = _append_tombstone(root, record)
        record["tombstoned"] = bool(logged.get("written"))
        if logged.get("problem"):
            record["tombstone_problem"] = str(logged["problem"])
    try:
        _append_history(root, record)
    except OSError:
        pass                      # 历史写不下去也不许让"停下"这件事失效
    return record


def closed_path(root: str | Path) -> Path:
    """墓碑落在哪：`<工作区>/runs/stop-closed.jsonl`（append-only，一行一次真删除）。"""
    return Path(root) / PID_DIR_NAME / STOP_CLOSED_NAME


def _append_tombstone(root: str | Path, record: Mapping[str, Any]) -> dict[str, Any]:
    """把这一次"停过且已删"追加成一行墓碑；返回 `{written, problem, path}`（不抛）。"""
    line = {
        "closed_at": str(record.get("removed_at") or record.get("consumed_at") or _now_iso()),
        "consumed_at": str(record.get("consumed_at") or ""),
        "reason": str(record.get("reason") or DEFAULT_REASON),
        "by": str(record.get("by") or ""),
        "force": bool(record.get("force")),
        "sid": str(record.get("consumed_by_sid") or ""),
        "level": str(record.get("level") or "stop_file"),
        "path": str(record.get("path") or ""),
        "root_task_id": str(record.get("root_task_id") or ""),
        "source": "consume_stop",
    }
    try:
        path = closed_path(root)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(line, ensure_ascii=False, default=str) + "\n")
    except OSError as exc:
        return {"written": False, "problem": f"{type(exc).__name__}: {exc}",
                "path": str(closed_path(root))}
    return {"written": True, "problem": "", "path": str(path)}


def stop_closure(root: str | Path) -> dict[str, Any]:
    """这个工作区"停过没有、停完消费掉了没有"的三态读数（墓碑的唯一读口）。

    返回 `{checked, state, count, last, path, problems, why}`：

    | `state` | 含义 | 依据 |
    |---|---|---|
    | `none` | 从来没有停机记录 | 墓碑文件不在盘上 |
    | `closed` | 停过、并且已经消费（删掉）了 | 至少一行可读墓碑；`last` 给时间 / 理由 / 哪一趟 |
    | `unknown` | 墓碑读不出来 | 文件在但一行都读不出（空文件 / 坏行 / 读失败） |

    为什么 `none` 与 `unknown` 必须分开：`read_stop()` 在删除之后返回 `None`，与
    "从来没人叫停"同形；把它读成"没停过"就抹掉了"停过"这件事本身（三态纪律）。
    为什么它不问开关本身：这一格回答的是"历史"，开关在不在由 `read_stop` 回答，
    两件事各有一格，不折平。
    """
    out: dict[str, Any] = {"checked": False, "state": "unknown", "count": 0,
                           "last": {}, "path": str(closed_path(root)),
                           "problems": [], "why": ""}
    path = closed_path(root)
    if not path.is_file():
        out.update(checked=True, state="none",
                   why="墓碑文件不在盘上 ⇒ 这个工作区没有停机记录（不是「读不出来」）")
        return out
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        out.update(why=(f"墓碑读不出来（{type(exc).__name__}: {exc}）⇒ 这一格没查成，"
                        "不许当「没停过」"))
        return out
    rows: list[dict[str, Any]] = []
    bad: list[str] = []
    for line in raw.splitlines():
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
        except ValueError:
            bad.append(line[:120])
            continue
        if isinstance(obj, dict):
            rows.append(obj)
        else:
            bad.append(line[:120])
    out["problems"] = bad
    out["checked"] = True
    if not rows:
        out.update(state="unknown",
                   why=(f"`{path.name}` 在盘上但一行可读的墓碑都没有"
                        f"（坏行 {len(bad)} 条）⇒ 这一格没查成，不许当「没停过」"))
        return out
    out.update(state="closed", count=len(rows), last=dict(rows[-1]),
               why=(f"停过 {len(rows)} 次并已消费；最后一次在 "
                    f"{rows[-1].get('closed_at', '?')}，理由 "
                    f"{rows[-1].get('reason', '?')}，由 sid="
                    f"{rows[-1].get('sid') or '（无 sid）'} 用掉"))
    return out


def consumption_outcome(record: Mapping[str, Any]) -> dict[str, Any]:
    """一条消费记录里"删了没有"的三态读数（读侧的唯一判据）。

    | `state` | 含义 | 依据 |
    |---|---|---|
    | `deleted` | 请求撤、复查盘上确实没有 | `remove_requested=true` 且 `removed=true` |
    | `scope_consumed` | 只撤掉了清单里的一支，开关仍在盘上（其余支还要读） | `consumed_scope` 非空且 `scopes_remaining` 非空 |
    | `requested_not_deleted` | 请求撤、撤不掉 | `remove_requested=true` 且 `removed=false` |
    | `kept` | 没请求撤（成员只记一笔，开关留给别人） | `remove_requested=false` |
    | `unknown_legacy` | 老记录：只有 `removed`（请求值），没有 `remove_requested` | 旧实现先写请求值再删，`removed=true` 也可能是"没撤成" |
    | `unknown` | 记录读不懂（不是对象） | — |

    为什么读侧要单列最后一档：把"老记录说不准"读成"已删"就是给审计再造一次谎；
    读成"没停过"更错（它明明停过）。`scope_consumed` 同理：它既不是"已删"（文件还在），
    也不是"撤不掉"（该撤的那一支确实撤了）—— 折进任何一边都是假读数。
    """
    if not isinstance(record, Mapping):
        return {"state": "unknown", "deleted": False,
                "why": "这一条记录读不懂（不是对象）⇒ 删除结局没查成"}
    consumed_scope = str(record.get("consumed_scope") or "")
    remaining = record.get("scopes_remaining")
    if consumed_scope and isinstance(remaining, (list, tuple)) and remaining:
        return {"state": "scope_consumed", "deleted": False,
                "why": (f"只撤掉了 {consumed_scope} 这一支的作用面；开关仍在盘上"
                        f"（还剩 {'、'.join(str(x) for x in remaining)} 要读它）")}
    if "remove_requested" not in record:
        return {"state": "unknown_legacy", "deleted": False,
                "why": ("老记录只记了请求值（`removed`），没有删除结局 ⇒ 不许当「已删」"
                        "（旧实现先写请求值再删，撤不掉也会写 true）")}
    requested = bool(record.get("remove_requested"))
    removed = bool(record.get("removed"))
    if not requested:
        return {"state": "kept", "deleted": False,
                "why": "这一笔没有请求撤开关（成员只记一笔，开关留给同一棵树上的别人）"}
    if removed:
        return {"state": "deleted", "deleted": True, "why": ""}
    return {"state": "requested_not_deleted", "deleted": False,
            "why": str(record.get("remove_problem") or "撤不掉（原因没记，属于缺失读数）")}


def stop_history(root: str | Path, *, limit: int = 5) -> list[dict[str, Any]]:
    """读停机历史（最近 `limit` 条，按时间正序）。坏行如实跳过（读不出来不算"没有"）。

    每一条都带三格派生的删除读数（`deletion_state` / `deleted` / `deletion_why`，
    见 :func:`consumption_outcome`）：读侧不必自己再拿 `removed` 猜"删了没有"——
    那一格在老记录上只是请求值。派生格只加在读出来的行上，不改盘上的历史文件。
    """
    path = history_path(root)
    if not path.is_file():
        return []
    out: list[dict[str, Any]] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        if not raw.strip():
            continue
        try:
            obj = json.loads(raw)
        except ValueError:
            continue
        if isinstance(obj, dict):
            verdict = consumption_outcome(obj)
            obj["deletion_state"] = verdict["state"]
            obj["deleted"] = bool(verdict["deleted"])
            obj["deletion_why"] = str(verdict["why"])
            out.append(obj)
    return out[-int(limit):] if limit else out


def clear_stop(root: str | Path, *, explicit: str | Path | None = None) -> bool:
    """撤掉停机开关（返回"撤掉了没有"）。

    开关被消费（停一趟）时就撤走了，不需要为了续跑而显式撤。
    这条命令仍然有用：在开关生效之前撤销这次叫停（例如刚写完发现写错了）。

    真的撤掉了才通知 `set_stop_hook` 装上的监听器（action=`"cleared"`）：
    "本来就没有开关可撤"什么都没变，不该报成一次变化。
    """
    path = stop_path(root, explicit)
    if not path.is_file():
        return False
    before = read_stop(root, explicit=explicit) or {}
    path.unlink()
    _notify_stop(root, "cleared", before)
    return True


# ---------------------------------------------------------------- 子进程登记


def pid_dir(root: str | Path) -> Path:
    return Path(root) / PID_DIR_NAME


def pid_path(root: str | Path, role: str, sid: str | None = None, pid: int | None = None,
             instance: str = "", task_id: str = "") -> Path:
    """一个进程的登记文件：`runs/<role>[-<实例>]-<sid>[-<台账号>].pid`。

    K1 / SH-03（2026-11-19）：文件名多一维实例 —— 改前两个 E 实例算出来的路径逐字
    相同（实测探针 p8 ⑥），而 `register_pid` 是 `write_text` 覆盖写，于是同一个会话里
    第二个实例会把第一个的登记盖掉，「强制停止」就只找得到一个进程。
    实例标签读不到（直调 / 单实例）⇒ 文件名与改前逐字相同（默认行为不变）。

    D1（2026-12-10）：再补一维台账号。现场是两个 M 循环同角色同会话（一个是
    19:37:50 被过期计时器按同号复活的那一趟），它们算出来的路径逐字相同 ⇒
    后登记的盖掉先登记的，先收工的那一趟 `unregister_pid` 又把文件删掉，仍在跑的那趟从此没有进程登记（`agentflow stop --force` 按 `runs/*.pid` 找不到它）。
    给了 `task_id` ⇒ 文件名带上它，两趟各占各的槽；不给 ⇒ 与改前逐字相同（默认行为
    不变，老调用点不受影响）。起跑时刻仍在登记体里（`started_at`），它是
    `reconcile_dead_rows` 配平 `(task_id, 起跑时刻)` 用的那一格。
    """
    tag = str(sid or "nosid")
    label = f"{role}-{instance}" if str(instance or "").strip() else str(role)
    tid = str(task_id or "").strip()
    # 台账号是 `t-NNNNNN` 形态（`schema.ID_DIGITS` 六位）：只让"像号的"进文件名，
    # 别的字符会让路径长出一个没人预期的后缀（宁可退回改前的键，也不猜）。
    if tid and all(c.isalnum() or c in "-_" for c in tid):
        label = f"{label}-{tid}"
    return pid_dir(root) / f"{label}-{tag}.pid"


def register_pid(root: str | Path, role: str, sid: str | None = None,
                 pid: int | None = None, instance: str = "",
                 task_id: str = "") -> Path:
    """登记"这一趟起的进程"（父进程自己）。返回登记文件路径。

    `task_id` 是这一趟循环的台账号（2026-12-10 补）：进程面上那条租约要读的是
    这个 task 的步心跳（`out/steps/<task_id>.jsonl` 的 mtime）。改前这一格不记，
    于是进程面的租约只能拿"进程启动时刻"当心跳 —— 一个起跑后很快就卡住的进程在
    租约窗口内永远算"在推进"，`live_loop_reading` 的 `answer` 也就永远说"有"。
    不记 = 判不了那一档（退回启动时刻的宽限），不是"它是活的"。

    D1（2026-12-10）：这一格同时进文件名（见 `pid_path`）—— 同角色同会话的两趟
    循环各占各的槽；起跑时刻（`started_at`）在登记体里，与台账号一起构成这一趟的
    身份，`reconcile_dead_rows` 按 `(task_id, 起跑时刻)` 配平。
    """
    me = int(pid if pid is not None else os.getpid())
    path = pid_path(root, role, sid, instance=instance, task_id=task_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"pid": me, "role": str(role), "sid": str(sid or ""),
                                "instance": str(instance or ""),
                                "task_id": str(task_id or ""),
                                "started_at": _now_iso(),
                                "ppid": int(os.getppid())},
                               ensure_ascii=False, indent=2, default=str) + "\n",
                    encoding="utf-8", newline="\n")
    return path


def unregister_pid(root: str | Path, role: str, sid: str | None = None,
                   instance: str = "", task_id: str = "") -> bool:
    """注销登记（正常收工时调用；进程被杀时它自然留在盘上，`live_pids` 会把它判成死的）。

    只删自己那一条（D1，2026-12-10）：文件名已经含台账号，正常情况下路径本身
    就把它分开了；这里再核对登记体里的 `pid` 与 `task_id` 两道 —— 万一两个进程
    算出了同一个路径（老版本写的文件名 / 手工登记），也不许先收工的那个把另一个
    仍在跑的登记删掉。核对不上 ⇒ 返回 False（不是"删掉了"）。
    """
    path = pid_path(root, role, sid, instance=instance, task_id=task_id)
    if not path.is_file():
        return False
    want_pid = os.getpid()
    want_tid = str(task_id or "")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 —— 读不懂的登记不当成"自己的"（不删别人的文件）
        return False
    if not isinstance(data, dict):
        return False
    if int(data.get("pid") or 0) != int(want_pid):
        return False
    if want_tid and str(data.get("task_id") or "") != want_tid:
        return False
    path.unlink()
    return True


def alive(pid: int) -> bool:
    """这个 pid 还活着吗。

    实现按平台分两条（别换成"看起来能用"的写法）：

    - Windows：`OpenProcess(SYNCHRONIZE)` + `WaitForSingleObject(h, 0) == WAIT_TIMEOUT`。
      为什么不用 `tasklist`：沙箱里它拿不到读数（登记了自己的 pid 也判"不活着"，
      于是"还活着的进程"整个消失）；为什么不用 `os.kill(pid, 0)`：Windows 上那不是探活，
      它会 `TerminateProcess`（把被探测的进程杀掉）。
    - 其它平台：`os.kill(pid, 0)`（POSIX 的探活语义）。
    """
    pid = int(pid)
    if pid <= 0:
        return False
    if os.name == "nt":
        try:
            import ctypes

            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            k32.OpenProcess.restype = ctypes.c_void_p
            k32.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
            k32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
            k32.CloseHandle.argtypes = [ctypes.c_void_p]
            handle = k32.OpenProcess(0x00100000, 0, pid)     # SYNCHRONIZE
            if not handle:
                return False
            try:
                return k32.WaitForSingleObject(handle, 0) == 0x102   # WAIT_TIMEOUT
            finally:
                k32.CloseHandle(handle)
        except Exception:  # noqa: BLE001 —— 探不了就说"不活着"（调用方据此不杀它）
            return False
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def _registered_pids(root: str | Path) -> list[dict[str, Any]]:
    """盘上登记过的全部进程（含已经死掉的；不探活、不过滤）。"""
    out: list[dict[str, Any]] = []
    d = pid_dir(root)
    if not d.is_dir():
        return out
    for p in sorted(d.glob("*.pid")):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001 —— 读不懂的登记不算登记
            continue
        if isinstance(data, dict):
            out.append(data)
    return out


def live_pids(root: str | Path, *, role: str = "") -> list[dict[str, Any]]:
    """登记在盘上、且「真的还活着」的进程（逐条带 `pid/role/sid/started_at`）。

    文件在而进程没了 ⇒ 不返回它（那是"被杀过/退过"的残留），但也不删它 ——
    "这里死过一个进程"本身就是读数（`--force` 的收尾会把它清掉）。
    """
    out: list[dict[str, Any]] = []
    d = pid_dir(root)
    if not d.is_dir():
        return out
    for p in sorted(d.glob("*.pid")):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001 —— 读不懂的登记不当成"活进程"
            continue
        if not isinstance(data, dict):
            continue
        if role and str(data.get("role") or "") != role:
            continue
        if alive(int(data.get("pid") or 0)):
            out.append({**data, "path": str(p)})
    return out


def host_liveness(root: str | Path, *, sid: str = "") -> dict[str, Any]:
    """宿主进程还在不在：先看登记里的 pid，会话面只配平"收没收尾"。

    ## 为什么必须有这一格（2026-12-10 的真机假读数）

    `agent_run_start` / `agent_run_end` 是叙事面：它只说"这一段记录收没收尾"，
    说不出"写下这一段的那台进程还在不在"。改前 `webui.state.top_run_closed` 拿
    "这场会话里最早那一趟已收到 end"当"宿主走了"，于是任何跑过第二趟的会话，
    名下所有还没收到 end 的循环都被判成"宿主进程已退出/被叫停"。

    真机现场（`projects/my-research-2`，2026-12-10 19:50 取数）：会话里
    15:52:10 起的那趟 M 在 16:03:03 以 `final` 收尾，19:37:50 又起了一趟；
    读侧只看最早那趟 ⇒ 9 条还在飞的循环逐行标"已退出"，而登记里
    pid 21348 一直活着、`out/steps/` 下每拍都在写。那句话是假读数。

    ## 三态（`alive`）

    - `True`：登记里至少有一个宿主 pid 还活着（同一棵进程树的那个号）；
    - `False`：登记着、但全都不在了 ⇒ 这一档才允许说"已退出"；
    - `None`：没有登记 / 登记读不成 ⇒ 判不了（不是"已退出"，也不是"活着"）。

    `ppid` 只作读数带出去、不作判据：它是起这一趟的包装进程（真机现场是
    `pwsh` 5660），与循环不是一个东西 —— 它死了不代表循环死了，它活着也不代表
    循环活着。

    返回 `{"checked","alive","pids","by_role","ppid","registered","reason","sid"}`；
    `by_role` 是 `{角色: 第一个活着的 pid}`：够页面印"这一行的宿主是谁"，
    不冒充"这一行是独立进程"（同一趟 run 的角色是同一进程里的线程）。
    """
    want_sid = str(sid or "")
    out: dict[str, Any] = {"checked": True, "alive": None, "pids": [], "by_role": {},
                           "ppid": [], "registered": 0, "reason": "",
                           "sid": want_sid}
    try:
        entries = [e for e in _registered_pids(root)
                   if not want_sid or str(e.get("sid") or "") == want_sid]
    except Exception as exc:  # noqa: BLE001 —— 读不成是"没查成"，不是"已退出"
        out["checked"] = False
        out["reason"] = (f"进程登记读不成（{type(exc).__name__}: {exc}）"
                         "⇒ 宿主在不在判不了")
        return out
    out["registered"] = len(entries)
    if not entries:
        out["reason"] = ("盘上没有宿主进程登记 ⇒ 宿主在不在判不了"
                         "（不拿「没登记」当「已退出」）")
        return out
    alive_pids: list[int] = []
    by_role: dict[str, int] = {}
    for e in entries:
        pid = int(e.get("pid") or 0)
        if pid <= 0 or not alive(pid):
            continue
        alive_pids.append(pid)
        by_role.setdefault(str(e.get("role") or ""), pid)
    out["pids"] = sorted(set(alive_pids))
    out["by_role"] = by_role
    out["ppid"] = sorted({int(e.get("ppid") or 0) for e in entries} - {0})
    out["alive"] = bool(alive_pids)
    if alive_pids:
        out["reason"] = ("宿主进程 " + "、".join(f"pid {p}" for p in out["pids"])
                         + " 还活着")
    else:
        dead = sorted({int(e.get("pid") or 0) for e in entries} - {0})
        out["reason"] = ("登记的宿主进程都不在了（pid "
                         + "、".join(str(p) for p in dead) + "）⇒ 已退出")
    return out


def kill_tree(pid: int, *, timeout: float = 60) -> dict[str, Any]:
    """「直接杀掉」这个进程及其子孙（`taskkill /T /F` / `kill -9`）。

    返回值如实给出用了哪条路与命令输出 —— "杀没杀掉"必须能复核，
    不许写成"应该杀掉了"。`/T` 是关键：只杀父进程会留下子进程继续跑。

    受限环境里 `taskkill` 可能被拒（沙箱里 `ERROR: Access denied`，rc=1）
    ⇒ 返回值里 `killed=False` + 原样理由，「由调用方补刀」（`Popen.kill()`），
    而不是在这里假装杀掉了。
    """
    pid = int(pid)
    if os.name == "nt":
        cmd = ["taskkill", "/PID", str(pid), "/T", "/F"]
    else:
        cmd = ["kill", "-9", str(pid)]
    try:
        from . import clock as _CLK

        # 起程序（这一处是 taskkill）就登记一条程序计时器。
        with _CLK.program_span(program=cmd[0], argv=cmd,
                               workspace=(_CLK.current_workspace() or None),
                               where="stopctl.kill_tree",
                               purpose=f"杀掉进程树 {pid}（等它回话）") as prog:
            done = subprocess.run(cmd, capture_output=True, text=True,
                                  timeout=max(1.0, float(timeout)))
            prog.finish(outcome="exited", exit_code=int(getattr(done, "returncode", 0) or 0))
    except (OSError, subprocess.SubprocessError) as exc:
        return {"pid": pid, "killed": False, "via": cmd[0],
                "detail": f"{type(exc).__name__}: {exc}"}
    return {"pid": pid, "killed": done.returncode == 0, "via": cmd[0],
            "detail": (done.stdout or done.stderr or "").strip()[:300]}


def _kill_via_job(pid: int) -> dict[str, Any]:
    """把这条登记进程放进一个临时作业对象、宽限一小会儿、然后收掉整棵树。

    为什么能对"已经跑起来的进程"用：作业对象允许事后 `AssignProcessToJobObject`
    （只要它还没在别的作业里）。于是 `agentflow stop --force` 不必知道进程是怎么起的
    —— 它只需要 pid，剩下交给 OS。

    返回与 `kill_tree` 同形的读数（`killed`/`via`/`detail`）；用不了作业对象时
    `killed=False` + `via=""`（调用方照旧退回 `taskkill`）。
    """
    from . import jobobject as JB

    if not JB.available():
        return {"pid": int(pid), "killed": False, "via": "",
                "detail": f"作业对象用不了：{JB.unavailable_reason()}"}
    try:
        job = JB.create_job(f"agentflow-stop-{int(pid)}")
    except JB.JobObjectUnavailable as exc:
        return {"pid": int(pid), "killed": False, "via": "", "detail": str(exc)}
    try:
        # 作业归属不向前追溯：只 assign 根，不会把它已经生出来的
        # 子进程带进来 ⇒ 必须把现有后代逐个也放进去（新生的才自动继承）。
        placed = JB.assign_tree(job, int(pid))
        if not placed.get("assigned"):
            return {"pid": int(pid), "killed": False, "via": "job",
                    "detail": "AssignProcessToJobObject 失败（可能它已在别的作业里）"}
        got = JB.grace_then_kill(job, grace_sec=1.5, poll_sec=0.2)
        return {"pid": int(pid), "killed": bool(got.get("killed")) or not alive(int(pid)),
                "via": "job",
                "detail": (f"作业对象：{got.get('note')}；放进作业的 {placed['assigned']}"
                           + (f"（没放进去的 {placed['failed']}）" if placed.get("failed") else "")
                           + f"；宽限结束时还挂着 {got.get('stragglers')}；"
                             f"收尾后 left={got.get('left')}")}
    finally:
        try:
            JB.close(job)
        except Exception:  # noqa: BLE001 —— 关句柄失败不该带走调用方
            pass


def kill_registered(root: str | Path, *, role: str = "",
                    exclude_pid: int | None = None, prefer_job: bool = True,
                    task_ids: Iterable[str] | None = None) -> dict[str, Any]:
    """把登记在盘上、还活着的进程「连子孙一起」杀掉，并清掉登记文件。

    `exclude_pid`：M 在「自己这一趟里」调强制停止时要把自己排除掉 ——
    杀掉自己的进程树会让这次工具调用永远回不去（返回值、台账、续跑简报全丢）。
    调用方（M 自己）随后由步循环的停机判据收工（停机开关里 `force=true` ⇒
    `stop_reason="force_stop"`）；「外部」的 `agentflow stop --force` 不给 `exclude_pid`，
    于是连父进程一起杀 —— 那正是"直接杀掉"的语义。

    `prefer_job=True`（缺省）时优先走作业对象：受限环境里
    `taskkill /T /F` 会被拒（`Access denied`），而"把进程放进作业对象再关句柄"
    由 OS 收掉整棵传递树 —— 不依赖那条命令能不能成功。作业对象这条路不通时照旧
    退回 `taskkill`（并在结果里记 `via`），所以这条退路只增不减。

    `task_ids` 是子树强停的作用面：给了就只杀登记体 `task_id` 落在集合里的；
    没有 `task_id` 的旧登记（无主）不杀、列入 `out_of_scope`。缺省 `None` =
    全工作区，老行为逐字不变。
    """
    scope = None if task_ids is None else {str(t) for t in task_ids if str(t)}
    victims: list[dict[str, Any]] = []
    out_of_scope: list[dict[str, Any]] = []
    for v in live_pids(root, role=role):
        if scope is not None and str(v.get("task_id") or "") not in scope:
            out_of_scope.append({"pid": int(v.get("pid") or 0),
                                 "role": str(v.get("role") or ""),
                                 "sid": str(v.get("sid") or ""),
                                 "task_id": str(v.get("task_id") or "")})
            continue
        if exclude_pid is not None and int(v["pid"]) == int(exclude_pid):
            continue
        victims.append(v)
    results = []
    kept: list[int] = []
    for v in victims:
        pid = int(v["pid"])
        # 自己的 pid 不走作业对象那一路：
        # 把自己放进作业再关句柄，会把调用者连同它的返回值、台账、续跑简报一起收掉
        # —— 而"要不要把自己排除"本来就是调用方的显式决定（`exclude_pid`）。
        # 于是 pid == 本进程时只用 `taskkill` 那条退路（成败照实报，登记该留就留）。
        use_job = prefer_job and pid != os.getpid()
        got = _kill_via_job(pid) if use_job else {"pid": pid, "killed": False, "via": ""}
        if not bool(got.get("killed")):
            fallback = kill_tree(pid)
            if got.get("via"):
                # 作业对象那条路没成：把两条路的结果都留下（"为什么没杀掉"要能复核）
                fallback = dict(fallback)
                fallback["job_attempt"] = got
                fallback["via"] = str(fallback.get("via") or "")
            got = fallback
        results.append(got)
        # 只有"确实杀掉了"或"它本来就死了"才注销登记。
        #
        # 受限环境里 `taskkill /T /F` 会被拒（`ERROR: Access denied`，
        # `os.kill(SIGTERM)` 同样 `WinError 5`）。照删登记 ⇒ `agentflow stop --status`
        # 随后报"登记着的活进程：0 个"，而那个进程还活着 —— 一个把"没杀成"
        # 折叠成"没有活进程"的假绿
        # （三态纪律里最忌的那一类）。杀不成就把登记留着：status 会照实报它在册。
        if bool(got.get("killed")) or not alive(pid):
            try:
                Path(str(v["path"])).unlink()
            except OSError:
                pass      # 登记文件删不掉不影响"进程已死"这个事实：live_pids 会滤掉死 pid
        else:
            kept.append(pid)
    failed = [r for r in results if not bool(r.get("killed"))]
    return {"requested": [int(v["pid"]) for v in victims], "results": results,
            "killed": sum(1 for r in results if r["killed"]),
            "kept": kept, "failed": failed,
            "excluded": int(exclude_pid) if exclude_pid is not None else None,
            "out_of_scope": out_of_scope,
            "out_of_scope_count": len(out_of_scope)}


# ---------------------------------------------------------------- 停机与程序（G4）
#
# 业主口径：「停机开关也要能杀程序（优雅停是提醒，强停是强杀）」。
#
# 背景：代理起的"研究程序"（`clock.start_program` 的 `kind="program"` 行）与登记在
# `runs/*.pid` 里的代理进程是两份账；停机开关若只让代理收工，那些程序会继续跑、
# 把 CPU 打满。
#
# 两档语义刻意不合并（合并之后"提醒了它、它没理"与"我把它砍了"在读数上长得一样）：
#
# | 档 | 对程序做什么 | 收口 |
# |---|---|---|
# | 优雅停 `force=False` | 每条先 `terminate`（`clock._terminate_pid`：POSIX 是真 SIGTERM；Windows 上没有可发给 console 子进程的请停信号），再给一个共享的宽限窗口 | 窗口过了还在跑的只点名，一根手指都不动 |
# | 强停 `force=True` | 每条立刻收掉（`clock._force_kill_pid`：作业对象一次收整棵树） | `finish_program(outcome="killed")` + 推一次等它的人 |
#
# 两档共用同一条三态纪律：程序读数没查成（`conductor.programs_reading` 的
# `checked=False`）⇒ 读数里逐字写"没查成"，绝不许折成"没有在跑的程序"。

#: 优雅停给程序的宽限（秒）。
#:
#: 为什么是 5 秒，不是 0、也不是 30：
#:
#: - 0 秒等于"优雅停一上来就强杀"——那会把跑了一半的实验结果文件丢掉（业主对优雅停的
#:   定义就是"提醒，不是砍"）；
#: - 30 秒会让"按下停机"这一步本身比大多数程序的一步还长，而业主按停机的那一刻要的是
#:   "停"；
#: - 5 秒是这些"研究程序"把一行结果刷盘、把半个产物收成完整文件的量级：E 的实验脚本
#:   每 0.2 秒看一次停机开关（见本模块顶上的 docstring 第 ③ 条），其它程序要靠这一档
#:   自己收尾也只是几秒的事。过了 5 秒还在跑的就是"不理会的"，它的名字会进读数。
#:
#: 为什么是常量而不是每次调用的参数：宽限是"这一刀的手感"，不是每一次都该重新商量的
#: 口径；多一个参数就多一种把宽限写 0 的调用，而读数上"优雅"与"直接砍"长得一样。
STOP_PROGRAM_GRACE_SEC: float = 5.0

#: 宽限窗口里的轮询间隔（每一拍都走 `clock.await_io`，进主时钟的等待账）。
STOP_PROGRAM_POLL_SEC: float = 0.2

#: 强停之后最多再等它从进程表上消失多久；等不到就如实报"还在跑"。
STOP_PROGRAM_WAIT_SEC: float = 5.0

# `stop_programs` 逐条程序的处理档（一档都不许折平；`_program_stop_notice` 逐档翻成人话）：
#
# - `killed`：强停把它收掉了（账上 pending 的那一行按 `outcome="killed"` 收口）；
# - `killed_orphan`：强停收掉了进程，但账上那一行早就收口了（收口之后进程还在跑的那一类
#   —— 昨晚 15 个野进程大半是这一档），行一个字都不改；
# - `still_running`：优雅停的宽限窗口过了它还在跑（只点名，不杀）；
# - `exited_in_grace`：优雅停的宽限窗口里它不在了（自己走的，或看见开关之后收尾的）；
# - `already_exited`：查的时候它就不在了 / 账上早已收口（幂等那一档：查过了，不是又杀成一次）；
# - `no_pid`：账上说在跑，但没有 pid（`attach_program_pid` 没补上）⇒ 没有可停的对象，点名；
# - `failed`：动了手，窗口过了仍然在（杀不动）。


def _program_knife(pid: int, *, force: bool) -> dict[str, Any]:
    """停一条程序的"刀"：`force=True` 是真杀，否则只请它自己停。

    为什么单独一层（这一层是反真空判据的落点）：判据要把"动手"这一步打桩掉，用来证明
    "程序真的没了"这个结论是这一步换来的，而不是别处顺手做的。打桩在这里即打掉全部
    动手路径。

    两条路都是 G1 已经落地的助手，本模块不另写一份：
    `clock._force_kill_pid`（Windows 上作业对象一次收整棵树；POSIX 是 SIGKILL）与
    `clock._terminate_pid`（POSIX 是真 SIGTERM；Windows 上如实说"没有可发的请停信号"
    —— 那一档的"优雅"由宽限窗口承担）。

    助手不在（改了名/还没落地）时：强停退回本模块既有的两条（`_kill_via_job` →
    `kill_tree`），优雅停如实报"这一刀没发出去"—— 绝不假装发过。
    """
    try:
        pid_int = int(pid)
    except (TypeError, ValueError):
        return {"killed": False, "sent": False, "via": "", "why": f"pid 不是整数：{pid!r}"}
    from . import clock as _CLK

    fn = getattr(_CLK, "_force_kill_pid" if force else "_terminate_pid", None)
    if callable(fn):
        try:
            got = dict(fn(pid_int) or {})
        except Exception as exc:  # noqa: BLE001 - 杀不成要如实报，不许假装
            return {"killed": False, "sent": False, "via": "",
                    "why": f"{type(exc).__name__}: {exc}"}
        got.setdefault("via", "")
        got.setdefault("why", "")
        if force:
            got.setdefault("killed", False)
            got["sent"] = False
        else:
            got.setdefault("sent", False)
        return got
    if force:
        got = _kill_via_job(pid_int)
        if not bool(got.get("killed")):
            fallback = dict(kill_tree(pid_int))
            if got.get("via"):
                fallback["job_attempt"] = got
            got = fallback
        return {"killed": bool(got.get("killed")), "sent": False,
                "via": str(got.get("via") or ""),
                "why": str(got.get("detail") or got.get("why") or ""),
                "fallback": True}
    return {"killed": False, "sent": False, "via": "",
            "why": ("clock._terminate_pid 不在（G1 的助手改了名/没落地）⇒ 这一刀没发出去："
                    "优雅停只剩宽限窗口这一档（先等它自己退）")}


def _wait_gone_many(pids: "list[int]", seconds: float, *, purpose: str) -> float:
    """等这一批 pid 全部从进程表上消失（一个共享的窗口），返回实际等了多久。

    为什么是一个共享窗口而不是"一个 pid 一个窗口"：15 个程序各等 5 秒就是 75 秒 ——
    那让"停机"这一步本身变成了一个新的卡顿。宽限是对这一批说的，不是逐条排队。

    每一拍都走 `clock.await_io`（主时钟的等待账是"所有等一会儿"的唯一入口，也是
    `raw_wait_census` 的判据）；等待账写不进去时也不许让"等"这件事失效，所以照旧
    轮询到窗口结束 —— 只是那一拍的时长没人记账。
    """
    from . import clock as _CLK

    todo = [int(p) for p in pids if int(p or 0) > 0]
    limit = max(0.0, float(seconds))
    step = max(0.01, float(STOP_PROGRAM_POLL_SEC))
    started = time.monotonic()
    while todo:
        todo = [p for p in todo if alive(p)]
        if not todo:
            break
        left = limit - (time.monotonic() - started)
        if left <= 0:
            break
        try:
            _CLK.await_io(min(step, left), purpose, kind="stop_program",
                          where="stopctl._wait_gone_many")
        except Exception:  # noqa: BLE001 - 等待账不是判据，但它也不许变成裸睡
            break
    return max(0.0, time.monotonic() - started)


def _programs_of(root: str | Path, *, task_ids: "set[str] | None" = None) -> dict[str, Any]:
    """这一棵树（或某一支）名下"现在有谁在跑"的读数 —— 复用 `conductor.programs_reading`。

    为什么不在这里现读 `clock.programs()`：那一份读数已经分好了三档，而停机要动的恰好是
    第三档 —— `orphans.finished_but_alive`（账上早已收口、进程还在跑）。昨晚那 15 个野
    进程大半落在这一格里（宿主退了、账上收口了、进程还活着），只读 `state=="pending"`
    会一个都看不见，然后停机报"没有在跑的程序"。

    三态照旧：读不成 ⇒ `checked=False` + `reason`（不是"没有程序在跑"）。
    """
    try:
        from . import conductor as _COND
    except Exception as exc:  # noqa: BLE001 - 模块都导不进来 ⇒ 判不了
        return {"checked": False, "reason": f"程序读数没查成（conductor 没导进来：{type(exc).__name__}）"}
    try:
        return dict(_COND.programs_reading(root, task_ids=task_ids) or {})
    except Exception as exc:  # noqa: BLE001 - 读不成是"没查成"
        return {"checked": False, "reason": f"程序读数没查成：{type(exc).__name__}: {exc}"}


def _program_name(row: Mapping[str, Any]) -> str:
    """点名用的一格：`python(pid 1234)`（程序名读不到就写"程序名没读到"，不编一个）。"""
    program = str(row.get("program") or "").strip() or "（程序名没读到）"
    pid = row.get("pid")
    try:
        return f"{program}(pid {int(pid)})"
    except (TypeError, ValueError):
        return f"{program}(pid 没读到)"


def stop_programs(root: str | Path, *, force: bool, grace_sec: float = STOP_PROGRAM_GRACE_SEC,
                  wait_sec: float = STOP_PROGRAM_WAIT_SEC,
                  task_ids: "set[str] | None" = None, why: str = "",
                  exclude_pid: int | None = None) -> dict[str, Any]:
    """停机对程序的那一半：优雅停提醒 + 宽限，强停立刻杀。

    ## 两档语义（不许混）

    - `force=False`（优雅停）：每条在跑的程序先 `terminate` 一次，然后给一个共享的宽限
      窗口 `grace_sec`（缺省 `STOP_PROGRAM_GRACE_SEC`）；窗口过了还在跑的，如实点名
      "宽限内没退出"，一根手指都不动 —— 强杀只在强停那一档发生。
    - `force=True`（强停）：每条立刻收掉（含子进程/整棵传递树），然后按
      `outcome="killed"` 收口（走既有的 `finish_program`）、推一次等它的人；读数逐项
      点名"强停杀了 N 个程序：<程序>(pid)"。

    ## 作用面（与开关同宽）

    - `task_ids=None`：全工作区（整棵树）—— 包括账上没有归属的那些（恰恰是"野"的那一批）；
    - `task_ids={...}`：只动落在这一支台账号里的（子树开关）。无主程序（没有台账号、
      因此不属于任何一支）不杀，但逐项报在 `programs` / `notice` 里，并给出
      "要清野走全工作区停机"的出口；空集 = 空子树（不杀任何）。

    ## 三态

    程序读数没查成（`conductor.programs_reading` 的 `checked=False`）⇒ 返回
    `checked=False` 与一句"程序状态没查成"，不许折成"没有在跑的程序"。

    ## 幂等（同一趟里投两次）

    已经收口/已经不在的每一条都报 `already_exited`（不是"又杀成一次"），不抛异常。

    ## 不碰自己

    `exclude_pid`（缺省是本进程）的那一条一律不动：停机不该把"读开关的这一个"杀掉，
    否则这一趟的读数与审计全丢。

    返回的读数（`programs` 逐条、`killed` / `still_running` / `already_exited` 是条数、
    `notice` 是那句进 `run.notes` 与人话读数的话）。
    """
    want_force = bool(force)
    grace = max(0.0, float(grace_sec))
    wait = max(0.0, float(wait_sec))
    me = int(os.getpid()) if exclude_pid is None else int(exclude_pid)
    scoped = task_ids is not None
    scope_set = {str(t) for t in task_ids if str(t)} if scoped else None
    out: dict[str, Any] = {
        "checked": False, "force": want_force, "grace_sec": round(grace, 3),
        "wait_sec": round(wait, 3), "scope": sorted(task_ids) if task_ids else [],
        "scoped": scoped, "out_of_scope": 0,
        "programs": [], "count": 0, "running": 0, "killed": 0, "still_running": 0,
        "already_exited": 0, "no_pid": 0, "failed": 0, "skipped": 0,
        "waited_sec": 0.0, "left": [], "notice": "", "reason": "",
    }
    read = _programs_of(root, task_ids=task_ids)
    if not read.get("checked"):
        out["reason"] = str(read.get("reason") or "程序计时器没读成")
        out["notice"] = (f"停机（{'强停' if want_force else '优雅停'}）：程序状态没查成"
                         f"（{out['reason']}）⇒ 这一格没查成，别把它读成「没人在跑」")
        return out
    out["checked"] = True
    rows: list[dict[str, Any]] = []
    skipped_unowned: list[dict[str, Any]] = []
    seen: set[str] = set()
    for bucket in (("running",) if scoped else ("running", "unowned")):
        for raw in (read.get(bucket) or ()):
            if not isinstance(raw, Mapping):
                continue
            row = dict(raw)
            key = str(row.get("timer_id") or "") or f"pid:{row.get('pid')}"
            if key in seen:
                continue
            seen.add(key)
            rows.append(row)
    if scoped:
        for raw in (read.get("unowned") or ()):
            if not isinstance(raw, Mapping):
                continue
            row = dict(raw)
            key = str(row.get("timer_id") or "") or f"pid:{row.get('pid')}"
            if key in seen:
                continue
            seen.add(key)
            skipped_unowned.append(row)
    out["running"] = len(rows)
    out["out_of_scope"] = len(skipped_unowned)
    entries: list[dict[str, Any]] = []
    # 幂等那一档（同一趟里投第二次 force）：账上早已按 killed 收口、进程也早就不在的那些
    # 逐条报 `already_exited` —— "查过了、不是又杀成一次"。只挑 `outcome="killed"` 那一族，
    # 不把工作区里历史上一堆正常跑完的程序都翻出来点名。
    for raw in (read.get("rows") or ()):
        if not isinstance(raw, Mapping):
            continue
        row = dict(raw)
        if str(row.get("state") or "") == "pending" or bool(row.get("alive")):
            continue
        if str(row.get("outcome") or "") != "killed":
            continue
        if scope_set is not None and str(row.get("owner") or row.get("task_id") or "") not in scope_set:
            continue
        key = str(row.get("timer_id") or "")
        if key in seen:
            continue
        seen.add(key)
        entries.append({
            "timer_id": key, "program": str(row.get("program") or ""),
            "pid": row.get("pid"), "state": str(row.get("state") or ""),
            "task_id": str(row.get("task_id") or ""), "status": "already_exited",
            "note": (f"账上早已按 killed 收口（state={row.get('state')}）而进程也不在了 —— "
                     "查过了、不是又杀成一次（幂等）"),
            "knife": {},
        })
    out["already_exited"] = len(entries)
    for row in skipped_unowned:
        entries.append({
            "timer_id": str(row.get("timer_id") or ""),
            "program": str(row.get("program") or ""),
            "pid": row.get("pid"), "state": str(row.get("state") or ""),
            "task_id": str(row.get("task_id") or ""), "status": "out_of_scope",
            "note": ("无主程序（没有台账号）⇒ 不属于这一支作用面；这一停不动它"
                     "（要清野请走全工作区停机）"),
            "knife": {},
        })
    victims: list[dict[str, Any]] = []
    for row in rows:
        tid = str(row.get("timer_id") or "")
        pid: int | None = None
        try:
            raw_pid = row.get("pid")
            pid = int(raw_pid) if raw_pid is not None else None
        except (TypeError, ValueError):
            pid = None
        state = str(row.get("state") or "")
        entry: dict[str, Any] = {
            "timer_id": tid, "program": str(row.get("program") or ""), "pid": pid,
            "state": state, "task_id": str(row.get("task_id") or ""),
            "status": "", "note": "", "knife": {},
        }
        entries.append(entry)
        if pid is None or pid <= 0:
            entry["status"] = "no_pid"
            entry["note"] = ("账上说它在跑，但没有 pid（attach_program_pid 没补上）"
                             "⇒ 没有可停的对象；它还在不在看 clock.program_list")
            continue
        if pid == me:
            entry["status"] = "already_exited"
            entry["note"] = "这一条的 pid 就是读开关的这一个进程 ⇒ 不动（停机不许把自己杀掉）"
            out["skipped"] += 1
            continue
        if not bool(row.get("alive")):
            entry["status"] = "already_exited"
            entry["note"] = (f"pid {pid} 已经不在进程表上了 —— 查过了、它自己走掉的；"
                             f"账上那一行 state={state or '没记'}")
            continue
        victims.append({"entry": entry, "pid": pid, "state": state, "row": row})
    if not victims:
        out["programs"] = entries
        out["already_exited"] = sum(1 for e in entries if e["status"] == "already_exited")
        out["no_pid"] = sum(1 for e in entries if e["status"] == "no_pid")
        out["out_of_scope"] = sum(1 for e in entries if e["status"] == "out_of_scope")
        skipped_note = _out_of_scope_note(entries)
        out["notice"] = (f"停机（{'强停' if want_force else '优雅停'}）："
                         + ("这一支名下没有在跑的有主程序" if skipped_note
                            else "这一次名下没有在跑的程序"))
        if skipped_note:
            out["notice"] += "；" + skipped_note
        done = [e for e in entries
                if e["status"] == "already_exited" and str(e.get("state") or "") != "pending"]
        if done:
            out["notice"] += (f"；账面各有 {len(done)} 条早已收口、进程也不在："
                              + "、".join(_program_name(e) for e in done)
                              + "（already_exited：查过了，不是又杀成一次）")
        nopid = [e for e in entries if e["status"] == "no_pid"]
        if nopid:
            out["notice"] += (f"；另有 {len(nopid)} 条账上没有 pid，停不了："
                              + "、".join(_program_name(e) for e in nopid))
        return out
    waited = 0.0
    if want_force:
        for v in victims:
            entry = v["entry"]
            knife = _program_knife(v["pid"], force=True)
            entry["knife"] = knife
            gone_waited = _wait_gone_many([v["pid"]], wait,
                                          purpose="停机强停：等这一条从进程表上消失")
            waited = max(waited, gone_waited)
            if alive(v["pid"]):
                entry["status"] = "failed"
                entry["note"] = (f"强停没能把它收掉（pid {v['pid']} 还在；"
                                 f"走了 {knife.get('via') or '没走成'}："
                                 f"{knife.get('why') or '原因没有读数'}）")
                continue
            entry["status"] = "killed" if v["state"] == "pending" else "killed_orphan"
            bits = [f"强停杀掉的（{why or '停机开关'}）"]
            if knife.get("via"):
                bits.append(f"走了 {knife['via']}")
            if v["state"] == "pending":
                try:
                    closed, how, wake = _finish_killed(root, str(entry["timer_id"]),
                                                       note="；".join(bits))
                    entry["finished"] = how
                    entry["exit_code"] = getattr(closed, "exit_code", None)
                    entry["woken"] = int(wake.get("woken") or 0)
                    entry["watching"] = int(wake.get("watching") or 0)
                except Exception as exc:  # noqa: BLE001 - 收口失败要如实报，不许丢
                    entry["finished"] = f"{type(exc).__name__}: {exc}"
                entry["note"] = "；".join(bits)
            else:
                entry["note"] = (f"账上早已收口（state={v['state']}）而进程还在 ⇒ "
                                 "强停收掉了进程，那一行一个字都没改")
    else:
        open_pids: list[int] = []
        for v in victims:
            knife = _program_knife(v["pid"], force=False)
            v["entry"]["knife"] = knife
            v["entry"]["note"] = (f"已经请它自己收尾（{knife.get('via')}）"
                                  if knife.get("sent")
                                  else f"这一拍没有可发的请停信号（{knife.get('why') or '没读数'}）")
            open_pids.append(v["pid"])
        waited = _wait_gone_many(open_pids, grace, purpose="优雅停：宽限窗口里等程序自己收尾")
        for v in victims:
            entry = v["entry"]
            if alive(v["pid"]):
                entry["status"] = "still_running"
                entry["note"] = (f"宽限内没退出（等了 {round(waited, 1)} 秒 / 窗口 "
                                 f"{grace:g} 秒）—— 优雅停不杀它，要杀请走强停")
            else:
                entry["status"] = "exited_in_grace"
                entry["note"] = (f"宽限窗口里它不在了（{round(waited, 1)} 秒）—— "
                                 "优雅停只提醒、不杀；这一行由等它的那一趟按自己的结局收口")
    out["waited_sec"] = round(waited, 3)
    out["programs"] = entries
    # 五档条数与 `left` 的收尾读数走一趟：改前是 5 次 `sum(1 for e in entries if
    # e["status"] == …)` + 1 次列表推导（同一张 entries 扫 6 遍，每遍逐条取 status）。
    # 判据与取值逐字未变：`killed` 仍把 `killed_orphan` 并进来，`left` 仍按 entries
    # 原序取 `int(pid)`（且只取 status 属于 still_running/failed 且有 pid 的那些）。
    tally: dict[str, int] = {}
    left: list[int] = []
    for e in entries:
        status = e["status"]
        tally[status] = tally.get(status, 0) + 1
        if status in ("still_running", "failed") and e.get("pid"):
            left.append(int(e["pid"]))
    out["killed"] = tally.get("killed", 0) + tally.get("killed_orphan", 0)
    out["still_running"] = tally.get("still_running", 0)
    out["already_exited"] = tally.get("already_exited", 0)
    out["no_pid"] = tally.get("no_pid", 0)
    out["failed"] = tally.get("failed", 0)
    out["out_of_scope"] = tally.get("out_of_scope", 0)
    out["left"] = left
    out["notice"] = _program_stop_notice(out)
    return out


def _finish_killed(root: str | Path, timer_id: str, *,
                   note: str) -> "tuple[Any, str, dict[str, Any]]":
    """按 `outcome="killed"` 收口一条程序计时器，并推一次等它的人（G1 的既有路）。

    两条都是 `clock` 的既有实现：收口走 `finish_program`（结局/耗时/退出码/到点那句话），
    叫醒走 `_wake_waiters`（它内部推 `fire_due`，落 mailbox 项 + 唤醒标记）。
    `_wake_waiters` 不在（改过名）时只收口 —— 读数里那两格就报 0，不假装叫醒过。
    """
    from . import clock as _CLK

    closed, how = _CLK.finish_program(root, str(timer_id), outcome="killed", note=note)
    wake: dict[str, Any] = {"checked": False, "watching": 0, "woken": 0,
                            "reason": "clock._wake_waiters 不在 ⇒ 只收口、没推"}
    fn = getattr(_CLK, "_wake_waiters", None)
    if callable(fn):
        try:
            wake = dict(fn(root, str(timer_id)) or {})
        except Exception as exc:  # noqa: BLE001 - 叫醒失败不许把"已收口"这件事带走
            wake = {"checked": False, "watching": 0, "woken": 0,
                    "reason": f"叫醒等它的人时出错（{type(exc).__name__}: {exc}）"}
    return closed, how, wake


def _out_of_scope_note(entries: "list[Mapping[str, Any]]") -> str:
    """子树停机里"无主、不在本支作用面、未动"的那一句（没有就空串）。"""
    skipped = [e for e in entries
               if isinstance(e, Mapping) and str(e.get("status") or "") == "out_of_scope"]
    if not skipped:
        return ""
    return (f"另有 {len(skipped)} 个无主程序不在这一支作用面内，未动："
            + "、".join(_program_name(e) for e in skipped)
            + "（要清野请走全工作区停机）")


def _program_stop_notice(out: Mapping[str, Any]) -> str:
    """把一次停机对程序的处置拼成一句人话（进 `run.notes` 与停机审计的 `programs` 读数）。

    逐字要点（判据按这几句认）：强停点名"强停杀了 N 个程序：<程序>(pid)"；优雅停
    点名"宽限内没退出"且明说"没杀它们"；没查成就写"没查成"。
    """
    entries = [e for e in (out.get("programs") or ()) if isinstance(e, Mapping)]
    lead = "强停" if out.get("force") else "优雅停"
    killed = [e for e in entries if e.get("status") == "killed"]
    orphans = [e for e in entries if e.get("status") == "killed_orphan"]
    still = [e for e in entries if e.get("status") == "still_running"]
    gone = [e for e in entries if e.get("status") == "exited_in_grace"]
    failed = [e for e in entries if e.get("status") == "failed"]
    bits: list[str] = []
    if killed:
        bits.append(f"强停杀了 {len(killed)} 个程序：" + "、".join(_program_name(e) for e in killed))
    if orphans:
        bits.append(f"强停还收掉了 {len(orphans)} 个（账上早已收口、进程还在）："
                    + "、".join(_program_name(e) for e in orphans))
    if still:
        bits.append(f"{len(still)} 个程序在 {float(out.get('grace_sec') or 0):g} 秒宽限内没退出："
                    + "、".join(_program_name(e) for e in still)
                    + " —— 没杀它们（要杀请用强停）")
    if gone:
        bits.append(f"{len(gone)} 个程序在宽限内自己退出了："
                    + "、".join(_program_name(e) for e in gone))
    if failed:
        bits.append(f"强停没能收掉 {len(failed)} 个："
                    + "、".join(_program_name(e) for e in failed) + "（读数里给了原话）")
    skipped_note = _out_of_scope_note(entries)
    if skipped_note:
        bits.append(skipped_note)
    if not bits:
        return f"停机（{lead}）：这一次名下没有在跑的程序"
    return f"停机（{lead}）：" + "；".join(bits)


# ---------------------------------------------------------------- 内部


def running_loops(root: str | Path) -> dict[str, Any]:
    """现在有没有在跑的循环（`--status` 要显式回答它）。

    判据两路取并集，缺一路都会把"没人消费的开关"读成"没事"：

    1. 会话面：某段会话里某角色最后一条 `agent_run_start` 之后没有该角色对应的
       `agent_run_end` ⇒ 那一趟还在跑（按角色报出来）。会话是叙事面，
       强杀不留 `agent_run_end`，所以它单独用会漏；
    2. 进程面：`live_pids` 里登记着且真的活着的进程 ⇒ 也报出来。
       进程面单独用会漏"登记没写/被清理"的情况。

    ## 两处必须避开的假阳性

    - 按角色配平，而不是整个会话取最后一条 `agent_run_start`：一个会话里可以
      先后跑过多个角色（主控派活、被召唤者各跑一趟）。只看"最后一条 start"，
      于是 `M 起 → C 起 → M 收` 这种会话被判成"没人在跑"（最后一条 start 是 C，
      而 M 的 end 在它之后）—— 真正在跑的 C 被静默吞掉。反过来，
      `C 起 → C 收 → D 起 → D 收` 也会因为"最后一条 start 之后有任意 end"被判成没在跑。
    - 排除被拒的续跑：`--resume` 的四条拒绝路径各写一条 `agent_run_start`
      （带 `resume_refused`），它一步都没跑（`_note_resume_refusal` 的判据就是
      "没有后续的 `agent_step`"）。把它算成"在跑"会让 `--status` 天天说谎，
      而"循环还活着吗"这个读数正是用户叫停时唯一能据以判断的东西。

    返回 `{"running": [{"role","sid","since"}], "live": [...], "answer": "有"/"没有"}`。
    """
    running: list[dict[str, Any]] = []
    stale: list[str] = []
    stale_rows: list[dict[str, Any]] = []
    # 会话面与进程面对齐。子循环跑在父进程里（线程），它们没有各自的
    # pid 登记 ⇒ 只能按会话对齐：这个 sid 登记过的进程全都不在了 ⇒ 它名下"没关
    # 的行"是死读数；只要还有一个活着、或者压根没登记 ⇒ 仍按在飞读（fail-closed）。
    dead_sids: set[str] = set()
    seen_sids: set[str] = set()
    try:
        # 一趟收齐两件事：哪些 sid 名下至少有一个登记还活着、哪些 sid 的登记全都死了。
        # 改前这里读了两轮盘：第一轮逐条判活，第二轮又对每一个 sid 重新
        # `_registered_pids(root)`（每次都把 `*.pid` 全部读出来再解析一遍）去问
        # "这个 sid 还有活的吗"—— O(sid 数) 次整目录重读 + 重复的探活。
        # "某个 sid 还有活着的登记 ⇒ 它不是死 sid" 这条判据逐字未变。
        alive_sids: set[str] = set()
        for entry in _registered_pids(root):
            sid_of = str(entry.get("sid") or "")
            if not sid_of:
                continue
            seen_sids.add(sid_of)
            if alive(int(entry.get("pid") or 0)):
                alive_sids.add(sid_of)
                continue
            dead_sids.add(sid_of)
        dead_sids -= alive_sids
    except Exception:  # noqa: BLE001 —— 登记读不成就是"没查到"（不算已死）
        dead_sids = set()
    from . import sessions as _SESS

    for info in _SESS.list_sessions(root):
        sid = str(info.get("sid") or "")
        events, problems = _SESS.read_session(root, sid)
        if problems:
            # 读不出来的会话 ⇒ 这一路判不了，如实说（"没查成"不许读成"没在跑"）
            stale.append(sid)
            continue
        # 按台账号配平：同一角色可以同时有好几趟在飞，而"该角色最后一条 start 之后
        # 有没有 end"这种按角色的口径，会把"先起、还没结"的那一趟吞掉。`agent_run_start`
        # 与 `agent_run_end` 两条事件都带 `task_id` —— 精确的配对键一直在盘上。
        # 老会话（没有 `task_id` 的那些）退回按角色配平，不许把老读数全丢。
        open_rows: dict[str, dict[str, Any]] = {}
        closed_keys: set[str] = set()
        legacy_start: dict[str, dict[str, Any]] = {}
        legacy_closed: set[str] = set()
        for e in events:
            role = str(e.get("role") or "")
            kind = e.get("kind")
            tid = str(e.get("task_id") or "")
            key = f"{role}\x00{tid}" if tid else ""
            if kind == "agent_run_start":
                if e.get("resume_refused"):
                    # 被拒的续跑不是起点（它一步都没跑）：既不开启、也不关闭任何一趟
                    continue
                if key:
                    open_rows[key] = e
                    closed_keys.discard(key)
                else:
                    legacy_start[role] = e
                    legacy_closed.discard(role)
            elif kind == "agent_run_end":
                if key:
                    closed_keys.add(key)
                else:
                    # 没有台账号的 end：它唯一能表达的关闭范围就是"该角色的那些"
                    # （混合老会话里只剩这一条线索）。
                    legacy_closed.add(role)
                    for k in [k for k in open_rows if k.startswith(f"{role}\x00")]:
                        closed_keys.add(k)
        for key, start in open_rows.items():
            if key in closed_keys:
                continue
            role, _, tid = key.partition("\x00")
            row = {"role": role, "sid": sid, "since": str(start.get("ts") or ""),
                   "task_id": tid, "evidence": "会话面"}
            if sid in dead_sids:
                stale_rows.append({**row, "why": (
                    "这一趟登记的进程已经不在了（强杀 / 进程退出没写 agent_run_end）"
                    "⇒ 这不是在飞")})
                continue
            running.append(row)
        for role, start in legacy_start.items():
            if role in legacy_closed:
                continue
            running.append({"role": role, "sid": sid, "since": str(start.get("ts") or ""),
                            "task_id": "", "evidence": "会话面"})
    live = live_pids(root)
    for row in live:
        # 进程面那一档：盘上登记着、且真的活着（这是比会话面更强的一份证据）
        row["evidence"] = "进程面"
    return {"running": running, "live": live, "unreadable_sessions": stale,
            "answer": "有" if (running or live) else "没有",
            "stale_rows": stale_rows,
            #: 读的人先看这一句：这一份读数有几成是"会话面"（弱证据）撑起来的。
            "evidence_note": ("在飞的行逐条带 evidence（会话面 / 进程面）；"
                              "只有会话面证据的行，可能是强杀/退出后没写 agent_run_end "
                              "的残留，不能只凭它就断定\"有人在跑\"")}


#: 循环锁的租约：登记的进程活着、但它的步心跳超过这么久没动 ⇒ 判成"卡住的活循环"。
#:
#: 为什么要有这一格（2026-12-09，真机 `projects/my-research-1`）：pid 25744 的 M 循环
#: 活着、CPU 800 秒、5 分钟没有会话写入与盘上读写，却一直占着 `loop_already_running`
#: 那把锁 —— 停掉它才能起下一趟 M。活着的进程不是"还在推进"的证据；推进的读数是
#: 每一步都会追加的 `out/steps/<台账号>.jsonl`（`conductor.stamp_step`，每拍一次）。
#: 租约默认 10 分钟：比一次模型调用/一次派活的正常时长宽，又不会让一个卡死的进程
#: 把 M 永久挡住。判据可以显式传 `lease_sec`（判据用小数秒），生产读环境变量。
LOOP_LEASE_ENV = "AGENTFLOW_LOOP_LEASE_SEC"
LOOP_LEASE_SEC = 600.0


def loop_lease_sec() -> float:
    """循环锁的租约秒数（环境变量可覆盖；读不成/非正数 ⇒ 默认值）。"""
    raw = os.environ.get(LOOP_LEASE_ENV, "")
    if not raw:
        return LOOP_LEASE_SEC
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return LOOP_LEASE_SEC
    return value if value > 0 else LOOP_LEASE_SEC


def loop_heartbeat_age(root: str | Path, task_id: str) -> float | None:
    """这个台账号最近一次"步落痕"是多久以前（秒）；没有落痕 ⇒ `None`（判不了）。

    读的是 `out/steps/<台账号>.jsonl` 的 mtime —— 那一行由 `conductor.stamp_step`
    在每拍开头追加（`AgentLoop._stamp_step`）。`None` 是"还没有第一拍"，不是
    "心跳旧了"：起跑那一瞬本来就没有落痕，拿它判死会把刚起的循环判成卡住。
    """
    tid = str(task_id or "").strip()
    if not tid:
        return None
    path = Path(root) / "out" / "steps" / f"{tid}.jsonl"
    try:
        st = path.stat()
    except OSError:
        return None
    return max(0.0, time.time() - float(st.st_mtime))


def _lease_since(text: str) -> float | None:
    """把一条 ISO 时刻读成纪元秒；读不出来 ⇒ `None`（不拿"读不出"当"很旧"）。"""
    raw = str(text or "").strip()
    if not raw:
        return None
    try:
        import datetime as _dt
        when = _dt.datetime.fromisoformat(raw)
    except (TypeError, ValueError):
        return None
    if when.tzinfo is None:
        return None
    return float(when.timestamp())


def _lease_problem(root: str | Path, task_id: str, started_at: str,
                   lease_sec: float, *, live_process: bool = True) -> str:
    """这一行走不走租约（返回空串 = 还在推进；非空 = 为什么判它卡住）。

    `live_process` 是"这一行有没有活着的进程登记能对上"（`row["pid"]` 非 0 才是；
    默认 True 保住既有调用方）。没有登记 / 登记已清 / 登记已死的会话面残留也走
    同一把租约：它要是真在跑，就还在写 `out/steps/<台账号>.jsonl`；写不出来
    且在租约内也没有 start 宽限 ⇒ 判 stale，而不是凭一行没有 `agent_run_end`
    的会话记录永久占着循环锁。
    """
    age = loop_heartbeat_age(root, task_id)
    who = ("它登记的进程还活着" if live_process
           else "这一行没有活着的进程登记能对上（没有登记 / 登记已清 / 登记已死）")
    if age is not None:
        if age <= float(lease_sec):
            return ""
        return (f"{who}，但步心跳已经 {age:.1f} 秒没动"
                f"（租约 {float(lease_sec):.1f} 秒；`out/steps/{task_id}.jsonl` 的 mtime）"
                "⇒ 按卡住的活循环处置：这一趟不再占着循环锁")
    # 还没有步落痕：用会话里那条 start 的时刻兜底（起跑那一瞬的宽限）。
    launched = _lease_since(started_at)
    if launched is None:
        return ""
    age0 = max(0.0, time.time() - launched)
    if age0 <= float(lease_sec):
        return ""
    return (f"{who}，但启动后 {age0:.1f} 秒没有一点步落痕"
            f"（租约 {float(lease_sec):.1f} 秒；会话 start 于 {started_at}）"
            "⇒ 按卡住的活循环处置：这一趟不再占着循环锁")


def live_loop_reading(root: str | Path, *, role: str = "",
                      sid: str = "", lease_sec: float | None = None) -> dict[str, Any]:
    """同一个 (角色, 会话) 上已经有一个在跑的循环吗（`run_start` 的唯一判据）。

    真机根因（`temp/fmc/REPORT.md` R5 / 建议 3，`projects/ode-cdc`）：14:24:11 又起了
    一个 M 循环，与 09:11:08 那一趟同一个 `task_id`、步序逐拍交错（2 条
    `agent_run_start`、1 条 `agent_run_end`、2 次 `task_end`）。而台账里那一行早已被
    `dispose` 写成 `cancelled`（14:21:44）⇒ 台账终态不能当"没有循环在跑"的判据。
    所以这里读的是"活的循环"，两路取并集（与 :func:`running_loops` 同一套纪律）：

    1. 会话面：这一趟会话里该角色最后一条 `agent_run_start` 之后没有对应的
       `agent_run_end`（按 `(role, task_id)` 配平，老会话退回按角色配平）；
       带 `resume_refused` 的 start 不算起点（它一步都没跑）；
    2. 进程面：`runs/*.pid` 里登记着、且 `alive()` 为真的进程（比会话面强的证据）。

    没有进程登记（`runs/*.pid` 被清空 / 某角色没登记）时，只有会话面那种
    "start 后没有 end"的行不单独算 live：同一把租约（:func:`_lease_problem`）
    要求它还在 `out/steps/<台账号>.jsonl` 上留步落痕，或者 start 还在租约宽限内；
    两者都没有 ⇒ 进 `stale`。否则一个被强杀/停掉、pid 文件已被清走的会话残留
    会永久挡住下一趟（2026-12-16 真机实测：`loop_already_running` 拒 `--resume`）。

    与 :func:`running_loops` 的差别只有一处、是刻意的：它读一个会话（`sid`），
    因为"同一个 task"的粒度就是这一次会话 —— 同一角色换一个会话是另一趟，不是并发。

    三态（不许折平）：
    - `checked=False`：这一趟的会话读不成。此时没有活着的进程登记 ⇒ 不据此拒
      （"没查成"不是"有人"），`reason` 写明没查成；有活着的进程登记 ⇒ 按在飞报
      （进程面证据独立于会话面）；
    - `checked=True` 且 `live` 非空：真的有人在跑（拒信点名 `sid` / `pid` / 起始时刻）；
    - `checked=True` 且 `live` 空：没人跑。

    返回 `{"checked","role","sid","live","stale","answer","reason","evidence_note"}`；
    `live` 每一行 `{"role","sid","task_id","since","instance","pid","pid_alive","evidence"}`。
    """
    want_role = str(role or "")
    want_sid = str(sid or "")
    out: dict[str, Any] = {
        "checked": True, "role": want_role, "sid": want_sid,
        "live": [], "stale": [], "answer": "没有", "reason": "",
        "evidence_note": ("live 每一行带 evidence（会话面 / 进程面）：只有会话面证据的行，"
                          "可能是强杀/退出后没写 agent_run_end 的残留；进程面是更强的证据"),
    }
    # ---- 进程面：这一趟会话登记过、且真的活着的进程（与角色对齐）----
    alive_pids: list[dict[str, Any]] = []
    registered = 0
    for entry in _registered_pids(root):
        if str(entry.get("sid") or "") != want_sid:
            continue
        registered += 1
        pid = int(entry.get("pid") or 0)
        if not alive(pid):
            continue
        if want_role and str(entry.get("role") or "") != want_role:
            continue
        alive_pids.append({**entry, "evidence": "进程面"})
    sid_dead = bool(registered) and not alive_pids
    # ---- 会话面：按 (role, task_id) 配平 ----
    from . import sessions as _SESS
    events: list[dict[str, Any]] = []
    problems: list[str] = []
    if want_sid:
        events, problems = _SESS.read_session(root, want_sid)
    else:
        problems = ["没给会话号（判不了这一趟是哪一个会话）"]
    if problems:
        out["checked"] = False
        out["reason"] = f"会话 {want_sid or '（空）'} 读不成：{problems[0]}"
        if alive_pids:
            # 进程面独立成立：会话读不成不改变"有一个活着的进程"。
            out.update(live=list(alive_pids), answer="有")
        return out
    open_rows: dict[tuple[str, str], dict[str, Any]] = {}
    closed_keys: set[tuple[str, str]] = set()
    legacy_start: dict[str, dict[str, Any]] = {}
    legacy_closed: set[str] = set()
    for e in events:
        r = str(e.get("role") or "")
        kind = e.get("kind")
        tid = str(e.get("task_id") or "")
        if kind == "agent_run_start":
            if e.get("resume_refused"):
                continue
            if tid:
                open_rows[(r, tid)] = e
                closed_keys.discard((r, tid))
            else:
                legacy_start[r] = e
                legacy_closed.discard(r)
        elif kind == "agent_run_end":
            if tid:
                closed_keys.add((r, tid))
            else:
                legacy_closed.add(r)
                for k in [k for k in open_rows if k[0] == r]:
                    closed_keys.add(k)
    live_pid_by_role: dict[str, dict[str, Any]] = {}
    #: 按台账号索引的活登记（D1）：登记键含台账号之后，两个循环各有一条 ⇒ 先按号认，
    #: 认不到才退回按角色（老登记没有 `task_id` 那一格的形态）。
    live_pid_by_task: dict[str, dict[str, Any]] = {}
    for p in alive_pids:
        live_pid_by_role.setdefault(str(p.get("role") or ""), p)
        tid_of = str(p.get("task_id") or "")
        if tid_of:
            live_pid_by_task.setdefault(tid_of, p)
    live: list[dict[str, Any]] = []
    stale: list[dict[str, Any]] = []
    for (r, tid), start in open_rows.items():
        if (r, tid) in closed_keys:
            continue
        if want_role and r != want_role:
            continue
        proc = live_pid_by_task.get(tid) or live_pid_by_role.get(r) or {}
        row = {"role": r, "sid": want_sid, "task_id": tid,
               "since": str(start.get("ts") or ""),
               "instance": str(start.get("instance") or ""),
               "pid": int(proc.get("pid") or 0),
               "pid_task_id": str(proc.get("task_id") or ""),
               "pid_alive": False, "evidence": "会话面"}
        if row["pid"]:
            row["pid_alive"] = True
        if sid_dead and not row["pid"]:
            # 这一趟登记的进程全都不在了 ⇒ 那些"没关的行"是死读数（与 running_loops 同口径）
            stale.append({**row, "why": "这一趟登记的进程已经不在了"
                                        "（强杀 / 进程退出没写 agent_run_end）⇒ 不算在飞"})
            continue
        live.append(row)
    for r, start in legacy_start.items():
        if r in legacy_closed:
            continue
        if want_role and r != want_role:
            continue
        legacy_pid = int((live_pid_by_role.get(r) or {}).get("pid") or 0)
        row = {"role": r, "sid": want_sid, "task_id": "",
               "since": str(start.get("ts") or ""),
               "instance": str(start.get("instance") or ""),
               "pid": legacy_pid, "pid_alive": bool(legacy_pid),
               "evidence": "会话面"}
        if sid_dead and not row["pid"]:
            stale.append({**row, "why": "同上：进程全不在 ⇒ 不算在飞"})
            continue
        live.append(row)
    # ---- 租约：活着的进程不等于还在推进（2026-12-09，真机 my-research-1）----
    #
    # 上面两路都只回答"进程还在不在"。一个卡在长读/长等里的进程 `alive()` 恒真，
    # 于是 `loop_already_running` 会把后一趟 M 永久挡在门外。这一格把"活着"收紧成
    # "最近一步落痕还在租约内"：超了就把这一行从 `live` 挪进 `stale`（带原话），
    # 调用方（`loop_conflict_reading`）据此不再拒下一趟。
    lease = loop_lease_sec() if lease_sec is None else float(lease_sec)
    kept_live: list[dict[str, Any]] = []
    for row in live:
        # 有 pid 的行沿用"活进程 + 租约"；无 pid 的会话残留也走同一把租约 ——
        # 没有登记/登记已清的形态（`registered == 0`）正是真机被永久挡住的那一支。
        problem = _lease_problem(root, str(row.get("task_id") or ""),
                                 str(row.get("since") or ""), lease,
                                 live_process=bool(row.get("pid")))
        if problem:
            stale.append({**row, "why": problem})
            continue
        kept_live.append(row)
    live = kept_live
    kept_pids: list[dict[str, Any]] = []
    for p in alive_pids:
        problem = _lease_problem(root, str(p.get("task_id") or ""),
                                 str(p.get("started_at") or ""), lease)
        if problem:
            out.setdefault("lease_stale", []).append({**p, "why": problem})
            continue
        kept_pids.append(p)
    alive_pids = kept_pids
    out["lease_sec"] = lease
    out["live"] = live
    out["stale"] = stale
    out["answer"] = "有" if (live or alive_pids) else "没有"
    # 进程面有、会话面配不上的（例如会话里那条 start 已经写了 end 而进程还在）：
    # 它是"盘上有活进程"这条独立证据，原文报出去，但不冒充"同一个 task 的循环"。
    if alive_pids:
        for p in alive_pids:
            if not any(str(x.get("pid") or "") == str(p.get("pid") or "") for x in live):
                out.setdefault("process_only", []).append(p)
    return out


def block_remaining_tasks(store: Any, *, task_id: str = "", why: str,
                          all_runs: bool = False,
                          task_ids: "set[str] | None" = None) -> dict[str, Any]:
    """优雅停止：把这一趟还没做完的任务与委托由框架翻成 `block`。

    口径：接收到停的时候，剩余任务委托状态自动变成 block，最终由 M 整理汇报用户。
    所以这一层的三件事，一件都不许靠模型自觉：

    1. 它翻谁：`task_id` 那一行自己（还 `pending`/`running` 时），以及它派出去的
       那些行（`parent_task_id == task_id` 且还没终态）—— 那正是"剩余任务与委托"；
    2. 它留什么：`status="block"` + `detail`（为什么停：`why`）+ `ended_at`（什么时候）；
       名下的板项（`kind` 非空、`item_state` 还没 `done`）跟着置 `block` —— 否则一件
       被停掉的委托会在板上永远挂着"待办"；
    3. 它报什么：（`{"checked", "blocked", "blocked_items", "why"}`）——
       父拿到的子结果里带这份清单（`agent_loop` 把它放进结果与 `agent_run_end`），
       M 再把它汇总进交付说明。

    三态：`store` 不在（没接线）或写不进去 ⇒ `checked=False` + `why`，不写成"没有剩余"。
    """
    if store is None:
        return {"checked": False, "blocked": [], "blocked_items": [], "why": why,
                "reason": "没有 store ⇒ 剩余任务翻不了（没查成，不是「没有剩余」）"}
    from . import schema as S

    now = _now_iso()
    blocked: list[str] = []
    blocked_items: list[str] = []
    from . import pendingheal as _PH
    # 2026-12-20：先把已完成行自愈成 status=done，避免旧 stop 把 done 行误翻 block。
    healed = _PH.heal_done_task_rows(store, actor="framework", note="stop:heal-done")
    try:
        rows = [dict(r) for r in store.rows("tasks")]
    except Exception as exc:  # noqa: BLE001 —— 读不到是"没查成"
        return {"checked": False, "blocked": [], "blocked_items": [], "why": why,
                "reason": f"tasks 读不到：{type(exc).__name__}: {exc}"}
    if task_ids is not None:
        # 子树停（2026-11-28，fmc R1）：只翻那一支里的行。给空集 = 一个都不翻
        # （不退回 all_runs —— 那会把"停 D 一支"变成"停整棵树"）。
        _allow = {str(x) for x in task_ids}
        targets = [r for r in rows if str(r.get("task_id") or "") in _allow]
    elif all_runs:
        # 主控那条优雅停止操作要停的是整趟（它的树就是工作区里这一趟的全部召唤）
        # ⇒ 按"所有还没终态的行"翻，而不是只翻自己那一条与直接子代。
        targets = rows
    else:
        targets = [r for r in rows
                   if str(r.get("task_id") or "") == str(task_id)
                   or str(r.get("parent_task_id") or "") == str(task_id)]
    todo = [r for r in targets if str(r.get("status") or "") in ("pending", "running") and str(r.get("item_state") or "") != "done"]
    if not todo:
        return {"checked": True, "blocked": [], "blocked_items": [], "why": why,
                "reason": "这一趟名下没有未终态的任务或委托",
                   "healed_done": list(healed.get("ids") or [])}
    note = f"优雅停止（{why}）：这活停在这里、没做完 —— 由框架翻的 block"
    with store.tx("tasks", actor="framework") as tx:
        for r in todo:
            patch = dict(r)
            patch["status"] = "block"
            patch["detail"] = (str(r.get("detail") or "") + ("；" if r.get("detail") else "")
                               + note)
            patch["ended_at"] = r.get("ended_at") or now
            if str(r.get("kind") or "") and str(r.get("item_state") or "") in (
                    "queued", "claimed", "seen"):
                patch["item_state"] = "block"
                blocked_items.append(str(r.get("task_id") or ""))
            # 2026-11-29（FIX27）：本批别的修路把这里从 `S.Task(**patch)` 误写成
            # `S.Task(patch)`（丢掉 `**`）—— 整行字典被当成 `task_id`，而 `role` /
            # `action` 一直是 `schema.Task` 的必填格 ⇒ `TypeError`（不是签名变了）。
            # 这里是「读一行 → 改三格 → 写回」，与 `conductor.py` 各处的写回同一写法：
            # 只把 Task 认得的键传进去，别的键（若有）不进构造函数。
            tx.upsert("tasks", S.Task(
                **{k: v for k, v in patch.items()
                   if k in S.Task.__dataclass_fields__}).to_dict())
            blocked.append(str(r.get("task_id") or ""))
    return {"checked": True, "blocked": blocked, "blocked_items": blocked_items, "why": why,
            "reason": f"{len(blocked)} 条任务/委托翻了 block",
               "healed_done": list(healed.get("ids") or [])}


def _runs_by_task(sid: str, events: Any) -> dict[str, list[dict[str, Any]]]:
    """把一个会话里的事件折成"每一趟"：`{task_id: [{sid,since,role,end_ts}, …]}`。

    D1（2026-12-10）：`reconcile_dead_rows` 的配平单位是 `(task_id, 起跑时刻)`，
    而不是 `task_id` —— 同一个号先后跑过两趟时（15:52 那一趟收了口，19:37 又被复活
    起一趟），只按号配对会拿旧 end 把仍在跑的那一趟判成"已收工"。

    规则：`agent_run_start` 开一趟（`resume_refused` 的那条不开 —— 它一步都没跑），
    `agent_run_end` 关最近开着的那一趟。同号的上一趟还没收口就被新 start 顶掉
    （同号并发，改前才可能发生）⇒ 两条都留着，由调用方按起跑时刻认。
    """
    out: dict[str, list[dict[str, Any]]] = {}
    for e in events:
        tid = str(e.get("task_id") or "")
        if not tid:
            continue
        kind = e.get("kind")
        if kind == "agent_run_start" and not e.get("resume_refused"):
            # 认趟键优先用台账写的 `run_started_at`（2026-12-11，同号多趟）：续跑那一趟的
            # 台账起点在起跑前就写下了，而事件的 `ts` 之后才写（秒级，可能差一秒）。
            # 老事件没有这一格 ⇒ 退回 `ts`，与改前逐字相同。
            since = str(e.get("run_started_at") or e.get("ts") or "")
            out.setdefault(tid, []).append({"sid": sid, "since": since,
                                            "role": str(e.get("role") or ""), "end_ts": ""})
        elif kind == "agent_run_end":
            for run in reversed(out.get(tid) or []):
                if not run["end_ts"]:
                    run["end_ts"] = str(e.get("ts") or "")
                    break
    return out


def _record_reconciled_run(row: Any, patch: dict, *, by: str, at: str) -> None:
    """把 reconcile 收掉的那一趟写进 `patch["runs"]`（同号多趟：各收各的）。

    认趟键是台账行的 `started_at`（上面按 `(task_id, 起跑时刻)` 配平认出来的那一条）。
    已经收口的前几趟原样留着；同一趟再收一次按 `started_at` 幂等替换。
    段里的 `by` 让事后读得出"这一趟是 reconcile 按哪一种证据收的"。
    """
    started = str(row.get("started_at") or "")
    runs = [dict(x) for x in (patch.get("runs") or []) if isinstance(x, dict)]
    if started:
        seg = {
            "started_at": started,
            "ended_at": str(patch.get("ended_at") or ""),
            "status": "failed", "outcome": "failed", "refusal_reason": None,
            "detail": str(patch.get("detail") or ""),
            "error": patch.get("error"),
            "tokens": int(row.get("tokens") or 0),
            "usd": float(row.get("usd") or 0.0),
            "by": f"reconcile:{by}", "at": at,
        }
        for i, old in enumerate(runs):
            if str(old.get("started_at") or "") == started:
                runs[i] = seg
                break
        else:
            runs.append(seg)
    patch["runs"] = runs


def reconcile_dead_rows(store: Any, *, role: str = "", task_ids: "set[str] | None" = None,
                        dry_run: bool = False) -> dict[str, Any]:
    """把"进程不存在但行还 running"的 M 行收成终态（产品正路，类似 `stopctl`）。

    ## 为什么要有这一格（2026-12-09，真机 `projects/my-research-1`）

    M 的唤醒/收尾趟被杀掉（或卡死后被强杀）时不会写 `agent_run_end`，
    `tasks` 里那一行就停在 `running`：`t-001089` / `t-001098` / `t-001104` 三条都是
    这样来的（进程已不在，行还 running，下一趟 M 起跑时被 `_sweep_stale_top_running`
    顺手写成 failed —— 那一条会把正在跑的那一趟也标死，不是一个可用于收口的正路）。
    这一条命令只做一件事：按盘上的两份事实（会话里有没有 `agent_run_end`、
    `runs/*.pid` 里那个进程还活不活/租约过没过）把这种行收成终态，逐条给读数。

    ## 判据（三态，不猜）

    配平单位是 `(task_id, 起跑时刻)`（D1，2026-12-10）：同一个号先后跑过两趟时
    （15:52 起 / 16:03 end / 19:37 又被复活起一趟），只按 `task_id` 配对会拿旧 end
    把仍在跑的那一趟判成"已收工" ⇒ 写 failed。所以每一趟各自成对，台账行按它自己的
    `started_at` 去认；同号多趟且时刻对不上 ⇒ 跳过、不猜（读数写清"认不出哪一趟"）。

    - 这一趟（按起跑时刻认出来的那一条 start）有 `agent_run_end` ⇒ 它自己已经收过工，
      只是台账没跟上 ⇒ 收（`by="session_end"`）；
    - 只有 `agent_run_start`、且这一趟没有活着的登记进程（先按台账号认、
      再退回同一 (角色, 会话) 的登记；租约口径同 `live_loop_reading`）⇒ 孤儿
      ⇒ 收（`by="process_gone"`）；
    - 还有活着的进程 ⇒ 不动，进 `kept`（点名 pid 与理由）；
    - 会话里找不到这个 `task_id` 的 start，或同号多趟而时刻对不上 ⇒ 不动，进
      `skipped`（"没有证据/认不出"不是"进程没了"）。

    ## 写法

    `status="failed"` / `outcome="failed"`，`detail` 追加一句"由框架收口，不是它自己
    收工"，`ended_at` 落当前时刻。走 `store.tx("tasks")`（与 `block_remaining_tasks`
    同一条写路）；`dry_run=True` 只读不写，返回同一份计划。

    返回 `{checked, role, reconciled, kept, skipped, problems, dry_run}`。
    """
    from . import schema as S
    from . import sessions as SS

    out: dict[str, Any] = {"checked": False, "role": str(role or ""), "reconciled": [],
                           "kept": [], "skipped": [], "problems": [], "dry_run": bool(dry_run)}
    if store is None:
        out["problems"].append("没有 store ⇒ 收不了（不是「没有孤儿行」）")
        return out
    root = str(getattr(store, "root", "") or "")
    if not root:
        out["problems"].append("store 没有 root ⇒ 收不了（不是「没有孤儿行」）")
        return out
    try:
        rows = [dict(r) for r in store.rows("tasks")]
    except Exception as exc:  # noqa: BLE001 —— 读不成是"没查成"
        out["problems"].append(f"tasks 读不出来（{type(exc).__name__}: {exc}）")
        return out
    want_ids = {str(x) for x in (task_ids or set()) if str(x)}
    targets = [r for r in rows
               if str(r.get("status") or "") == "running"
               and (not str(role or "") or str(r.get("role") or "") == str(role))
               and (not want_ids or str(r.get("task_id") or "") in want_ids)]
    if not targets:
        out["checked"] = True
        return out
    # ---- 会话面：按 (task_id, 起跑时刻) 配平每一趟（D1，2026-12-10）----
    #
    # 改前这一格只按 `task_id`：`started.setdefault(tid, …)` 记这个号最早那条
    # start、`ended` 记"这个号出现过任何一条 end"。于是同一个号先后跑过两趟时
    # （D1 的 t-000001：15:52 起 / 16:03 end / 19:37 又被复活起一趟），16:03 那条
    # 旧 end 会把仍在跑的那一趟判成"会话里已经收工、台账没跟上" ⇒ 写 failed。
    # 现在每一趟各自成一条（`_runs_by_task`：start 开、end 关最近开着的那条），台账行
    # 按它自己的 `started_at` 去认"这是哪一趟"：认不出（同号多趟、时刻对不上）就跳过。
    cache: dict[str, tuple[list[dict], list[str]]] = {}
    runs: dict[str, list[dict[str, Any]]] = {}
    try:
        listed = SS.list_sessions(root, read_cache=cache)
    except Exception as exc:  # noqa: BLE001 —— 读不成是"没查成"
        out["problems"].append(f"会话列不出来（{type(exc).__name__}: {exc}）")
        return out
    for meta in listed:
        sid = str(meta.get("sid") or "")
        events, problems = cache.get(sid, ([], []))
        if problems:
            out["skipped"].append({"task_id": "", "sid": sid,
                                   "why": f"会话 {sid} 读不完整（{problems[0]}）⇒ 这一格没查成"})
            continue
        for tid, got in _runs_by_task(sid, events).items():
            runs.setdefault(tid, []).extend(got)
    lease = loop_lease_sec()
    live_by_sid: dict[tuple[str, str], dict[str, Any]] = {}
    live_by_task: dict[str, dict[str, Any]] = {}
    for entry in _registered_pids(root):
        if not alive(int(entry.get("pid") or 0)):
            continue
        key = (str(entry.get("role") or ""), str(entry.get("sid") or ""))
        live_by_sid.setdefault(key, entry)
        tid_of = str(entry.get("task_id") or "")
        if tid_of:
            live_by_task.setdefault(tid_of, entry)
    now = _now_iso()
    planned: list[tuple[dict[str, Any], str, str]] = []
    for row in targets:
        tid = str(row.get("task_id") or "")
        row_started = str(row.get("started_at") or "")
        cands = runs.get(tid) or []
        if not cands:
            out["skipped"].append({"task_id": tid, "why": "会话里没有这个 task_id 的 run_start "
                                                          "⇒ 没有证据（不是「进程没了」）"})
            continue
        exact = [r for r in cands if row_started and r["since"] == row_started]
        if len(exact) == 1:
            info = exact[0]
        elif len(exact) > 1:
            out["skipped"].append({"task_id": tid,
                                   "why": f"会话里有两趟同一起跑时刻（{row_started}）⇒ 认不出是哪一趟"})
            continue
        elif len(cands) == 1:
            # 台账行没有 `started_at`（或形态不同）：只有一趟 ⇒ 认它不会认错。
            info = cands[0]
        else:
            out["skipped"].append({"task_id": tid,
                                   "why": (f"这个号在会话里有 {len(cands)} 趟、台账行的起跑时刻"
                                           f"（{row_started or '空'}）对不上任何一趟 ⇒ "
                                           "认不出在跑的是哪一趟（不猜）")})
            continue
        sid = str(info.get("sid") or "")
        if info.get("end_ts"):
            # 这一趟在会话里已经收口了。但仍有一档不能据此收：它之后还有别的趟。
            # D1 的台账形态正是"行还写着第一趟的 started_at，实际跑的是第二趟"
            # （`resume_dispatched` 同号复活不改 `started_at`）—— 拿第一趟的旧 end
            # 收口，就把仍在跑的那一趟写成 failed。认不出是哪一趟 ⇒ 不猜、跳过。
            since_key = _lease_since(str(info.get("since") or ""))
            later = [r for r in cands if r is not info
                     and ((_lease_since(str(r.get("since") or "")) or 0.0) > (since_key or 0.0)
                          if since_key is not None
                          else str(r.get("since") or "") > str(info.get("since") or ""))]
            if later:
                out["skipped"].append({"task_id": tid, "why": (
                    f"台账行的起跑时刻（{row_started or '空'}）落在已收口的那一趟上，但会话里"
                    f"它之后还有 {len(later)} 趟（最新起于 "
                    f"{later[-1].get('since') or '（没记时刻）'}）⇒ 认不出在跑的是哪一趟"
                    "（同号多趟，不猜）")})
                continue
            planned.append((row, "session_end",
                            f"这一趟（起于 {info.get('since')}）会话里已经有 agent_run_end"
                            f"（sid={sid}、end 于 {info.get('end_ts')}）"))
            continue
        entry = live_by_task.get(tid) or live_by_sid.get((str(row.get("role") or ""), sid))
        problem = ""
        if entry is not None:
            problem = _lease_problem(root, tid, str(info.get("since") or ""), lease)
            if not problem:
                out["kept"].append({"task_id": tid, "sid": sid,
                                    "pid": int(entry.get("pid") or 0),
                                    "why": (f"登记进程 {entry.get('pid')}（台账号="
                                            f"{entry.get('task_id') or '（老登记没记）'}）还活着、"
                                            "步心跳也在租约内 ⇒ 不动")})
                continue
        planned.append((row, "process_gone",
                        f"进程不在（sid={sid}、pid={entry.get('pid') if entry else '（没有登记）'}）"
                        + (f"：{problem}" if problem else "")))
    if not planned:
        out["checked"] = True
        return out
    if dry_run:
        out["checked"] = True
        out["reconciled"] = [{"task_id": str(r.get("task_id") or ""), "by": by, "why": why}
                             for r, by, why in planned]
        return out
    done: list[dict[str, Any]] = []
    try:
        with store.tx("tasks", actor="framework") as tx:
            for row, by, why in planned:
                patch = dict(row)
                patch["status"] = "failed"
                patch["outcome"] = "failed"
                patch["error"] = row.get("error") or f"reconcile-orphans：{by}（{why}）"
                patch["ended_at"] = row.get("ended_at") or now
                patch["detail"] = ((str(row.get("detail") or "")
                                    + ("；" if row.get("detail") else ""))
                                   + f"由 `reconcile-orphans` 收口（{by}）：{why}"
                                   " —— 这一行不是它自己收的工")
                # ---- 同号多趟：收的是台账行当前那一趟，写进 runs[]（各收各的）----
                _record_reconciled_run(row, patch, by=by, at=now)
                tx.upsert("tasks", S.Task(
                    **{k: v for k, v in patch.items()
                       if k in S.Task.__dataclass_fields__}).to_dict())
                done.append({"task_id": str(row.get("task_id") or ""), "by": by, "why": why})
    except Exception as exc:  # noqa: BLE001 —— 写不成如实说（不折成"收过了"）
        out["problems"].append(f"收口写盘失败（{type(exc).__name__}: {exc}）")
        return out
    out["checked"] = True
    out["reconciled"] = done
    return out


def _now_iso() -> str:
    import datetime as _dt

    return _dt.datetime.now().astimezone().replace(microsecond=0).isoformat()


def selftest() -> int:
    """最小自检：开关的三种状态 + 登记/清理（不碰任何真进程的生死）。"""
    import tempfile

    root = Path(tempfile.mkdtemp(prefix="stopctl_selftest_"))
    checks: list[tuple[str, bool]] = []
    checks.append(("没叫停 ⇒ None", read_stop(root) is None))
    got = request_stop(root, reason="user", by="M")
    checks.append(("叫停 ⇒ reason 对得上", got["reason"] == "user" and read_stop(root) is not None))
    again = request_stop(root, reason="budget")
    checks.append(("幂等：不改第一次的理由", again["reason"] == "user"))
    checks.append(("撤掉之后又是 None", clear_stop(root) and read_stop(root) is None))
    request_stop(root, force=True)
    checks.append(("强制那一份读得出来", bool(read_stop(root)["force"])))
    clear_stop(root)
    me = register_pid(root, "M", "selftest")
    checks.append(("登记了且自己活着", [p["pid"] for p in live_pids(root)] == [os.getpid()]))
    checks.append(("注销之后不在了", unregister_pid(root, "M", "selftest") and not live_pids(root)))
    del me
    for name, good in checks:
        print(f"  [{'PASS' if good else 'FAIL'}] {name}")
    return 0 if all(g for _, g in checks) else 1


if __name__ == "__main__":  # pragma: no cover - 自检入口
    sys.exit(selftest())
