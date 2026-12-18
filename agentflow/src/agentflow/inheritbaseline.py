# -*- coding: utf-8 -*-
"""继承基线（决策 11）：落盘辅助 + 旧继承工作区的一次性基线补录（`repair`）。

## 两类读者

1. `inherit_land.write_plan` 在事务提交前调这里的几个辅助：
   - `prepare_staged_files` / `staged_collisions`：把要搬的文件字节算好、撞车先判；
   - `baseline_table_keys`：给 `tx.declare_baseline` 的 5 张表主键全集；
   - `capture_landing_pre_state` / `rollback_landing`：任何一步失败时把表 / counters /
     文件 / 旁支账本 / 继承台账恢复回本趟开始前（核心体检 #2 的半状态）；
   - `committed_baseline_count`：判断锚点是否已进完整批次（已提交 ⇒ 不回滚，日志是事实来源）；
   - `ledger_view_for`：继承台账的那份视图。
2. 旧继承工作区的补录（`backfill_inherit_baseline`）：
   旧版继承在落盘后把 `events.jsonl` 截空，于是继承行与手稿族 / `formal` 计数器只存在于
   快照里，`rebuild` 会把它们清掉。`rebuild` 对这种工作区的护栏是"受控拒"；本模块给出
那条显式修复正路：把当前快照的 5 张表行、重放里多出来的键的删除事件、以及一条
`inherit_baseline` 锚点组成一个提交批次追进日志（不改任何表 / counters —— 快照
   就是真身）。缺省干跑；`--apply` 前先在临时副本上把"追加这批事件后的日志"完整重放一遍，
   预演不过就不写。

## 不变量

- 补录只追加事件，不截断、不改写历史；锚点声明的是当前离线快照的主键集与 counters。
- counters 以锚点为准：快照 counters 与重放折出的取 `max`（只抬不降、不烧号、不撞号），
  手稿族 / `formal` 等号段由此恢复。
- 预演与真跑共用同一套重放内核（`Store.rebuild` 在临时副本上跑），"预演说会怎样"与
  "真跑后 rebuild 会怎样"不可能分家。
"""
from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
from pathlib import Path
from typing import Any, Iterable, Mapping

from . import schema as S
from . import inherit_signers as SIGNS
from .inherit_closure import INHERIT_TABLES
from .inherit_renumber import _family_and_id, rewrite_manuscript_bytes
from .secretary_ledger import NONTRIVIALITY_LEDGER, SECRETARY_DIR
from .store import (INHERIT_BASELINE_OP, INHERIT_LEDGER_NAME, Store, StoreError,
                    _MOVED_TABLES)

#: 继承落盘会动到的运行时文件（与表事务同一失败域：任一写失败就整笔回滚）。
CLAIMS_REL = "runs/manuscript-claims.json"
ARTIFACTS_REL = "ARTIFACTS.jsonl"
#: 签索引（派生归档，搬完文件后由 `vsigns.rebuild_index` 重建）。
SIGN_INDEX_REL = "out/vsigns/issued.json"
#: 档位台账（跟着命题搬；常量与 `inherit_land.TIER_LEDGER_REL` 同一句）。
TIER_LEDGER_REL: str = "/".join(SECRETARY_DIR) + "/" + NONTRIVIALITY_LEDGER
_LANDING_SIDE_RELS: tuple[str, ...] = (CLAIMS_REL, TIER_LEDGER_REL,
                                       SIGN_INDEX_REL, ARTIFACTS_REL)


# ---------------------------------------------------------------- 落盘辅助
def rewritten_per_row(rel: str) -> bool:
    """这一份文件的字节由"逐行重写"那一段给（不是原样复制）⇒ 不在这里原样搬。"""
    if rel.startswith("verifications/pending/") and rel.endswith(".jsonl"):
        return True
    if rel.startswith("verifications/") and rel.endswith(".jsonl") \
            and "/pending/" not in rel:
        return True
    return (rel.startswith("out/vsigns/") and rel.endswith(".json")
            and not rel.endswith("issued.json"))


def prepare_staged_files(*, copied_source: Mapping[str, str],
                         prior_files: Mapping[str, Any], source: Path, work: Path,
                         ms_maps: Mapping[str, Any], rel_map: Mapping[str, str],
                         id_maps: Mapping[str, Mapping[str, str]]
                         ) -> tuple[dict[str, bytes], dict[str, str], dict[str, int]]:
    """把要搬的普通文件（稿、程序、日志等）的字节先算好放进内存（只算，不写盘）。"""
    staged: dict[str, bytes] = {}
    copied_sha: dict[str, str] = {}
    copied_sizes: dict[str, int] = {}
    for rel, dest_rel in copied_source.items():
        source_path = source / rel
        if not source_path.is_file():
            continue
        if rel in prior_files:
            # 上一次继承已经搬过：不重搬（源字节里的稿头还是旧号）；
            # 但行的 `manuscript_sha256` 要的是目标盘上那一份的 sha。
            existing = work / dest_rel
            if existing.is_file():
                data = existing.read_bytes()
                copied_sha[dest_rel] = hashlib.sha256(data).hexdigest()
                copied_sizes[dest_rel] = len(data)
            continue
        if rewritten_per_row(rel):
            continue        # 逐行重写的那一段按 `dest_rel` 落盘
        family, old_id = _family_and_id(rel)
        if family and dest_rel.startswith("manuscripts/"):
            new_id = str((ms_maps.get(family) or {}).get(old_id, old_id))
            # 2026-12-18 L2：继承件的 `- 产出者：` 写成源工作区名（与签者格同形：
            # `source-workspace:<源工作区名>`），避免源工作区的绝对码 / 名册名与目标
            # 工作区撞号。`copied_sha` 在下面按改写后字节现算 ⇒ 文件字节 sha 跟随。
            data = rewrite_manuscript_bytes(source_path.read_bytes(), old_id=old_id,
                                            new_id=new_id, rel_map=rel_map,
                                            id_maps=id_maps,
                                            producer_label=SIGNS.source_label(source))
        else:
            data = source_path.read_bytes()
        staged[dest_rel] = data
        copied_sha[dest_rel] = hashlib.sha256(data).hexdigest()
        copied_sizes[dest_rel] = len(data)
    return staged, copied_sha, copied_sizes


def staged_collisions(work: Path, staged: Mapping[str, bytes]) -> list[dict[str, Any]]:
    """落点撞车检查（只读）：目标已有内容不同的同名文件才拒；同字节是幂等复用。"""
    collisions: list[dict[str, Any]] = []
    for dest, data in staged.items():
        existing = work / dest
        if existing.is_file():
            before = existing.read_bytes()
            if before != data:
                collisions.append({"path": dest, "existing_bytes": len(before),
                                   "incoming_bytes": len(data)})
    return collisions


def baseline_table_keys(tx: Any) -> dict[str, list[str]]:
    """锚点要声明的 5 张继承表主键全集：取事务内最终行，不从旧快照抄。"""
    out: dict[str, list[str]] = {}
    for table in INHERIT_TABLES:
        idf = S.TABLES[table]["id_field"]
        out[table] = [str(row.get(idf)) for row in tx.rows(table)
                      if row.get(idf) is not None]
    return out


def capture_landing_pre_state(work: Path, *, ledger_rel: str) -> dict[str, Any]:
    """清点这一趟会改到的旧字节（表 / counters / 旁支账本 / 继承台账）；回滚用，只读。"""
    tables: dict[str, bytes | None] = {}
    for table in INHERIT_TABLES:
        path = work / "data" / S.TABLES[table]["file"]
        tables[table] = path.read_bytes() if path.is_file() else None
    counters = work / "data" / "counters.json"
    side: dict[str, bytes | None] = {}
    for rel in (*_LANDING_SIDE_RELS, ledger_rel):
        if not rel:
            continue
        path = work / rel
        side[rel] = path.read_bytes() if path.is_file() else None
    return {"tables": tables,
            "counters": counters.read_bytes() if counters.is_file() else None,
            "side": side}


def _restore_landing_path(store: Any, path: Path, old: bytes | None,
                          problems: list[str]) -> None:
    """把一条路径恢复成回滚前的样子（旧字节为 None ⇒ 它当时不存在 ⇒ 删掉）。"""
    try:
        if old is None:
            if path.exists():
                path.unlink()
        else:
            store._atomic_write_bytes(path, old)
    except Exception as exc:  # noqa: BLE001 - 逐条记进 problems，不掩盖原始失败
        problems.append(f"{path}：{type(exc).__name__}: {exc}")


def rollback_landing(store: Any, work: Path, pre: Mapping[str, Any],
                     staged: Mapping[str, bytes], preexisting: set[str]) -> list[str]:
    """把"表事务之后 / 搬文件之后"留下的一切恢复回本趟开始前；返回没能恢复的条目。"""
    problems: list[str] = []
    for table, old in (pre.get("tables") or {}).items():
        _restore_landing_path(store, work / "data" / S.TABLES[table]["file"], old, problems)
    _restore_landing_path(store, work / "data" / "counters.json",
                          pre.get("counters"), problems)
    for rel, old in (pre.get("side") or {}).items():
        _restore_landing_path(store, work / rel, old, problems)
    for rel in staged:
        if rel in preexisting:
            continue
        path = work / rel
        try:
            if path.is_file():
                path.unlink()
        except OSError as exc:
            problems.append(f"{rel}：{type(exc).__name__}: {exc}")
    return problems


def committed_baseline_count(store: Any) -> int:
    """日志里已经带着 commit 标记的 `inherit_baseline` 锚点条数。

    只认完整批次：锚点与行事件同批，所以它落进日志且批完整 = 这一趟已经在事实上提交；
    此时不许回滚（回滚会与日志分家），交给下一次 `rebuild` 按日志收敛。
    """
    events = store.read_events()
    committed = {str(e["batch"]) for e in events
                 if e.get("op") == "commit" and e.get("batch")}
    return sum(1 for e in events
               if e.get("op") == INHERIT_BASELINE_OP
               and (e.get("batch") is None or str(e.get("batch")) in committed))


def ledger_view_for(*, by_table: Mapping[str, Any], ms_maps: Mapping[str, Any],
                    prior_files: Mapping[str, Any], copied_source: Mapping[str, str],
                    closure: Mapping[str, Any]) -> dict[str, Any]:
    """继承台账的那份视图（表/稿映射、已搬文件、按设计不继承的表计数）。"""
    return {
        "tables": by_table,
        "manuscripts": ms_maps,
        "files": {**prior_files,
                  **{rel: dest for rel, dest in copied_source.items()}},
        # 「按设计不继承的表」逐表行数：与 triage 同一处落盘，继承之后
        # 仍能在 `data/inherit-ledger.json` 里查到"这 N 条被判不进闭包"。
        "uninherited_tables": dict((closure.get("readings") or {})
                                   .get("uninherited") or {}),
    }


def append_baseline_problems(store: Any, ledger_doc: Mapping[str, Any]) -> list[str]:
    """旧继承工作区上"直接追加继承"的护栏：有台账、无锚点、快照里有行 ⇒ 先补录基线。

    返回问题列表（空 = 放行）；在领号 / 写盘之前调用（`inherit._inherit_into`）。否则新继承
    写出的锚点会声明"5 张表的最终主键全集"（含日志重放不出来的旧行），随后的 `rebuild`
    只能 fail-closed。空目标（重置后）不触发；有锚点的新工作区不触发。
    """
    legacy_tables = set(str(name) for name in _MOVED_TABLES)
    if any(str(event.get("table") or "") in legacy_tables
           for event in store.read_events()):
        return [
            "target_has_legacy_concept_events：目标日志里还留着并表前的 `concepts` 事件（v1）"
            "——新锚点按当前 `statements` 快照声明主键集，而 v1 概念行要到重放末尾 "
            "`_fold_moved_tables` 才折进 `statements`，锚点校验（重放中、折叠前）永远对不上。"
            "处置：换一个当前版目标工作区继承（或先把老工作区重建后重继承到新目标），"
            "不要在 v1 日志上追加锚点。",
        ]
    sources = ledger_doc.get("sources") if isinstance(ledger_doc, Mapping) else None
    if not isinstance(sources, Mapping) or not sources:
        return []
    if committed_baseline_count(store):
        return []
    if not any(store.rows(table) for table in INHERIT_TABLES):
        return []
    return [
        "target_needs_baseline_backfill：目标有旧继承留下的台账映射，但 `data/events.jsonl` 里"
        "没有可用的 `inherit_baseline` 锚点（旧版继承在落盘后截断了事件）。此时直接追加继承，"
        "新锚点会声明日志重放不出来的旧行 ⇒ 随后的 `rebuild` 会 fail-closed。处置：先干跑 "
        "`agentflow repair --backfill-inherit-baseline` 看清单，再 `--apply` 把基线补进日志，"
        "然后重跑本次继承。",
    ]


# ---------------------------------------------------------------- 旧继承工作区的基线补录
def _read_events(root: Path) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    path = Path(root) / "data" / "events.jsonl"
    if not path.is_file():
        return out
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            out.append(obj)
    return out


def _committed_anchor_count(events: Iterable[Mapping[str, Any]]) -> int:
    rows = list(events)
    committed = {str(e["batch"]) for e in rows
                 if e.get("op") == "commit" and e.get("batch")}
    return sum(1 for e in rows
               if e.get("op") == INHERIT_BASELINE_OP
               and (e.get("batch") is None or str(e.get("batch")) in committed))


def _snapshot_counters(store: Store) -> dict[str, int]:
    """读当前 `counters.json` 的 counters 字典（坏值当 0；读不到 ⇒ 空）。"""
    path = store.data / "counters.json"
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, json.JSONDecodeError):
        return {}
    counters = doc.get("counters") if isinstance(doc, dict) else None
    out: dict[str, int] = {}
    if isinstance(counters, dict):
        for key, value in counters.items():
            try:
                out[str(key)] = max(0, int(value))
            except (TypeError, ValueError):
                out[str(key)] = 0
    return out


def _scratch_store(root: Path) -> tuple[Path, Store]:
    """按"只带 events.jsonl"造一个临时工作区：没有继承台账、没有快照 ⇒ 重放读数是纯日志。"""
    scratch = Path(tempfile.mkdtemp(prefix="agentflow-inherit-backfill-"))
    (scratch / "data").mkdir(parents=True, exist_ok=True)
    events = root / "data" / "events.jsonl"
    if events.is_file():
        shutil.copy2(events, scratch / "data" / "events.jsonl")
    return scratch, Store(scratch)


def _replay_reading(root: Path) -> tuple[dict[str, Any] | None, list[str], Path | None]:
    """在当前日志的临时副本上跑真正的 `rebuild`，拿"日志能重放成什么"（只读）。"""
    scratch, scratch_store = _scratch_store(root)
    try:
        out = scratch_store.rebuild(backup=False)
    except StoreError as exc:
        return None, [str(exc)], scratch
    except Exception as exc:  # noqa: BLE001 - 读不成要如实上报，不折成"没有行"
        return None, [f"{type(exc).__name__}: {exc}"], scratch
    return out, [], scratch


def _rows_by_id(store: Store, table: str) -> dict[str, dict[str, Any]]:
    idf = S.TABLES[table]["id_field"]
    return {str(row.get(idf)): dict(row) for row in store.rows(table)
            if row.get(idf) is not None}


def _proposed_batch(root: Path, store: Store, replay_rows: Mapping[str, Mapping[str, dict]],
                    snapshot_rows: Mapping[str, Mapping[str, dict]],
                    snapshot_counters: Mapping[str, int],
                    folded_counters: Mapping[str, int]
                    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """按"快照是真身"组一个提交批次：5 表快照行 upsert + 重放多余键 delete + 锚点。

    counters 取 `max(快照, 重放折出)`：只抬不降、不烧号；手稿族 / `formal` 在快照里、
    重放里没有，锚点把它们带回来。锚点键集声明的是快照的主键全集。
    """
    events: list[dict[str, Any]] = []
    per_table: dict[str, dict[str, int]] = {}
    for table in INHERIT_TABLES:
        snap = snapshot_rows.get(table) or {}
        replay = replay_rows.get(table) or {}
        upserts = 0
        for key in sorted(snap):
            events.append({"op": "upsert", "table": table, "row": dict(snap[key]),
                           "actor": "repair", "note": "backfill-inherit-baseline"})
            upserts += 1
        deletes = 0
        for key in sorted(set(replay) - set(snap)):
            row = replay[key]
            events.append({"op": "delete", "table": table, "key": str(key),
                           "row": dict(row), "actor": "repair",
                           "note": "backfill-inherit-baseline"})
            deletes += 1
        per_table[table] = {"snapshot": len(snap), "replay": len(replay),
                            "upsert": upserts, "delete": deletes}
    keys = set(snapshot_counters) | set(folded_counters)
    anchor_counters = {
        key: max(int(snapshot_counters.get(key, 0)), int(folded_counters.get(key, 0)))
        for key in sorted(keys)
    }
    anchor = {
        "op": INHERIT_BASELINE_OP,
        "schema_version": S.SCHEMA_VERSION,
        "source": "",
        "ledger": f"data/{INHERIT_LEDGER_NAME}",
        "tables": {table: sorted((snapshot_rows.get(table) or {})) for table in INHERIT_TABLES},
        "rows": {table: len(snapshot_rows.get(table) or {}) for table in INHERIT_TABLES},
        "counters": anchor_counters,
        "actor": "repair",
        "note": "backfill-inherit-baseline",
    }
    events.append(anchor)
    return events, {"tables": per_table,
                    "anchor_counters": anchor_counters,
                    "counters_snapshot": dict(snapshot_counters),
                    "counters_folded": dict(folded_counters)}


def _simulate(root: Path, events: list[dict[str, Any]],
              snapshot_ids: Mapping[str, set[str]],
              anchor_counters: Mapping[str, int]) -> tuple[bool, dict[str, Any], list[str]]:
    """在临时副本上把"日志 + 这批事件"完整重放一遍；预演不过就不许 --apply。"""
    scratch, scratch_store = _scratch_store(root)
    try:
        out = scratch_store.append_events_batch(events)
        replayed = scratch_store.rebuild(backup=False)
        problems: list[str] = []
        if replayed.get("skipped"):
            problems.append(f"预演重放跳过了 {replayed.get('skipped')} 行："
                            + json.dumps(replayed.get("skipped_by_reason") or {},
                                         ensure_ascii=False, default=str))
        for table in INHERIT_TABLES:
            got = set(_rows_by_id(scratch_store, table))
            want = set(snapshot_ids.get(table) or set())
            if got != want:
                problems.append(f"{table}：预演键集与快照不符（缺 {sorted(want - got)[:5]} / "
                                f"多 {sorted(got - want)[:5]}）")
        if dict(replayed.get("counters") or {}) != dict(anchor_counters):
            problems.append("预演 counters 与锚点声明不一致")
        return (not problems), {"appended": out, "rebuild": replayed}, problems
    except StoreError as exc:
        return False, {}, [f"预演重建失败：{exc}"]
    except Exception as exc:  # noqa: BLE001
        return False, {}, [f"预演失败：{type(exc).__name__}: {exc}"]
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def backfill_inherit_baseline(root: str | Path, *, apply: bool = False) -> dict[str, Any]:
    """旧继承工作区的一次性基线补录（缺省干跑；`apply=True` 才追事件）。

    读写：干跑只读 `data/` 与临时副本（一个字节都不写目标）；`--apply` 只向
    `data/events.jsonl` 追加一个完整批次（5 表快照行 upsert + 重放多余键 delete +
    一条 `inherit_baseline` 锚点），不改任何表 / counters / 台账。幂等：日志已有锚点 ⇒
    直接返回 `not_needed`。
    """
    root_p = Path(root).expanduser().resolve()
    store = Store(root_p)
    out: dict[str, Any] = {
        "checked": False, "state": "refused", "root": str(root_p),
        "problems": [], "tables": {}, "counters": {}, "events_appended": 0,
        "anchor_seq": None, "last_seq": None, "simulation": {},
    }
    ledger = store.data / INHERIT_LEDGER_NAME
    if not ledger.is_file():
        out["problems"] = [f"`data/{INHERIT_LEDGER_NAME}` 不在盘上 ⇒ 这不是继承工作区，"
                           "没有可补录的继承基线"]
        return out
    events_before = _read_events(root_p)
    if _committed_anchor_count(events_before):
        out["checked"] = True
        out["state"] = "not_needed"
        out["problems"] = ["日志里已经有 `inherit_baseline` 锚点 ⇒ 不需要补录（补录只面向"
                           "旧版继承留下的、日志里没有锚点的工作区）"]
        return out
    try:
        ledger_doc = json.loads(ledger.read_text(encoding="utf-8"))
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        out["problems"] = [f"`data/{INHERIT_LEDGER_NAME}` 读不出来：{type(exc).__name__}: {exc}"]
        return out
    sources = sorted((ledger_doc.get("sources") or {}).keys()) if isinstance(ledger_doc, dict) else []
    out["sources"] = sources
    # ---- 快照 + 日志重放（临时副本，纯读）
    snapshot_rows = {table: _rows_by_id(store, table) for table in INHERIT_TABLES}
    snapshot_ids = {table: set(rows) for table, rows in snapshot_rows.items()}
    snapshot_counters = _snapshot_counters(store)
    replay_out, replay_problems, scratch = _replay_reading(root_p)
    try:
        if replay_out is None or scratch is None:
            out["problems"] = ["当前日志重放不成，补录无法预演：" + "；".join(replay_problems)]
            return out
        replay_store = Store(scratch)
        replay_rows = {table: _rows_by_id(replay_store, table) for table in INHERIT_TABLES}
        folded_counters = {str(k): int(v) for k, v in
                           (replay_out.get("counters") or {}).items()}
    finally:
        if scratch is not None:
            shutil.rmtree(scratch, ignore_errors=True)
    events, summary = _proposed_batch(root_p, store, replay_rows, snapshot_rows,
                                      snapshot_counters, folded_counters)
    events[-1]["source"] = "; ".join(sources)
    out["tables"] = summary["tables"]
    out["counters"] = {
        "snapshot": summary["counters_snapshot"],
        "folded": summary["counters_folded"],
        "anchor": summary["anchor_counters"],
        "raised": sorted(k for k in summary["anchor_counters"]
                         if summary["anchor_counters"][k] > summary["counters_snapshot"].get(k, 0)),
    }
    # ---- 预演：同一套重放内核，在临时副本上把"旧日志 + 这批事件"跑一遍
    status, sim, sim_problems = _simulate(root_p, events, snapshot_ids,
                                          summary["anchor_counters"])
    out["simulation"] = {
        "ok": status,
        "appended": (sim.get("appended") or {}),
        "rebuild": {k: (sim.get("rebuild") or {}).get(k) for k in
                    ("applied", "skipped", "batches_applied", "batches_incomplete",
                     "snapshot_rows_not_in_log", "baselines_applied", "unknown_ops")},
        "problems": sim_problems,
    }
    if not status:
        out["problems"] = ["预演未通过，没有写盘：" + "；".join(sim_problems[:6])]
        return out
    out["checked"] = True
    out["state"] = "dry_run"
    if not apply:
        return out
    # ---- 真写：只追加一个完整批次（不改表 / counters / 台账）
    if committed_baseline_count(store):
        out["state"] = "not_needed"
        out["problems"] = ["规划期间日志里已经出现 `inherit_baseline` 锚点 ⇒ 不重复补录"]
        return out
    if _read_events(root_p) != events_before:
        out["checked"] = False
        out["problems"] = ["规划期间 `data/events.jsonl` 发生了变化（别的写者？）⇒ "
                           "本次没有写盘，请重跑 `repair --backfill-inherit-baseline`"]
        return out
    try:
        appended = store.append_events_batch(events)
    except Exception as exc:  # noqa: BLE001
        out["checked"] = False
        out["problems"] = [f"追写事件失败：{type(exc).__name__}: {exc}"]
        return out
    out["state"] = "applied"
    out["events_appended"] = int(appended.get("appended") or 0)
    out["last_seq"] = appended.get("last_seq")
    anchor_seq = None
    after = _read_events(root_p)
    for event in reversed(after):
        if event.get("op") == INHERIT_BASELINE_OP:
            anchor_seq = event.get("seq")
            break
    out["anchor_seq"] = anchor_seq
    return out


def backfill_lines(out: Mapping[str, Any]) -> list[str]:
    """把补录读数打成短行（`--json` 不走这里；判据只钉关键 token）。"""
    state = str(out.get("state") or "")
    lines = [f"[backfill-inherit-baseline] 状态：{state}"
             + ("（未写盘；`--apply` 才追写事件）" if state == "dry_run" else "")]
    if out.get("sources") is not None:
        lines.append(f"  继承台账：data/{INHERIT_LEDGER_NAME}（sources={len(out.get('sources') or [])}）")
    tables = out.get("tables") or {}
    if tables:
        lines.append("  5 张继承表（快照 / 重放 / 本批 upsert / 本批 delete）：")
        for table in INHERIT_TABLES:
            one = tables.get(table) or {}
            lines.append(f"    {table}: {one.get('snapshot')} / {one.get('replay')} / "
                         f"{one.get('upsert')} / {one.get('delete')}")
    counters = out.get("counters") or {}
    if counters:
        snap = counters.get("snapshot") or {}
        anchor = counters.get("anchor") or {}
        raised = counters.get("raised") or []
        lines.append(f"  计数器：快照 {len(snap)} 键 / 重放 {len(counters.get('folded') or {})} 键 / "
                     f"锚点 {len(anchor)} 键"
                     + (f"；快照里更高、靠锚点恢复的键：{', '.join(sorted(raised))}" if raised else ""))
    sim = out.get("simulation") or {}
    if sim:
        rb = sim.get("rebuild") or {}
        lines.append("  预演：" + ("通过" if sim.get("ok") else "未通过")
                     + (f"（applied={rb.get('applied')} / skipped={rb.get('skipped')} / "
                        f"baselines_applied={rb.get('baselines_applied')} / "
                        f"snapshot_rows_not_in_log={rb.get('snapshot_rows_not_in_log')}）"
                        if sim.get("ok") else ""))
    if out.get("state") == "applied":
        lines.append(f"  已追加 {out.get('events_appended')} 条事件（锚点 seq={out.get('anchor_seq')}，"
                     f"末 seq={out.get('last_seq')}）；表 / counters 未动")
    for problem in out.get("problems") or []:
        lines.append(f"  问题：{problem}")
    return lines
