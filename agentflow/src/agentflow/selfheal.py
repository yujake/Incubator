# -*- coding: utf-8 -*-
"""启动自愈清扫：`start` / `--resume` 开局先把盘上的存量病态清一遍。

## 它治的四类病（2026-12-13，真机 `projects/my-research-4` 只读取证）

| 类 | 病 | 处置 | 复用的既有写口 |
|---|---|---|---|
| S1 | 未消的 `expects=work` 项挂在一条已经终态的任务名下 | 转交给最近的存活祖先（祖先链上没有活的就交给唯一的 M 顶趟） | `Conductor.reparent_item` + 开一条 message 板项叫醒 |
| S2 | 写权占用还挂在已经终态的任务/实例名下 | 转交同族活实例；没有才标无主 + 开义务 | `manuscripthandover.sweep_terminal_claims`（内部 `adopt_claim`） |
| S3 | 盘上有站得住的 fault，却没有对应的修复义务 | 开 `fix-defect@` 义务并叫醒能改的人 | `obligations.ensure_fix_defect` |
| S4 | `verdict=成立` 而 `manuscript` 空的 pending 签 | 按行上记着的载体回填（只补「记录载体 + 正文 sha 一致」那一档；候选唯一那一档自动钩子不替你挑） | `signcarrierrepair.repair_pending_carrier` |
| S5 | 继承依赖面里的未签概念（`bits.reviewed` 不为真） | 开「补良定义证明」工作项给 M，派 D/F 补稿送 V 审签；每次启动都跑、幂等 | `conductor.open_item`（`selfheal:concept-proof@<stmt>`） |

## 三态纪律

每一类都逐条给 `healed` / `unrepairable` / `nothing` 三态与理由：

- `healed`：这一趟真的改了（dry-run 时是"计划改"）；
- `unrepairable`：查成了、但这一条判不了（父不在台账 / 没有实例码 /
  缺陷行读不成 / 空载体有多份候选且记录不一致…）；
- `nothing`：查成了、这一条不需要动（已经在活任务名下 / 占用已释放 /
  修复义务已存在 / 已经带载体）。

### S4 在自动钩子里只写「记录载体」那一档（2026-12-14 改口径）

启动钩子（`sweep(auto=True)`）在 S4 上只写「行上记着的是哪一份稿、那份稿的正文 sha
就是这一行的正文 sha」这一档（`signcarrierrepair.TIER_RECORDED`）：那不是替人挑，是把
行上已经记着的事实读回来（同一份正文落在多份稿上时也读得回来 —— 记录本身就是那一份的
证据）。只有正文 sha、要靠它反推唯一一份稿的那一档（`TIER_UNIQUE`）不写：那一步是
推导，记 `planned`（类级仍记 `report_only`），要补就走显式入口
`repair --fix-pending-carrier --apply`。判不了（多份 / 零份 / 记录与正文矛盾）照记
`unrepairable`。

为什么这一档可以自动写（与 S1–S3 同一条理由）：它不产生任何新判断，只把这一行里已经有
的两个读数（`object_path` + `proof_sha256`）与盘上那份稿的正文 sha 对上一次；对不上就
一个字节都不写。改前一律 `report_only` 的代价在盘上看得见：一批「签在、载体格空」的行
把 B 的收录入口堵死，而没有任何角色有这一格的写口（D 到不了 V；V 的工具面按结构剥掉一切
写工具；E 到得了 V，但 V 那一侧仍然没有这一格的写口 —— 换谁去叫都一样）。

显式入口的 dry-run 对「候选唯一」那一档也记 `planned`（可定未写），只有真正写盘
（`--apply`）才记 `healed`；于是同一份盘上自动钩子与 CLI dry-run 的类级 `counts`
逐格一致。

### 读不成不是 nothing

台账 / 占用登记 / pending 目录读不出来时，这一类记 `checked=False`、类级 `state`
记 `unreadable` 并带理由；不许折成"没有要清的"。四类里只要有一类没查成，
`sweep()["checked"]` 就是假（它回答的是"四类是否都有结论"，不是"其余三类能不能
继续做"）；其余三类照跑、照写，顶层 `unreadable` 逐类点名是哪一类与为什么。
每一类自己的 `why` 会进 `reason` 与 `unreadable`，不再只剩一个空 `problems`。

## 顺序（以及为什么这么排）

1. 快照：`data/selfheal/<stamp>/` 里各留一份写前整文件（只记 sha 与相对路径）；
2. S1 死父项：先转交，再开叫醒项（转交是写口，叫醒是让收件人知道）；
3. S2 占用：按实例码释放（同一把锁、同一份 `runs/manuscript-claims.json`）；
4. S3 修复义务：`ensure_fix_defect` 幂等，已有同键项时只回 `existing`；
5. S4 空载体：自动钩子只写「记录载体」那一档，候选唯一那一档只列出来；显式入口交
   `repair_pending_carrier` 的 `all` 档（它自己快照、逐行回读、落修复账）；
6. 写后回读：S1 读 `parent_task_id`、S2 读 `released_at`、S3 读同键项；
7. 记账：`data/selfheal-ledger.jsonl` 追加一行（含四类计数、快照、问题）。

幂等：第二遍四类都不再有 `healed`（S4 的记录载体那一档补完就不再有它，候选唯一 / 判不了
仍在册，照实记 `planned` / `unrepairable`，不折成"没有"）。

## 关闭开关

`start` / `run-agent` 的 `--no-selfheal` 让调用方根本不进本模块 ——
一个字节都不写。`repair --selfheal --dry-run` 只读，快照 / 账 / 任何表都不落。

写文件一律 `open(..., newline="\\n")`。
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Mapping

from . import manuscriptclaims as _MC
from . import manuscriptids as _MID
from . import obligations as _OB
from . import schema as _S
from . import signcarrierrepair as _SCR
from .conductor import TERMINAL_STATUSES, UNFINISHED_STATUSES

#: 逐条三态。
HEALED = "healed"
UNREPAIRABLE = "unrepairable"
NOTHING = "nothing"
#: 类级第四态：这一类的判据源读不成（`checked=False`），不是「没有要清的」。
UNREADABLE = "unreadable"
#: 判得出该回填哪一份、但自动钩子这一档不写（候选唯一那一档）。
PLANNED = "planned"
#: S4 在自动钩子里的类级三态（不是 healed，也不是 unrepairable）。
REPORT_ONLY = "report_only"
#: S2 的第四档：查成了、确实没有同族活实例可接 ⇒ 标 orphaned 并开了义务（不是 healed）。
ORPHANED = "orphaned"

#: 写前快照的落点（只在工作区的 `data/` 下）。
SNAPSHOT_DIR = "data/selfheal"
#: 清扫账（每次真跑追加一行）。
LEDGER_REL = "data/selfheal-ledger.jsonl"

#: 四类的人读名字（CLI 与开场摘要共用一份）。
CLASS_TITLES: tuple[tuple[str, str], ...] = (
    ("S1", "死父未消项"),
    ("S2", "收工转交 / 无主"),
    ("S3", "缺陷未开义务"),
       ("S4", "空载体签"),
       ("S5", "继承未签概念需补证"),
   )


def _text(value: Any) -> str:
    return "" if value is None else str(value)


def _sha_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _write_lf(path: Path, text: str) -> None:
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def _read_json(path: Path) -> dict[str, Any]:
    try:
        got = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return dict(got) if isinstance(got, dict) else {}


def _snapshot(workspace: Path, rels: list[str], slot: str) -> dict[str, str]:
    """写前快照：每个文件整份留在 `data/selfheal/<stamp>/<slot>/`，返回 sha。"""
    out: dict[str, str] = {}
    dest_dir = workspace / SNAPSHOT_DIR / slot
    for rel in rels:
        path = workspace / rel
        if not path.is_file():
            continue
        payload = path.read_bytes()
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / Path(rel).name
        dest.write_bytes(payload)
        if dest.read_bytes() != payload:
            raise ValueError(f"快照写完回读不一致：{dest}")
        out[rel] = _sha_bytes(payload)
    return out


def _task_rows(store: Any) -> list[dict[str, Any]] | None:
    if store is None:
        return None
    try:
        return [dict(row) for row in store.rows("tasks")]
    except Exception:  # noqa: BLE001 —— 读不成由调用方记 checked=False
        return None


def _by_task(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {_text(r.get("task_id")): r for r in rows if _text(r.get("task_id"))}


def _is_board(row: Mapping[str, Any]) -> bool:
    return bool(_text(row.get("kind")))


def _is_terminal(row: Mapping[str, Any]) -> bool:
    return _text(row.get("status")) in TERMINAL_STATUSES


def _is_live(row: Mapping[str, Any]) -> bool:
    return _text(row.get("status")) in UNFINISHED_STATUSES


def _unique_top(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """这个工作区里那一行唯一的 M 顶趟（与 `conductor.unique_top_level_run` 同口径）。"""
    hits = [r for r in rows
            if _text(r.get("role")) == _S.CONDUCTOR_ROLE
            and not _text(r.get("parent_task_id"))
            and _text(r.get("action")) == "run"
            and _text(r.get("called_by")) == "user"
            and not _is_board(r)]
    hits.sort(key=lambda r: _text(r.get("started_at")))
    return dict(hits[0]) if hits else {}


def _nearest_living(by_id: Mapping[str, dict[str, Any]], parent_id: str,
                    root_id: str, current_id: str) -> tuple[str, str]:
    """从死父往上找最近的活祖先；都没有就退回唯一 M 顶趟。

    返回 `(目标台账号, 理由)`；空目标 = 这一条判不了。
    """
    seen: set[str] = set()
    pid = parent_id
    while pid and pid not in seen:
        seen.add(pid)
        row = by_id.get(pid) or {}
        if not _is_board(row) and _is_live(row):
            return pid, f"存活祖先 {pid}"
        if root_id and pid == root_id:
            return pid, f"唯一 M 顶趟 {pid}"
        pid = _text(row.get("parent_task_id"))
    if current_id and current_id in by_id:
        cur = by_id[current_id]
        if not _is_board(cur) and _is_live(cur):
            return current_id, f"本次在飞顶趟 {current_id}"
    if root_id and root_id in by_id:
        return root_id, f"唯一 M 顶趟 {root_id}（下一次启动会复活它）"
    return "", ""


def _wake(conductor: Any, rows: list[dict[str, Any]], *, target: str,
          item_id: str, old_parent: str, apply: bool) -> tuple[str, str]:
    """给收件人开一条 message 项（幂等键 `selfheal:dead-parent@<item>`）。"""
    key = f"selfheal:dead-parent@{item_id}"
    for row in rows:
        if (_is_board(row) and _text(row.get("input_key")) == key
                and _text(row.get("item_state")) != "done"):
            return _text(row.get("task_id")), ""
    if not apply:
        return "", ""
    target_row = next((r for r in rows if _text(r.get("task_id")) == target), {})
    depth = max(1, int(target_row.get("depth") or 1)) + 1
    try:
        mid = conductor.open_item(
            kind="message", role=_text(target_row.get("role")),
            expects="ack", action="message",
            summary=f"启动自愈转交：{item_id} 原挂在 {old_parent} 名下",
            called_by="selfheal", parent_task_id=target, depth=depth,
            input_key=key)
        body = (f"{item_id} 原来挂在已经终态的任务 {old_parent} 名下。启动自愈把它转交给"
                f" {target}；它仍然未收口，收口条件没有变。")
        _detail, problem = conductor.set_item_detail(mid, body)
    except Exception as exc:  # noqa: BLE001 —— 叫醒失败不改变转交已成立
        return "", f"叫醒项没开成（{type(exc).__name__}: {exc}）"
    return mid, problem


def _sweep_dead_parents(store: Any, conductor: Any, *, apply: bool,
                        current_id: str, stamp: str) -> dict[str, Any]:
    """S1：把死父项转交给最近的存活祖先（或唯一 M 顶趟）。"""
    out: dict[str, Any] = {"checked": True, "rows": [], "snapshot": {}}
    rows = _task_rows(store)
    if rows is None:
        out.update(checked=False,
                   why="`tasks` 读不出来 ⇒ S1 没查成（不是「没有死父项」）")
        return out
    if conductor is None:
        out.update(checked=False, why="没有 conductor ⇒ S1 转交不了（不是「没有死父项」）")
        return out
    if apply:
        try:
            out["snapshot"] = _snapshot(store_path(store), ["data/tasks.json"],
                                        f"{stamp}/s1")
        except (OSError, ValueError) as exc:
            out.update(checked=False, why=f"写前快照没落成 ⇒ S1 不写盘（{exc}）")
            return out
    by_id = _by_task(rows)
    root = _unique_top(rows)
    root_id = _text(root.get("task_id"))
    touched: list[dict[str, Any]] = []
    for row in rows:
        if (not _is_board(row) or _text(row.get("expects")) != "work"
                or _text(row.get("item_state")) == "done"):
            continue
        parent = _text(row.get("parent_task_id"))
        if not parent:
            continue
        prow = by_id.get(parent)
        if prow is None:
            out["rows"].append({"status": UNREPAIRABLE, "item_id": _text(row.get("task_id")),
                                "why": f"父 {parent} 不在台账里 ⇒ 这一条不猜收件人"})
            continue
        if not _is_terminal(prow):
            continue
        if parent == root_id:
            continue                      # 已经挂在唯一 M 顶趟名下：活的
        target, how = _nearest_living(by_id, parent, root_id, current_id)
        item_id = _text(row.get("task_id"))
        if not target:
            out["rows"].append({"status": UNREPAIRABLE, "item_id": item_id,
                                "why": "祖先链上没有存活任务、也没有唯一 M 顶趟"})
            continue
        if not apply:
            out["rows"].append({"status": HEALED, "item_id": item_id, "target": target,
                                "why": f"计划转交：{how}", "wake_item": ""})
            continue
        _text_msg, problem = conductor.reparent_item(
            item_id, to_task_id=target, by_task_id=current_id,
            why=f"selfheal:dead-parent:{parent}")
        if problem:
            out["rows"].append({"status": UNREPAIRABLE, "item_id": item_id,
                                "why": f"转交被拒（{problem}）"})
            continue
        wake_id, wake_problem = _wake(conductor, rows, target=target, item_id=item_id,
                                      old_parent=parent, apply=apply)
        entry = {"status": HEALED, "item_id": item_id, "target": target,
                 "why": f"已转交：{how}", "wake_item": wake_id}
        if wake_problem:
            entry.update(status=UNREPAIRABLE, why=f"转交成功，但{wake_problem}")
        out["rows"].append(entry)
        touched.append(entry)
    out["write_count"] = len(touched)
    out["readback"] = _readback_dead_parents(store, touched)
    if out["readback"]:
        out["checked"] = False
    return out


def _readback_dead_parents(store: Any, touched: list[dict[str, Any]]) -> list[str]:
    """写后回读：每一条真的换到目标名下了没有。"""
    rows = _task_rows(store)
    if rows is None:
        return ["S1 写后回读没查成：`tasks` 读不出来"]
    by_id = _by_task(rows)
    problems: list[str] = []
    for one in touched:
        if one.get("status") != HEALED:
            continue
        row = by_id.get(_text(one.get("item_id"))) or {}
        if _text(row.get("parent_task_id")) != _text(one.get("target")):
            problems.append(f"S1 {one.get('item_id')} 回读的父不是 {one.get('target')}")
    return problems


def _sweep_claims(store: Any, conductor: Any, *, apply: bool,
                  stamp: str) -> dict[str, Any]:
    """S2：把终态持有者的写权转交同族活实例（判定与读数在 `manuscripthandover`）。"""
    from . import manuscripthandover as _MH

    workspace = store_path(store)
    out: dict[str, Any] = {"checked": True, "rows": [], "snapshot": {},
                           "handed_over": [], "orphaned": []}
    if apply:
        try:
            out["snapshot"] = _snapshot(workspace, ["runs/manuscript-claims.json"],
                                        f"{stamp}/s2")
        except (OSError, ValueError) as exc:
            out.update(checked=False, why=f"写前快照没落成 ⇒ S2 不写盘（{exc}）")
            return out
    got = _MH.sweep_terminal_claims(workspace, store=store, conductor=conductor,
                                    apply=apply)
    out.update(got)
    return out


def _fix_item_keys(rows: list[dict[str, Any]]) -> set[str]:
    """板上属于修复义务族的键（原族 `fix-defect@` 与重开族 `fix-reopen@` 同认）。"""
    return {_text(r.get("input_key")) for r in rows
            if _is_board(r) and _OB.is_fix_key(_text(r.get("input_key")))}


def _sweep_faults(store: Any, conductor: Any, root: Path, *, apply: bool,
                  stamp: str) -> dict[str, Any]:
    """S3：给站得住的 fault 补开修复义务（`ensure_fix_defect` 幂等）。"""
    out: dict[str, Any] = {"checked": True, "rows": [], "snapshot": {}}
    faults, problems = _OB._standing_fault_rows(root)
    if problems and not faults:
        out.update(checked=False, why="缺陷台账读不成 ⇒ S3 没查成（不是「没有缺陷」）")
        return out
    rows = _task_rows(store)
    if rows is None:
        out.update(checked=False, why="`tasks` 读不出来 ⇒ S3 判不了义务开没开")
        return out
    if apply:
        try:
            out["snapshot"] = _snapshot(root, ["data/tasks.json"], f"{stamp}/s3")
        except (OSError, ValueError) as exc:
            out.update(checked=False, why=f"写前快照没落成 ⇒ S3 不写盘（{exc}）")
            return out
    existing = _fix_item_keys(rows)
    seen: set[str] = set()
    opened: list[dict[str, Any]] = []
    for one in faults:
        key = _OB.fix_key(one["label"], one["sha"])
        if key in seen:
            continue
        seen.add(key)
        if key in existing:
            out["rows"].append({"status": NOTHING, "key": key,
                                "why": f"同键的修复义务已存在（{one['label']}）"})
            continue
        if not apply:
            # 试运行也要与 `ensure_fix_defect` 的早退三档同口径：命题已终态、
            # 或者已经有更新的干净「成立」⇒ 这一条不该开义务（不是"判不了"）。
            term = _OB.statement_terminal(store, _text(one["sid"]))
            if term.get("checked") and term.get("terminal"):
                out["rows"].append({"status": NOTHING, "key": key,
                                    "why": f"命题已终态 ⇒ 不开义务（{term.get('why')}）"})
                continue
            cleared = _OB.resubmit_cleared(root=root, label=one["label"],
                                           proof_sha=one["sha"])
            if cleared.get("checked") and cleared.get("cleared"):
                out["rows"].append({"status": NOTHING, "key": key,
                                    "why": f"义务已清（{cleared.get('why')}）"})
                continue
            out["rows"].append({"status": HEALED, "key": key,
                                "why": f"计划开义务：{one['label']}"})
            continue
        got = _OB.ensure_fix_defect(
            store=store, root=root, label=one["label"],
            verification_id=one["vid"],
            detail={"verification_id": one["vid"], "proof_sha256": one["sha"],
                    "defect_step": one["defect_step"], "fault_kind": one["fault_kind"],
                    "manuscript": one["manuscript"], "ledger": one["ledger"],
                    "at": one["at"], "findings": one["findings"],
                    "first_finding": one["first_finding"]},
            at=one["at"])
        state = _text(got.get("state"))
        why = _text(got.get("reason")) or state
        if state in ("opened", "existing", "cleared", "closed"):
            out["rows"].append({"status": HEALED if state == "opened" else NOTHING,
                                "key": key, "item_id": _text(got.get("item_id")),
                                "why": why})
            if state == "opened":
                opened.append({"key": key, "item_id": _text(got.get("item_id"))})
        elif state == "skipped" and ("终态" in why or "不再欠" in why):
            out["rows"].append({"status": NOTHING, "key": key, "why": why})
        else:
            out["rows"].append({"status": UNREPAIRABLE, "key": key, "why": why})
    if opened:
        out["readback"] = _readback_faults(store, opened)
        if out["readback"]:
            out["checked"] = False
    out["write_count"] = len(opened)
    return out


def _readback_faults(store: Any, opened: list[dict[str, Any]]) -> list[str]:
    rows = _task_rows(store)
    if rows is None:
        return ["S3 写后回读没查成：`tasks` 读不出来"]
    have = _fix_item_keys(rows)
    return [f"S3 {one['key']} 回读没有对应的修复义务" for one in opened
            if one["key"] not in have]


def _sweep_carriers(root: Path, *, apply: bool,
                    auto: bool = False) -> dict[str, Any]:
    """S4：空载体签（判定与落盘全在 `signcarrierrepair`）。

    `auto=True` 是启动钩子那一档：`scope="recorded"` —— 只写「记录载体 + 正文 sha
    一致」那一档；候选唯一那一档记 `planned`（类级 `report_only`），一个字节都不写。
    显式入口（`auto=False`）走 `scope="all"`：两档都补。

    `apply=False` 时两档都只判定，一个字节都不写。
    """
    scope = _SCR.SCOPE_RECORDED if auto else _SCR.SCOPE_ALL
    got = _SCR.repair_pending_carrier(root, apply=bool(apply), scope=scope)
    out: dict[str, Any] = {"checked": bool(got.get("checked")), "rows": [],
                           "snapshot": {}, "empty": int(got.get("empty") or 0),
                           "auto": bool(auto), "scope": scope,
                           "report_only": bool(auto)}
    if not out["checked"]:
        out.update(why=_text(got.get("why")) or "pending 台账读不出来")
        return out
    written = set(_text(x) for x in (got.get("written") or []))
    for one in got.get("planned") or []:
        vid = _text(one.get("verification_id"))
        wrote = vid in written
        # 候选唯一那一档在没真写（dry-run / 自动钩子）时记 `planned`（可定未写）：
        # 这样同一份盘上自动钩子与 CLI dry-run 的类级 counts 逐格一致；真写
        # （显式 --apply）之后才是 healed。记录载体那一档照旧按「计划回填 / 已回填」。
        unique_deferred = (not wrote
                           and _text(one.get("tier")) == _SCR.TIER_UNIQUE)
        out["rows"].append({
            "status": PLANNED if unique_deferred else HEALED,
            "verification_id": vid,
            "manuscript": _text(one.get("manuscript")),
            "why": (f"已回填（{one.get('why')}）" if wrote
                    else f"计划回填（{one.get('why')}）")})
    for one in got.get("deferred") or []:
        out["rows"].append({"status": PLANNED,
                            "verification_id": _text(one.get("verification_id")),
                            "manuscript": _text(one.get("manuscript")),
                            "why": _text(one.get("why"))})
    for one in got.get("unrepairable") or []:
        if one.get("tier") == _SCR.TIER_UNIQUE:
            continue   # 已经在 deferred 里念过（同一行不重复计数）
        out["rows"].append({"status": UNREPAIRABLE,
                            "verification_id": _text(one.get("verification_id")),
                            "why": _text(one.get("why"))})
    if not got.get("planned") and not got.get("unrepairable"):
        out["rows"].append({"status": NOTHING, "why": "没有空载体的「成立」签"})
    out["snapshot"] = _text(got.get("snapshot"))
    out["ledger"] = _text(got.get("ledger"))
    out["write_count"] = len(written)
    if got.get("problems"):
        out["checked"] = False
        out["problems"] = [str(x) for x in (got.get("problems") or [])]
    return out


def _sweep_concept_proofs(store: Any, conductor: Any, root: Path, *, apply: bool,
                          stamp: str) -> dict[str, Any]:
    """S5：继承依赖面里的未签概念 ⇒ 开「补良定义证明」工作项给 M（幂等）。

    继承筛选只保留两类概念：`bits.reviewed=true` 的好概念；以及被继承命题的
    依赖面点到、但还没审的未签概念（不保留它依赖面就悬空）。后者不能当已审资产
    用，必须每次启动时被自愈认出来、派回补证。扫描目标工作区所有 active 且
    `bits.reviewed` 不为真的非命题行；每行一条 `selfheal:concept-proof@<stmt>`。
    """
    out: dict[str, Any] = {"checked": True, "rows": [], "snapshot": {}}
    try:
        statements = [dict(r) for r in store.rows("statements")]
    except Exception as exc:  # noqa: BLE001
        return {"checked": False, "rows": [], "snapshot": {},
                "why": f"`statements` 读不出来 ⇒ S5 没查成（不是「没有未签概念」）：{exc}"}
    tasks = _task_rows(store)
    if tasks is None:
        return {"checked": False, "rows": [], "snapshot": {},
                "why": "`tasks` 读不出来 ⇒ S5 判不了工作项开没开 / 叫谁"}
    nonprop = set(_S.STATEMENT_NON_PROPOSITION_KINDS)
    need = [row for row in statements
            if _text(row.get("kind")) in nonprop
            and _text(row.get("status")) == "active"
            and not bool((row.get("bits") or {}).get("reviewed"))]
    if not need:
        out["rows"].append({"status": NOTHING, "why": "没有未签的 active 概念"})
        return out
    top = _unique_top(tasks)
    top_id = _text(top.get("task_id"))
    if not top_id:
        for row in need:
            out["rows"].append({"status": UNREPAIRABLE, "stmt_id": _text(row.get("stmt_id")),
                                "why": "没有唯一 M 顶趟 ⇒ 补证工作项不知道派给谁"})
        return out
    if apply:
        try:
            out["snapshot"] = _snapshot(root, ["data/statements.json", "data/tasks.json"],
                                        f"{stamp}/s5")
        except (OSError, ValueError) as exc:
            return {"checked": False, "rows": [], "snapshot": {},
                    "why": f"写前快照没落成 ⇒ S5 不写盘（{exc}）"}
    existing = {_text(r.get("input_key")) for r in tasks
                if _is_board(r) and _text(r.get("item_state")) != "done"}
    opened: list[str] = []
    for row in need:
        sid = _text(row.get("stmt_id"))
        label = _text(row.get("label"))
        key = f"selfheal:concept-proof@{sid}"
        if key in existing:
            out["rows"].append({"status": NOTHING, "stmt_id": sid, "key": key,
                                "why": "同键的补证工作项已在板上"})
            continue
        if not apply:
            out["rows"].append({"status": HEALED, "stmt_id": sid, "key": key,
                                "why": f"计划开补证工作项：stmt:{sid}（{label}）"})
            continue
        if conductor is None:
            out["rows"].append({"status": UNREPAIRABLE, "stmt_id": sid, "key": key,
                                "why": "这一趟没有 conductor ⇒ 工作项开不了"})
            continue
        try:
            mid = conductor.open_item(
                kind="notice", role=_text(top.get("role")) or "M", expects="work",
                action="notice",
                summary=f"继承依赖面未签概念需补证：stmt:{sid}（{label}）",
                called_by="selfheal", parent_task_id=top_id,
                depth=max(1, int(top.get("depth") or 1)) + 1, input_key=key)
            body = (
                f"概念 stmt:{sid}（{label}）是继承来的未签概念（bits.reviewed 不为真），"
                "处在一个被继承命题的依赖面上 → 必须补良定义证明。请派 D/F 补稿并送 V "
                "审签/审核（审过之后把这一行的 bits.reviewed 走正规写口置真）；"
                "未清之前这条义务保持打开（每次启动自愈都会再检查，不重复开项）。")
            _detail, problem = conductor.set_item_detail(mid, body)
            if problem:
                out["rows"].append({"status": UNREPAIRABLE, "stmt_id": sid, "key": key,
                                    "item_id": mid, "why": problem})
            else:
                opened.append(key)
                out["rows"].append({"status": HEALED, "stmt_id": sid, "key": key,
                                    "item_id": mid,
                                    "why": f"已开补证工作项 {mid}（M 派 D/F 补稿送 V）"})
        except Exception as exc:  # noqa: BLE001
            out["rows"].append({"status": UNREPAIRABLE, "stmt_id": sid, "key": key,
                                "why": f"补证工作项没开成（{type(exc).__name__}: {exc}）"})
    if opened:
        after = _task_rows(store) or []
        have = {_text(r.get("input_key")) for r in after if _is_board(r)}
        bad = [key for key in opened if key not in have]
        if bad:
            out["checked"] = False
            out["why"] = f"S5 写后回读找不到刚开的项：{bad}"
    out["write_count"] = len(opened)
    return out


def _summary(name: str, rows: list[dict[str, Any]], *,
                state: str = "") -> dict[str, Any]:
    """一类的读数：`counts` 逐态计数 + 类级三态（`state` 可由调用方钉住）。"""
    counts = {HEALED: 0, UNREPAIRABLE: 0, NOTHING: 0, ORPHANED: 0}
    for one in rows:
        counts[one["status"]] = counts.get(one["status"], 0) + 1
    state = state or (HEALED if counts[HEALED] else
                      ORPHANED if counts[ORPHANED] else
                      UNREPAIRABLE if counts[UNREPAIRABLE] else
                      REPORT_ONLY if counts.get(PLANNED) else NOTHING)
    return {"class": name, "state": state, "counts": counts, "rows": rows}


def store_path(store: Any) -> Path:
    """`store` 的工作区根（没有 store 的调用方不该走到这里）。"""
    return Path(str(getattr(store, "root", ""))).expanduser().resolve()


def _append_ledger(workspace: Path, entry: Mapping[str, Any]) -> str:
    path = workspace / LEDGER_REL
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(dict(entry), ensure_ascii=False, sort_keys=True,
                            default=str) + "\n")
    return LEDGER_REL


def sweep(root: str | Path, *, store: Any = None, conductor: Any = None,
          apply: bool = False, current_task_id: str = "",
          stamp: str = "", auto: bool = False) -> dict[str, Any]:
    """跑一遍四类清扫。`apply=False` 时只读（不写快照 / 账 / 任何表）。

    `auto=True` 是启动钩子那一档：S1–S3 照写，S4 只写「记录载体」那一档
    （`scope="recorded"`；候选唯一那一档记 `planned`、类级记 `report_only` —— 见模块
    docstring 那一节）。

    返回 `{checked, applied, root, classes, counts, snapshot, ledger, problems,
    unreadable, reason, summary}`。`classes` 是四个 `{class, state, counts, rows}`；
    某一类读不成时它自己的 `state` 记 `unreadable`、并在顶层 `unreadable` 里点名
    是哪一类与为什么（其余三类照跑，`counts` 照留）。
    """
    workspace = Path(str(root or "")).expanduser().resolve()
    out: dict[str, Any] = {"checked": True, "applied": False, "root": str(workspace),
                           "classes": [], "counts": {}, "snapshot": {}, "ledger": "",
                           "problems": [], "unreadable": [], "reason": "", "summary": ""}
    if store is None:
        out.update(checked=False, reason="没有 store ⇒ 清扫没跑（不是「没有病态」）")
        return out
    stamp_now = str(stamp or _S.now_iso().replace(":", "").replace("+", "_"))
    classes: list[dict[str, Any]] = []
    try:
        s1 = _sweep_dead_parents(store, conductor, apply=apply,
                                 current_id=current_task_id, stamp=stamp_now)
    except Exception as exc:  # noqa: BLE001 —— 一类抛了不带走其余三类
        s1 = {"checked": False, "rows": [], "why": f"S1 抛了（{type(exc).__name__}: {exc}）"}
    classes.append(_summary("S1", list(s1.get("rows") or [])))
    classes[-1]["checked"] = bool(s1.get("checked"))
    classes[-1]["why"] = _text(s1.get("why"))
    classes[-1]["snapshot"] = s1.get("snapshot") or {}
    classes[-1]["readback"] = list(s1.get("readback") or [])
    classes[-1]["write_count"] = int(s1.get("write_count") or 0)
    try:
        s2 = _sweep_claims(store, conductor, apply=apply, stamp=stamp_now)
    except Exception as exc:  # noqa: BLE001
        s2 = {"checked": False, "rows": [], "why": f"S2 抛了（{type(exc).__name__}: {exc}）"}
    classes.append(_summary("S2", list(s2.get("rows") or [])))
    classes[-1]["checked"] = bool(s2.get("checked"))
    classes[-1]["why"] = _text(s2.get("why"))
    classes[-1]["snapshot"] = s2.get("snapshot") or {}
    classes[-1]["readback"] = list(s2.get("readback") or [])
    classes[-1]["write_count"] = int(s2.get("write_count") or 0)
    classes[-1]["handed_over"] = list(s2.get("handed_over") or [])
    classes[-1]["orphaned"] = list(s2.get("orphaned") or [])
    # ---- adoptable：S2/S4 共用的只读一格（只报告，不自动认领） -----------------
    _adopt = {"checked": bool(s2.get("adoptable_checked", True)),
              "rows": list(s2.get("adoptable") or [])}
    classes[-1]["adoptable"] = list(_adopt.get("rows") or [])
    classes[-1]["adoptable_checked"] = bool(_adopt.get("checked"))
    try:
        s3 = _sweep_faults(store, conductor, workspace, apply=apply, stamp=stamp_now)
    except Exception as exc:  # noqa: BLE001
        s3 = {"checked": False, "rows": [], "why": f"S3 抛了（{type(exc).__name__}: {exc}）"}
    classes.append(_summary("S3", list(s3.get("rows") or [])))
    classes[-1]["checked"] = bool(s3.get("checked"))
    classes[-1]["why"] = _text(s3.get("why"))
    classes[-1]["snapshot"] = s3.get("snapshot") or {}
    classes[-1]["readback"] = list(s3.get("readback") or [])
    classes[-1]["write_count"] = int(s3.get("write_count") or 0)
    try:
        s4 = _sweep_carriers(workspace, apply=apply, auto=bool(auto))
    except Exception as exc:  # noqa: BLE001
        s4 = {"checked": False, "rows": [], "why": f"S4 抛了（{type(exc).__name__}: {exc}）"}
    s4_rows = list(s4.get("rows") or [])
    # 类级三态：这一趟真写了（`healed`）就是 healed；只有记下来的（候选唯一 / 判不了）
    # 又走的是自动钩子那一档 ⇒ `report_only`；两样都没有 ⇒ `nothing`。
    classes.append(_summary(
        "S4", s4_rows,
        state=(REPORT_ONLY if (bool(s4.get("report_only"))
                               and not any(one["status"] == HEALED for one in s4_rows)
                               and any(one["status"] in (PLANNED, UNREPAIRABLE)
                                       for one in s4_rows)) else "")))
    classes[-1]["scope"] = _text(s4.get("scope"))
    classes[-1]["checked"] = bool(s4.get("checked"))
    classes[-1]["why"] = _text(s4.get("why"))
    classes[-1]["snapshot"] = {"pending": s4.get("snapshot") or ""}
    classes[-1]["ledger"] = _text(s4.get("ledger"))
    classes[-1]["readback"] = []
    classes[-1]["write_count"] = int(s4.get("write_count") or 0)
    classes[-1]["problems"] = list(s4.get("problems") or [])
    # adoptable 与 S2 同一份读数：S4 的空载体若指向一份无主的稿，这一格是它的去路。
    classes[-1]["adoptable"] = list(_adopt.get("rows") or [])
    classes[-1]["adoptable_checked"] = bool(_adopt.get("checked"))
    try:
        s5 = _sweep_concept_proofs(store, conductor, workspace, apply=apply,
                                   stamp=stamp_now)
    except Exception as exc:  # noqa: BLE001
        s5 = {"checked": False, "rows": [], "why": f"S5 抛了（{type(exc).__name__}: {exc}）"}
    classes.append(_summary("S5", list(s5.get("rows") or [])))
    classes[-1]["checked"] = bool(s5.get("checked"))
    classes[-1]["why"] = _text(s5.get("why"))
    classes[-1]["snapshot"] = s5.get("snapshot") or {}
    classes[-1]["readback"] = []
    classes[-1]["write_count"] = int(s5.get("write_count") or 0)
    for c in classes:
        if not c.get("checked"):
            c["state"] = UNREADABLE
    out["classes"] = classes
    out["checked"] = all(c["checked"] for c in classes)
    out["unreadable"] = [
        {"class": c["class"],
         "why": _text(c.get("why")) or "这一类的读数没给理由"}
        for c in classes if not c.get("checked")
    ]
    out["counts"] = {c["class"]: c["counts"] for c in classes}
    out["adoptable"] = list(_adopt.get("rows") or [])
    for c in classes:
        for problem in (c.get("readback") or []):
            out["problems"].append(str(problem))
        for problem in (c.get("problems") or []):
            out["problems"].append(str(problem))
        if c.get("snapshot"):
            out["snapshot"][c["class"]] = c["snapshot"]
    out["applied"] = bool(apply)
    out["reason"] = _reason(classes, out["checked"])
    out["summary"] = summary_line(out)
    if apply and any(c["counts"][HEALED] for c in classes):
        out["ledger"] = _append_ledger(workspace, {
            "at": _S.now_iso(), "root": str(workspace), "command": "selfheal",
            "current_task_id": str(current_task_id or ""),
            "classes": [{"class": c["class"], "state": c["state"],
                         "counts": c["counts"],
                         "snapshot": c.get("snapshot"),
                         "why": c.get("why")} for c in classes],
            "problems": out["problems"],
        })
    return out


def _reason(classes: list[dict[str, Any]], checked: bool) -> str:
    """一句话理由：逐类读数；没查成的类逐类点名（哪一类 + 为什么）。

    `checked=False` 时只念「有一类没查成」是说不清是哪一类的（真机 2026-12-14
    18:30 的起跑钩正是这一行 + 空 `problems`）：所以头一句就把每一类的名字与
    它自己的 `why` 原样写出来，计数照旧逐类保留。
    """
    parts = []
    for c in classes:
        counts = c["counts"]
        if c.get("state") == REPORT_ONLY:
            parts.append(f"{c['class']} 可定未写 {counts.get(PLANNED, 0)}"
                         f" / 判不了 {counts[UNREPAIRABLE]}")
            continue
        if c["class"] == "S2":
            parts.append(f"S2 转交 {counts[HEALED]} / 无主 {counts.get(ORPHANED, 0)}"
                         f" / 判不了 {counts[UNREPAIRABLE]}"
                         f" / 无 {counts[NOTHING]}")
            continue
        if c["class"] == "S4" and counts.get(PLANNED, 0):
            parts.append(f"S4 清 {counts[HEALED]} / 可定未写 {counts[PLANNED]}"
                         f" / 判不了 {counts[UNREPAIRABLE]} / 无 {counts[NOTHING]}")
            continue
        parts.append(f"{c['class']} 清 {counts[HEALED]} / 判不了 {counts[UNREPAIRABLE]}"
                     f" / 无 {counts[NOTHING]}")
    bad = [c for c in classes if not c.get("checked")]
    if bad:
        head = "启动自愈有 %d 类没查成（%s）" % (
            len(bad),
            "；".join(f"{c['class']}：{_text(c.get('why')) or '没给理由'}"
                      for c in bad))
    else:
        head = "启动自愈已跑" if checked else "启动自愈有一类没查成"
    return head + "：" + "；".join(parts)


def summary_line(out: Mapping[str, Any]) -> str:
    """给 M 的开场摘要那一行（四类计数，一句话）。

    S4 在自动钩子里只写记录载体那一档：这一句要能让人读出「N 行空载体：可定未写 X
    / 判不了 Y」，而不是把它折成"清了 0 条"或"不需要动"。
    """
    classes = list(out.get("classes") or [])
    if not classes:
        return _text(out.get("reason"))
    healed = [c for c in classes if c["counts"][HEALED]]
    bad = [c for c in classes if c["counts"][UNREPAIRABLE]]
    orphaned = [c for c in classes if c["counts"].get(ORPHANED)]
    reported = [c for c in classes if c.get("state") == REPORT_ONLY]
    unreadable = [c for c in classes if not c.get("checked")]
    planned = [c for c in classes if c["counts"].get(PLANNED)]
    if (not healed and not bad and not orphaned and not reported
            and not unreadable and not planned):
        return "（这一趟启动没有需要清扫的存量病态）"
    parts = []
    for c in classes:
        if c["class"] == "S2" and c["counts"][HEALED]:
            parts.append(f"S2 转交 {c['counts'][HEALED]} 条")
        elif c["counts"][HEALED]:
            parts.append(f"{c['class']} 清了 {c['counts'][HEALED]} 条")
    for c in classes:
        if c["counts"].get(ORPHANED):
            parts.append(f"{c['class']} 无主 {c['counts'][ORPHANED]} 条（已开义务）")
    adoptable = sum(len(c.get("adoptable") or []) for c in classes
                    if c["class"] == "S2")
    if adoptable:
        parts.append(f"可接手 {adoptable} 份（adoptable，不自动认领）")
    for c in classes:
        if c.get("state") == REPORT_ONLY:
            planned = int(c["counts"].get(PLANNED) or 0)
            missing = int(c["counts"][UNREPAIRABLE] or 0)
            parts.append(f"{c['class']} 只报告 {planned + missing} 行空载体"
                         f"（可定未写 {planned} / 判不了 {missing}）")
        elif c["counts"][UNREPAIRABLE]:
            parts.append(f"{c['class']} 判不了 {c['counts'][UNREPAIRABLE]} 条")
    for c in classes:
        if (c["class"] == "S4" and c.get("state") != REPORT_ONLY
                and c["counts"].get(PLANNED)):
            parts.append(f"S4 可定未写 {c['counts'][PLANNED]} 条")
    for c in unreadable:
        parts.append(f"{c['class']} 没查成（{_text(c.get('why')) or '没给理由'}）")
    return "本次启动自愈：" + "、".join(parts)


def lines(out: Mapping[str, Any]) -> list[str]:
    """`repair --selfheal` 命令的人读读数。"""
    head = ("[repair --selfheal] 已写盘" if out.get("applied")
            else "[repair --selfheal] 试运行（没有写盘）")
    rows = [f"{head}：{out.get('reason') or '没有读数'}"]
    for c in out.get("classes") or []:
        title = dict(CLASS_TITLES).get(c["class"], c["class"])
        mark = "" if c.get("checked") else "（没查成）"
        if c.get("state") == REPORT_ONLY:
            rows.append(f"  {c['class']} {title}{mark}：可定未写 "
                        f"{c['counts'].get(PLANNED, 0)} / 判不了 {c['counts'][UNREPAIRABLE]}"
                        "（自动钩子只写记录载体那一档；候选唯一那一档走 "
                        "`repair --fix-pending-carrier --apply`）")
        else:
            rows.append(f"  {c['class']} {title}{mark}：清 {c['counts'][HEALED]} / "
                        f"判不了 {c['counts'][UNREPAIRABLE]} / 无 {c['counts'][NOTHING]}")
        for one in (c.get("rows") or [])[:8]:
            who = one.get("item_id") or one.get("rel") or one.get("verification_id") or one.get("key")
            rows.append(f"    - [{one['status']}] {who}：{one.get('why') or ''}")
        if len(c.get("rows") or []) > 8:
            rows.append(f"    …另 {len(c['rows']) - 8} 条（--json 看全量）")
        if c.get("why"):
            rows.append(f"    ! {c['why']}")
        for problem in (c.get("readback") or []):
            rows.append(f"    ! {problem}")
    if out.get("snapshot"):
        got = out["snapshot"]
        stamp = ""
        for _cls, one in got.items():
            if isinstance(one, Mapping) and one:
                stamp = next((str(Path(rel).parent.name) for rel in one
                              if rel != "pending"), "")
                if stamp:
                    break
        if stamp:
            rows.append(f"  写入前快照：{SNAPSHOT_DIR}/{stamp}/（S1/S2/S3 各一份）")
        pending = [v for v in got.values()
                   if isinstance(v, Mapping) and v.get("pending")]
        if pending:
            rows.append(f"  S4 快照：{pending[0].get('pending')}（pending-carrier 自己的）")
    if out.get("ledger"):
        rows.append(f"  清扫账：{out['ledger']}（已追加一行）")
    for problem in (out.get("problems") or [])[:8]:
        rows.append(f"  ! {problem}")
    return rows
