# -*- coding: utf-8 -*-
"""存量修复：给「缺 `voided_by_task`」的 voided 实验行补上撤销那一趟的台账号。

## 现场（2026-12-12，`temp/inherit4probe/REPORT.md` §4 ②）

目标工作区 33 条 voided 行里 27 条只缺 `voided_by_task` 这一格（其余四格齐）。
它们不是本工作区写的：`voided_at` 落在 2026-12-08 / 09 / 10，而本工作区（以及它的
上一代 `my-research-3`）的 `tasks` / `events.jsonl` 起点是 2026-12-12 —— 撤销事件在
更早的 `my-research-1` / `my-research-2` 里。所以「去哪一份盘上找」由
`inheritchain.chain` 回答（沿 `data/inherit-ledger.json` 的 `sources` 往上走）。

## 判据：唯一命中才写

一行一行地问三个问题，任何一问答不出唯一答案就记 `unrepairable`（不猜）：

1. 这次撤销在哪一代？ 在该代 `data/events.jsonl` 里找 `table=experiments`、
   `op=upsert`、`row.status=voided`、且 `row.voided_at` 与本行这一格逐字相等的事件。
   相等是「同一次撤销」的锚：`voided_at` 在后续任何重写里都原样保留，所以同一个值
   出现在多代里 = 同一个值被搬过去的，不是两次撤销。`note` 以 `repair.` 开头的重写
   不算一次撤销（那是修复再写一遍，不是谁撤的）。
2. 那一刻是哪一趟？ 用事件的 `ts`（写入时刻，不是行上那格可能被手填的
   `voided_at`）在该代 `tasks` 里找窗口覆盖它的 E / L 任务。恰好 1 个才认。
3. 认出来的号是不是「唯一一次撤销」的那个号？ 候选 0 个（那一刻没有任务在跑）、
   或 ≥2 个（并发任务的窗口重叠）都记 `unrepairable`，理由里列出候选号，
   让人能拿同一份台账复算并裁。

## 三条纪律

- 只补 `voided_by_task` 一格；`voided_at` / `voided_by` / `void_reason` /
  `void_reason_code` / `voided_code_to` 一律不动，写后逐行回读比对这四格与
  `voided_code_to`（少一格都不一样就算写坏）。
- 缺省 dry-run；`--apply` 先快照整份 `data/experiments.json`，一个事务写完，账追加到
  `data/repair-voided-by-task.jsonl`。
- 幂等：再跑一次，已补的行不再进处置面（`changes` 为 0）。
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Mapping

from . import inheritchain as _CHAIN
from . import rowscope as _RS
from . import schema as S

#: 修复账（工作区自己的账，不是表）。
REPAIR_LEDGER_REL = "data/repair-voided-by-task.jsonl"
#: 写入前快照的落点。
REPAIR_SNAPSHOT_DIR = "data/repairs/voided-by-task"

#: 逐行的三档处置。
PLANNED = "planned"
SKIPPED = "skipped"
UNREPAIRABLE = "unrepairable"

#: 禁止拿来当「撤销事件」的 note 前缀：修复再写一遍不是一次撤销。
#:
#: 实测盘上有两种写法：`repair.fix-void-sha:000034`（点）与
#: `repair:down-graded:000109`（冒号）—— 两个都要挡住，否则「修复把这一行原样再写
#: 一遍」会被当成「有人撤了它」，锚点也就落到修复那一刻而不是撤销那一刻。
REPAIR_NOTE_PREFIXES: tuple[str, ...] = ("repair.", "repair:")

#: 撤销留痕里「其余四格 + code_to」—— 本命令一个都不许动，读回时逐格比对。
UNTOUCHED_CELLS: tuple[str, ...] = (
    "voided_at", "voided_by", "void_reason", "void_reason_code", "voided_code_to",
)


def _text(value: Any) -> str:
    return "" if value is None else str(value)


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def read_void_events(workspace: Path) -> dict[str, list[dict[str, Any]]]:
    """这一代的 `experiments` 撤销 upsert（按实验号分组；只读事件日志）。"""
    path = workspace / "data" / "events.jsonl"
    out: dict[str, list[dict[str, Any]]] = {}
    if not path.is_file():
        return out
    with open(path, "r", encoding="utf-8") as fh:
        for lineno, line in enumerate(fh, 1):
            if '"experiments"' not in line:
                continue
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if _text(event.get("table")) != "experiments":
                continue
            if _text(event.get("op") or "upsert") != "upsert":
                continue
            row = event.get("row") or {}
            if _text(row.get("status")) != S.EXPERIMENT_VOIDED:
                continue
            note = _text(event.get("note"))
            if note.startswith(REPAIR_NOTE_PREFIXES):
                continue
            eid = _text(row.get("experiment_id"))
            out.setdefault(eid, []).append({
                "workspace": str(workspace),
                "line": lineno,
                "seq": event.get("seq"),
                "ts": _text(event.get("ts")),
                "actor": _text(event.get("actor")),
                "note": note,
                "voided_at": _text(row.get("voided_at")),
                "voided_by": _text(row.get("voided_by")),
                "voided_by_task": _text(row.get("voided_by_task")),
            })
    return out


def read_tasks(workspace: Path) -> list[dict[str, Any]]:
    """这一代的任务台账（读不到 ⇒ 空表，调用方按「那一刻判不了」处置）。"""
    path = workspace / "data" / "tasks.json"
    if not path.is_file():
        return []
    try:
        return [dict(r) for r in json.loads(path.read_text(encoding="utf-8"))["rows"]]
    except (OSError, ValueError, KeyError):
        return []


def _covers(task: Mapping[str, Any], at: str) -> bool:
    """这一趟的窗口覆盖 `at` 吗（`ended_at` 空 = 还在跑 ⇒ 覆盖到「现在」）。"""
    started = _text(task.get("started_at"))
    ended = _text(task.get("ended_at"))
    if not started or not at:
        return False
    if at < started:
        return False
    return not ended or at <= ended


def _pick_event(events: list[dict[str, Any]], voided_at: str) -> dict[str, Any] | None:
    """同一次撤销在一代里可能被写过多遍：优先认 `:void:` 那一遍，再认最早的一遍。"""
    same = [e for e in events if _text(e.get("voided_at")) == voided_at]
    if not same:
        return None

    def rank(one: Mapping[str, Any]) -> tuple[int, str]:
        dedicated = 0 if ":void:" in _text(one.get("note")) else 1
        return dedicated, _text(one.get("ts"))

    return sorted(same, key=rank)[0]


def _pick_across(chain: list[Path], events: Mapping[Path, dict[str, list[dict[str, Any]]]],
                 eid: str, voided_at: str) -> tuple[dict[str, Any] | None,
                                                    list[dict[str, Any]]]:
    """跨几代找「这一次撤销」：`(唯一那条, 全部候选)`。

    排序：专写的撤销（note 里带 `:void:`，那是撤销自己的写口）在前，别的
    （`tool:table.update` / 夹具 / 手工改）在后；同一档里近的那一代在前。
    近的那一代优先，是因为 `voided_at` 逐字相等时，越近的写越可能是这一行在本
    工作区里的最后一笔。

    歧义只认一种：两代都有专写的撤销且时刻不同 —— 那可能是撤过两次（`voided_at`
    被手填成同一个值）。其余情形（专写 vs 一般重写）不是两次撤销，取专写那一条。
    """
    hits: list[tuple[int, dict[str, Any]]] = []
    for index, workspace in enumerate(chain):
        one = _pick_event(events.get(workspace, {}).get(eid) or [], voided_at)
        if one is not None:
            hits.append((index, one))
    if not hits:
        return None, []

    def rank(item: tuple[int, dict[str, Any]]) -> tuple[int, int]:
        index, one = item
        dedicated = 0 if ":void:" in _text(one.get("note")) else 1
        return dedicated, index

    hits.sort(key=rank)
    first = hits[0][1]
    first_dedicated = ":void:" in _text(first.get("note"))
    if first_dedicated:
        rivals = [one for _index, one in hits[1:]
                  if ":void:" in _text(one.get("note"))
                  and _text(one.get("ts")) != _text(first.get("ts"))]
        if rivals:
            return None, [first, *rivals]
    return first, [one for _index, one in hits]


def plan_backfill(row: Mapping[str, Any], chain: list[Path],
             events: Mapping[Path, dict[str, list[dict[str, Any]]]],
             tasks: Mapping[Path, list[dict[str, Any]]]) -> dict[str, Any]:
    """算这一行能不能补、补成什么（纯计算，不写盘）。"""
    eid = _text(row.get("experiment_id"))
    voided_at = _text(row.get("voided_at"))
    base = {"id": eid, "voided_at": voided_at,
            "voided_by": _text(row.get("voided_by")),
            "owner_task": _text(row.get("owner_task")),
            "before": {name: row.get(name) for name in UNTOUCHED_CELLS}}
    if _text(row.get("voided_by_task")).strip():
        return {**base, "status": SKIPPED, "task_id": "",
                "why": "这一行已经带 `voided_by_task` ⇒ 不覆盖（幂等）"}
    if not voided_at:
        return {**base, "status": UNREPAIRABLE, "task_id": "",
                "why": "这一行没有 `voided_at` ⇒ 没有窗口可对，判不了是哪一趟撤的"}
    event, hits = _pick_across(chain, events, eid, voided_at)
    if not hits:
        names = " ← ".join(w.name for w in chain)
        return {**base, "status": UNREPAIRABLE, "task_id": "",
                "why": (f"继承链（{names}）上没有这一行这次撤销的 upsert 事件"
                        f"（按 `voided_at={voided_at}` 逐字比对；`repair.` / `repair:` "
                        "开头的重写不算）⇒ 0 个候选，不猜")}
    if event is None:
        where = "、".join(f"{Path(one['workspace']).name}#{one['seq']}" for one in hits)
        return {**base, "status": UNREPAIRABLE, "task_id": "",
                "why": (f"同一格 `voided_at` 在 {len(hits)} 代里都有专写的撤销事件"
                        f"（{where}）⇒ 判不出是哪一次，不猜")}
    workspace = Path(event["workspace"])
    anchor = _text(event.get("ts"))
    if not anchor:
        return {**base, "status": UNREPAIRABLE, "task_id": "",
                "why": "那条撤销事件没有 `ts` ⇒ 没有锚点可对任务窗口"}
    producers = set(_RS.producers("experiments")) or {"E", "L"}
    candidates = sorted({_text(t.get("task_id")) for t in tasks.get(workspace, [])
                         if _text(t.get("role")) in producers and _covers(t, anchor)
                         and _text(t.get("task_id"))})
    where = {"workspace": str(workspace), "seq": event.get("seq"),
             "line": event.get("line"), "ts": anchor, "note": event.get("note"),
             "actor": event.get("actor")}
    if not candidates:
        return {**base, "status": UNREPAIRABLE, "task_id": "", "source": where,
                "why": (f"撤销写在 {workspace.name} 的 {anchor}（{event.get('note')!r}），"
                        f"但那一刻该代台账里没有 E / L 任务的窗口覆盖它"
                        " ⇒ 0 个候选，不猜")}
    if len(candidates) > 1:
        return {**base, "status": UNREPAIRABLE, "task_id": "", "source": where,
                "candidates": candidates,
                "why": (f"撤销写在 {workspace.name} 的 {anchor}"
                        f"（{event.get('note')!r}），那一刻有 {len(candidates)} 趟 E / L 任务"
                        f"的窗口重叠：{candidates} ⇒ ≥2 个候选，判不出是哪一趟，不猜")}
    return {**base, "status": PLANNED, "task_id": candidates[0], "source": where,
            "why": ""}


def _snapshot(workspace: Path) -> tuple[str, str]:
    """写入前快照整份 `data/experiments.json`；快照失败就抛。"""
    src = workspace / "data" / "experiments.json"
    stamp = S.now_iso().replace(":", "").replace("+", "_")
    dest = workspace / REPAIR_SNAPSHOT_DIR / f"{stamp}-experiments.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    payload = src.read_bytes()
    dest.write_bytes(payload)
    want = hashlib.sha256(payload).hexdigest()
    if _sha256_file(dest) != want:
        raise ValueError(f"快照写完回读不一致：{dest}（这一趟不写盘）")
    return dest.relative_to(workspace).as_posix(), want


def _append_ledger(workspace: Path, entry: Mapping[str, Any]) -> str:
    """把这一趟的修复账追加一行（JSONL；换行固定 `\\n`）。"""
    path = workspace / REPAIR_LEDGER_REL
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(dict(entry), ensure_ascii=False, sort_keys=True,
                            default=str) + "\n")
    return REPAIR_LEDGER_REL


def backfill_voided_by_task(root: str | Path, store: Any, *, source: str = "",
                            apply: bool = False) -> dict[str, Any]:
    """`repair --backfill-voided-by-task` 的实现体（缺省 dry-run，一个字节都不写）。

    读：目标 `experiments`；继承链上每一代的 `data/events.jsonl` 与 `data/tasks.json`
    （全部只读）。
    写：`--apply` 时先快照 `data/experiments.json`，一个事务只改 `voided_by_task` 一格，
    写后逐行回读（其余五格必须逐字不变），账追加一行。
    幂等：再跑一次 `changes` 为 0。
    """
    workspace = Path(str(root or "")).expanduser().resolve()
    out: dict[str, Any] = {
        "checked": False, "applied": False, "root": str(workspace),
        "chain": [], "rows": 0, "voided": 0, "missing": 0, "changes": 0,
        "planned": [], "skipped": [], "unrepairable": [],
        "snapshot": "", "snapshot_sha256": "", "ledger": "",
        "written": [], "unmoved": [], "problems": [], "why": "",
    }
    try:
        rows = [dict(r) for r in store.rows("experiments")]
    except Exception as exc:  # noqa: BLE001 —— 读不出来要说出口
        out["why"] = f"`experiments` 读不出来（{type(exc).__name__}: {exc}）⇒ 没查成"
        return out
    chain = _CHAIN.chain(workspace, source=source)
    if len(chain) < 2:
        out["why"] = ("继承链只有本工作区一代（没有读到 `data/inherit-ledger.json` 的源）"
                      " ⇒ 撤销那一刻查不到；这不是「没有候选」")
        return out
    out["chain"] = [str(w) for w in chain]
    out["rows"] = len(rows)
    voided = [r for r in rows if S.experiment_is_voided(r)]
    out["voided"] = len(voided)
    out["missing"] = len([r for r in voided
                          if not _text(r.get("voided_by_task")).strip()])
    events = {w: read_void_events(w) for w in chain}
    tasks = {w: read_tasks(w) for w in chain}
    out["checked"] = True
    if not out["missing"]:
        return out
    for row in voided:
        one = plan_backfill(row, chain, events, tasks)
        if one["status"] == PLANNED:
            out["planned"].append(one)
        elif one["status"] == SKIPPED:
            out["skipped"].append(one)
        else:
            out["unrepairable"].append(one)
    out["changes"] = len(out["planned"])
    if not (apply and out["planned"]):
        return out
    wanted = {one["id"]: one for one in out["planned"]}
    try:
        would = []
        for row in rows:
            one = wanted.get(_text(row.get("experiment_id")))
            copy = dict(row)
            if one is not None:
                copy["voided_by_task"] = one["task_id"]
            would.append(copy)
        S.validate_table("experiments",
                         {"schema_version": S.SCHEMA_VERSION, "rows": would})
    except ValueError as exc:
        out["checked"] = False
        out["why"] = f"补完仍有行过不了整表校验 ⇒ 这一趟一个字节都没写：{exc}"
        return out
    try:
        snapshot, before_sha = _snapshot(workspace)
    except (OSError, ValueError) as exc:
        out["problems"].append(f"快照没落成 ⇒ 这一趟不写盘（{exc}）")
        return out
    out["snapshot"], out["snapshot_sha256"] = snapshot, before_sha
    moved: list[str] = []
    try:
        with store.tx("experiments", actor="repair",
                      note="repair.backfill-voided-by-task") as tx:
            live = {_text(r.get("experiment_id")): dict(r)
                    for r in tx.rows("experiments")}
            for eid, one in wanted.items():
                row = live.get(eid)
                if not row:
                    raise ValueError(f"事务里找不到 exp:{eid}（这一趟不写盘）")
                if not S.experiment_is_voided(row):
                    raise ValueError(f"exp:{eid} 在这期间不再是 voided（这一趟不写盘）")
                if _text(row.get("voided_by_task")).strip():
                    raise ValueError(f"exp:{eid} 已经带 voided_by_task（这一趟不写盘）")
                for name, before in (one.get("before") or {}).items():
                    if row.get(name) != before:
                        raise ValueError(
                            f"exp:{eid} 的 `{name}` 在两次读之间变过"
                            "（这一趟不写盘）")
                updated = dict(row)
                updated["voided_by_task"] = one["task_id"]
                tx.upsert("experiments", updated,
                          note=f"repair.backfill-voided-by-task:{eid}")
                moved.append(eid)
    except Exception as exc:  # noqa: BLE001 —— 写失败要说出口，快照还在
        return {**out, "applied": False,
                "problems": [f"写盘失败（{type(exc).__name__}: {exc}）；"
                             f"快照在 {snapshot}"]}
    after = {_text(r.get("experiment_id")): dict(r) for r in store.rows("experiments")}
    unmoved: list[str] = []
    broken: list[str] = []
    for eid in moved:
        row = after.get(eid) or {}
        one = wanted[eid]
        if _text(row.get("voided_by_task")) != one["task_id"]:
            unmoved.append(eid)
            continue
        changed = [name for name in UNTOUCHED_CELLS
                   if row.get(name) != (one.get("before") or {}).get(name)]
        if changed:
            broken.append(f"exp:{eid}（{changed}）")
    out["applied"] = True
    out["written"] = [eid for eid in moved if eid not in unmoved]
    out["unmoved"] = unmoved
    if broken:
        out["problems"].append(
            f"这些行的其余留痕格写完回读变了：{broken}（快照在 {snapshot}，可用它还原）")
    if not unmoved and not broken:
        out["ledger"] = _append_ledger(workspace, {
            "at": S.now_iso(), "command": "repair --backfill-voided-by-task",
            "chain": out["chain"], "snapshot": snapshot,
            "snapshot_sha256": before_sha,
            "after_sha256": _sha256_file(workspace / "data" / "experiments.json"),
            "filled": [{"id": one["id"], "voided_by_task": one["task_id"],
                        "workspace": (one.get("source") or {}).get("workspace"),
                        "seq": (one.get("source") or {}).get("seq"),
                        "anchor": (one.get("source") or {}).get("ts"),
                        "note": (one.get("source") or {}).get("note")}
                       for one in out["planned"]],
            "unrepairable": [{"id": one["id"], "why": one["why"],
                              "candidates": one.get("candidates") or []}
                             for one in out["unrepairable"]],
        })
    return out


def backfill_voided_by_task_lines(out: Mapping[str, Any]) -> list[str]:
    """`repair --backfill-voided-by-task` 的人读读数（判定全在实现体里）。"""
    if not out.get("checked"):
        return ["[backfill-voided-by-task] 没查成（一个字节都没写）："] + [
            f"  - {one}" for one in (out.get("problems") or [])] + [
            f"  - {out.get('why') or '（没有理由）'}"]
    head = ("[backfill-voided-by-task] 已写盘" if out.get("applied")
            else "[backfill-voided-by-task] 试运行（没有写盘）")
    lines = [f"{head}：experiments {out.get('rows', 0)} 行，voided "
             f"{out.get('voided', 0)} 行，缺 `voided_by_task` {out.get('missing', 0)} 行"
             f" ⇒ 能补 {out.get('changes', 0)} / 判不了 "
             f"{len(out.get('unrepairable') or [])}"]
    lines.append("  继承链：" + " ← ".join(
        Path(one).name for one in (out.get("chain") or [])))
    for one in out.get("planned") or []:
        src = one.get("source") or {}
        lines.append(
            f"  - exp:{one['id']}  voided_by_task ← {one['task_id']}"
            f"（{Path(_text(src.get('workspace'))).name}#{src.get('seq')} @ "
            f"{src.get('ts')}，{src.get('note')!r}）"
            f"  voided_at={one.get('voided_at')} voided_by={one.get('voided_by')!r}")
    for one in out.get("unrepairable") or []:
        lines.append(f"  ! exp:{one['id']} 判不了：{one.get('why')}")
    if out.get("snapshot"):
        lines.append(f"  写入前快照：{out['snapshot']}")
    if out.get("ledger"):
        lines.append(f"  修复账：{out['ledger']}（已追加一行）")
    for one in out.get("problems") or []:
        lines.append(f"  ! {one}")
    return lines
