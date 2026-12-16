# -*- coding: utf-8 -*-
"""程序命名的迁移：把旧描述式名字搬成六位号形状，并同步台账与日志名（幂等、默认干跑）。

## 与 `programpaths` 的分工

`programpaths` 回答"新名字该长什么样、号从哪来"；本模块只回答"盘上那些旧名字怎么搬成那个形状"，
所以命名规则一处实现、迁移一处实现，两边都不各自拼一遍路径。

## 它搬什么（四类，每一类都"先算好、再落盘"）

1. 数值实验程序：`experiments.code_path` 上的 `.py` ⇒ `code/exp/exp-<实验号>.py`
   （号 = 那一行的行号；两条行共用一份程序时都指同一份 —— 号绑"首次落库的那一行"）；
2. Lean 程序：`experiments.code_path` 上的 `.lean` ⇒ `code/formal/formal-<新号>.lean`
   （号由 `programpaths` 的 `formal` 号段发；同号逐步对照搬到 `out/formal-logs/`，`__p<n>` 后缀保留）；
3. 实验日志：`artifact_paths` 上的 `out/exp-logs/<旧名>.log` ⇒ `out/exp-logs/exp-<实验号>.log`；
4. 台账里的引用：七张表里所有路径格里出现的旧路径，一律按同一张映射逐条改
   （实现是 `inherit_renumber.rewrite_obj` —— 继承那一层"改路径格"的唯一实现，不另写一份）。

## 三条纪律

- 幂等：所有映射都以"目标名是否已是规范名"为准；跑第二次时映射为空 ⇒ 0 变化、不写盘。
- 默认干跑：`apply=False` 时只读（一个字节都不写）。`--apply` 才搬文件、写行。
- 可回退：搬文件与写表各自成笔，两个阶段都先把"原样"记在返回值的 `undo` 里
  （旧路径 ← 新路径、改前的行），任何一步抛错就按 `undo` 逐条搬回去。

## 它不搬什么

- `data/events.jsonl` 里的历史事件（append-only 的会话记忆，改写它等于伪造历史）；
- 自由文本里的路径（`work/` 草稿、笔记）：那不是台账格，`PATH_CELLS` 表外的格一个都不认
  （与继承同一条口径：把叙述当引用，会把上一趟的废稿读成资产）。
"""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any, Mapping

from . import artifacts as _ART
from . import programpaths as _PP
from . import schema as _S
from .inherit_closure import INHERIT_TABLES
from .inherit_renumber import rewrite_obj
from .store import Store, replace_file_with_retry


_UNSET = object()


def _rel(value: Any) -> str:
    """归一成工作区相对路径（反斜杠、`./`、锚点）。"""
    text = str(value or "").strip().replace("\\", "/")
    while text.startswith("./"):
        text = text[2:]
    return text.split("#", 1)[0].strip()


def _read_tables(root: Path) -> tuple[dict[str, list[dict]], list[str]]:
    """读七张表（`PATH_CELLS` 覆盖的那几张）；读不出来 ⇒ 问题串（三态：没查成 ≠ 空表）。"""
    store = Store(root)
    out: dict[str, list[dict]] = {}
    problems: list[str] = []
    for table in INHERIT_TABLES:
        try:
            out[table] = [dict(row) for row in store.rows(table)]
        except Exception as exc:  # noqa: BLE001 —— 读不成要说出来，不许当成空表
            problems.append(f"{table} 读不出来（{type(exc).__name__}: {exc}）")
    return out, problems


def _lean_proof_no(rel: str) -> int:
    """旧 Lean 文件名里的 `__p<n>` 后缀 ⇒ 证明号（没有 ⇒ 1）。"""
    got = _PP.program_reading(rel)
    return max(1, int(got.get("proof_no") or 1))


def plan(root: str | Path) -> dict[str, Any]:
    """算迁移计划（只读）。返回 `{checked, problems, programs, logs, rel_map, rows, ...}`。

    `programs` / `logs` 是逐份读数（旧名 → 新名 + 它在哪一行上）；`rows` 是"哪几张表
    有行要改写"；`rel_map` 是给 `rewrite_obj` 用的完整映射（程序 + 日志）。
    """
    root_p = Path(str(root))
    out: dict[str, Any] = {"checked": False, "problems": [], "root": str(root_p),
                           "programs": [], "logs": [], "rel_map": {}, "rows": {},
                           "formal_start": _PP.peek_formal_counter(root_p)}
    if not (root_p / "data").is_dir():
        out["problems"] = [f"{root_p} 不像工作区：没有 data/ 目录"]
        return out
    tables, problems = _read_tables(root_p)
    if problems:
        out["problems"] = problems
        return out
    out["checked"] = True
    rel_map: dict[str, str] = {}
    programs: list[dict[str, Any]] = []
    logs: list[dict[str, Any]] = []
    # ---- ① 程序（按行号 / formal 号段）------------------------------------------
    formal_next = _PP.peek_formal_counter(root_p)
    for row in sorted(tables.get("experiments") or [],
                      key=lambda r: str(r.get("experiment_id") or "")):
        eid = str(row.get("experiment_id") or "")
        rel = _rel(row.get("code_path"))
        if not rel or not (root_p / rel).is_file():
            continue
        reading = _PP.program_reading(rel)
        if not reading["kind"] or reading["kind"] == "log":
            continue
        if not reading["legacy"]:
            continue                        # 已经是规范名 ⇒ 不动（幂等）
        if rel in rel_map:
            new_rel = rel_map[rel]          # 两条行共用一份程序 ⇒ 同号
        elif rel.lower().endswith(".py"):
            new_rel = _PP.experiment_program_rel(eid)
        elif rel.lower().endswith(".lean"):
            while True:
                fid = _S.format_id(formal_next)
                formal_next += 1
                new_rel = _PP.formal_program_rel(fid, _lean_proof_no(rel))
                # 盘上已被占（同一个号的不同证明）⇒ 继续往前推
                if not (root_p / new_rel).exists():
                    break
        else:
            continue
        if not new_rel:
            continue
        shared = any(one["old"] == rel for one in programs)
        rel_map[rel] = new_rel
        programs.append({"row_id": eid, "old": rel, "new": new_rel,
                         "kind": reading["kind"], "shared": shared})
        # 逐步对照表跟着 `.lean` 一起搬（同号同后缀）
        if rel.lower().endswith(".lean"):
            old_steps = rel[: -len(_PP.LEAN_SUFFIX)] + _PP.STEPS_SUFFIX
            if (root_p / old_steps).is_file():
                _new_reading = _PP.program_reading(new_rel)
                rel_map[old_steps] = _PP.formal_steps_rel(
                    str(_new_reading.get("id") or ""), max(1, int(_new_reading.get("proof_no") or 1)))
    # ---- ①b 逐步对照表：旧落点 `code/formal/*.steps.jsonl` ⇒ `out/formal-logs/`
    # 2026-12-16 业主：「Lean的log同E侧一样放在out里而非和代码混放」。`.lean` 本身已经是
    # 规范名时上面那一支不产生映射 ⇒ 这里单独扫盘：每份规范 `.lean` 的同号 steps 表若还在
    # 旧落点，就搬成规范落点（只搬文件与台账引用；内容一个字不动）。
    _formal_dir = root_p / _PP.FORMAL_DIR
    if _formal_dir.is_dir():
        for _path in sorted(_formal_dir.glob(f"*{_PP.STEPS_SUFFIX}")):
            _old = _path.relative_to(root_p).as_posix()
            if _old in rel_map:
                continue
            _reading = _PP.program_reading(_old)
            _fid = str(_reading.get("id") or "")
            if not _fid:
                continue
            _new_steps = _PP.formal_steps_rel(_fid, max(1, int(_reading.get("proof_no") or 1)))
            if _new_steps and _new_steps != _old and not (root_p / _new_steps).exists():
                rel_map[_old] = _new_steps
    # ---- ② 实验日志（`out/exp-logs/<旧名>.log` ⇒ `exp-<行号>.log`）---------------
    for row in sorted(tables.get("experiments") or [],
                      key=lambda r: str(r.get("experiment_id") or "")):
        eid = str(row.get("experiment_id") or "")
        for one in row.get("artifact_paths") or []:
            rel = _rel(one)
            reading = _PP.program_reading(rel)
            if reading["kind"] != "log" or not reading["legacy"]:
                continue
            if rel in rel_map or not (root_p / rel).is_file():
                continue
            new_rel = _PP.experiment_log_rel(eid)
            if not new_rel or (root_p / new_rel).exists():
                continue
            rel_map[rel] = new_rel
            logs.append({"row_id": eid, "old": rel, "new": new_rel})
    # ---- ③ 台账格的引用（同一张映射；七张表逐行现算）-----------------------------
    rows: dict[str, list[dict]] = {}
    for table in INHERIT_TABLES:
        changed = []
        for row in tables.get(table) or []:
            got = rewrite_obj(row, rel_map, {})
            if got != row:
                changed.append(got)
        rows[table] = changed
    # ---- ④ 迁移只搬名字，不在台账里留下旧名 --------------------------------
    #
    # 刻意不把旧名写进 `observations.program.adopted_from`：那一格是"运行时按号落盘
    # 这份程序的源路径"，而迁移之后旧名已经不存在，再留一份就是"台账里还引用着一个
    # 不存在的路径"。判据 e 逐字要求"旧名不再被任何台账格引用"。
    out.update({"programs": programs, "logs": logs, "rel_map": rel_map,
                "rows": rows,
                "rows_changed": sum(len(v) for v in rows.values()),
                "changed": sum(len(v) for v in rows.values()) + len(rel_map)})
    return out


def _same_bytes(a: Path, b: Path) -> bool:
    try:
        return a.is_file() and b.is_file() and a.read_bytes() == b.read_bytes()
    except OSError:
        return False


def _read_snapshot(path: Path) -> bytes | None:
    """迁移前读一份文件的原始字节；不在盘上 ⇒ None（回滚时按"删掉新造的"处理）。"""
    if not path.is_file():
        return None
    return path.read_bytes()


def _restore_snapshot(path: Path, snapshot: bytes | None) -> None:
    """把一份文件恢复到迁移前的字节（None ⇒ 迁移前不存在，删掉新造的）。"""
    if snapshot is None:
        try:
            path.unlink()
        except FileNotFoundError:  # 迁移前本来就没有这一份 ⇒ 没有可恢复的快照
            pass
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.rollback-{os.getpid()}-{threading.get_ident()}.tmp")
    try:
        tmp.write_bytes(snapshot)
        replace_file_with_retry(tmp, path, where="programmigrate.rollback")
    finally:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:  # 回滚清尾删不掉半成品可以忽略：目标已按快照恢复，残留 tmp 不改回滚结果
            pass


def _rewrite_artifact_paths(root: Path, rel_map: Mapping[str, str]) -> dict[str, Any]:
    """产物台账里那些指旧名的行，改成指新名（sha / bytes / 其余格一个都不动）。

    为什么是"改"而不是"补一笔"：台账是"路径 × sha"的登记面，同一份产物只该有一条
    现行登记。改名之后不指新路径，`closing` 的 `artifact_ledger` 会把旧行读成
    "登记过、盘上没了"（真机实测多出一条 blocker）。
    """
    out: dict[str, Any] = {"count": 0, "paths": []}
    ledger = root / _ART.LEDGER_NAME
    if not ledger.is_file() or not rel_map:
        return out
    try:
        lines = ledger.read_text(encoding="utf-8").splitlines()
    except OSError:
        return out
    rows: list[dict[str, Any]] = []
    changed = 0
    present_new = {_rel(row.get("path")) for row in _jsonl_rows(lines)}
    for row in _jsonl_rows(lines):
        old = _rel(row.get("path"))
        new = rel_map.get(old, "")
        if new and new not in present_new:
            row = {**row, "path": new,
                   "note": (str(row.get("note") or "")
                            + f"（迁移改名自 {old}）").strip()}
            changed += 1
            out["paths"].append(old)
        rows.append(row)
    if not changed:
        return out
    body = "".join(json.dumps(row, ensure_ascii=False, sort_keys=True, default=str) + "\n"
                   for row in rows)
    try:
        ledger.write_text(body, encoding="utf-8", newline="\n")
    except OSError:
        return {"count": 0, "paths": []}
    out["count"] = changed
    return out


def _jsonl_rows(lines: list[str]) -> list[dict[str, Any]]:
    """逐行 JSON（坏行跳过：产物台账的坏行不归本模块判）。"""
    out: list[dict[str, Any]] = []
    for line in lines:
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(row, dict):
            out.append(row)
    return out


def migrate(root: str | Path, *, apply: bool = False) -> dict[str, Any]:
    """按 :func:`plan` 的读数搬名字（`apply=False` ⇒ 一个字节都不写）。

    落盘顺序把可回退的副作用放前面、七张表事务放最后：① 搬文件（`os.replace`，
    同盘原子；同字节的旧副本只登记、全部成功后才删除）→ ② `formal` 号源（先快照
    `counters.json`）→ ③ 产物台账（先快照 `ARTIFACTS.jsonl`）→ ④ 七张表事务。
    任何一步异常都恢复到迁移前：搬过的文件搬回、号源与产物台账回到快照字节；
    表事务是最后一步，所以它失败时不会留下"表指新名、盘上只有旧名"的半状态。
    文件落点已存在且内容不同 ⇒ 拒绝整笔迁移并回滚（不再带着冲突继续改写表行）。
    """
    root_p = Path(str(root))
    got = plan(root_p)
    got["apply"] = bool(apply)
    if not got.get("checked"):
        return got
    rel_map: dict[str, str] = dict(got.get("rel_map") or {})
    got["changed"] = int(got.get("changed") or 0)
    if not apply or not rel_map:
        return got

    undo: list[dict[str, str]] = []
    problems: list[str] = []
    counters_path = root_p / "data" / "counters.json"
    artifacts_path = root_p / _ART.LEDGER_NAME
    counters_snapshot: bytes | None | object = _UNSET
    artifacts_snapshot: bytes | None | object = _UNSET
    try:
        # ---- ① 搬文件
        for old, new in sorted(rel_map.items()):
            src, dst = root_p / old, root_p / new
            if old == new or not src.is_file():
                continue
            if dst.exists():
                if _same_bytes(src, dst):
                    # 同一份字节已经在规范名上 ⇒ 旧名先留着，等整笔迁移成功再删；
                    # 中途失败时旧名还在，回滚不需要"从新名恢复旧副本"。
                    undo.append({"from": new, "to": old, "action": "deleted_dup"})
                    continue
                problems.append(f"{new} 已存在且内容不同 ⇒ 不覆盖（{old} 留在原处）")
                raise RuntimeError(f"文件落点冲突：{new} 已存在且与 {old} 内容不同")
            dst.parent.mkdir(parents=True, exist_ok=True)
            src.replace(dst)
            undo.append({"from": new, "to": old, "action": "moved"})
        # ---- ② `formal` 号源：抬到"搬进来的最大号 + 1"（改动前先快照）
        counters_snapshot = _read_snapshot(counters_path)
        _PP.raise_formal_counter(root_p, [one["new"] for one in got.get("programs") or []])
        # ---- ③ 产物台账：改路径，不是"再补一笔"（改动前先快照）
        #
        # 这里踩过一次（真机 ode-cdc-p346）：只 append 新路径会让旧行 `out/exp-logs/000000.log`
        # 留在台账上，而盘上那份已经改名 ⇒ `closing` 的 `artifact_ledger` 当场多一条
        # blocker（"3 条登记过的产物盘上没了"）。产物台账是"路径 × sha"的登记面，改名
        # 之后同一条登记必须指新路径（sha 不变 —— 改的是名字，不是字节）。
        # 台账里没有这一条时才补一笔（旧工作区没登记过日志）。
        artifacts_snapshot = _read_snapshot(artifacts_path)
        rewritten = _rewrite_artifact_paths(root_p, rel_map)
        for one in got.get("logs") or []:
            old_rel, new_rel = str(one["old"]), str(one["new"])
            if old_rel in rewritten["paths"]:
                continue
            try:
                _entry, problem = _ART.record_or_problem(
                    root_p, path=new_rel, producer="E", kind="experiment-log",
                    instance_why=("这一档没有实例上下文：迁移改名补登记"
                                  "（programmigrate）只拿得到工作区与旧/新路径，"
                                  "没有产出实例的台账号 / 实例标签"),
                    note=f"exp:{one['row_id']} 的原始输出（迁移改名自 {old_rel}）")
                if problem:
                    problems.append(f"{new_rel} 的产物归属没补成（{problem}）")
            except Exception as exc:  # noqa: BLE001 —— 归属补不成不影响改名成立
                problems.append(f"{new_rel} 的产物归属没补成（{type(exc).__name__}）")
        # ---- ④ 七张表（最后一步；一笔事务，只写真的变了的行）
        store = Store(root_p)
        tables = [t for t, rows in (got.get("rows") or {}).items() if rows]
        with store.tx(*tables, actor="repair", note="fix-program-names") as tx:
            for table in tables:
                for row in got["rows"][table]:
                    tx.upsert(table, row, note="fix-program-names")
        # ---- ⑤ 全部成功后才删除与规范名同字节的旧副本
        for one in undo:
            if one["action"] != "deleted_dup":
                continue
            old = root_p / one["to"]
            try:
                if old.is_file():
                    old.unlink()
            except OSError as exc:
                problems.append(f"旧副本删不掉：{one['to']}（{type(exc).__name__}: {exc}）")
        got["artifact_rows_rewritten"] = rewritten["count"]
    except Exception as exc:  # noqa: BLE001 —— 半个状态比不改更坏：恢复到迁移前
        rollback_problems: list[str] = []
        for one in reversed(undo):
            if one["action"] != "moved":
                continue
            src, dst = root_p / one["from"], root_p / one["to"]
            try:
                if src.is_file() and not dst.exists():
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    src.replace(dst)
            except OSError as rollback_exc:
                rollback_problems.append(
                    f"文件 {one['to']} 没搬回：{type(rollback_exc).__name__}: {rollback_exc}")
        for path, snapshot in ((artifacts_path, artifacts_snapshot), (counters_path, counters_snapshot)):
            if snapshot is _UNSET:
                continue
            try:
                _restore_snapshot(path, snapshot)  # type: ignore[arg-type]
            except OSError as rollback_exc:
                rollback_problems.append(
                    f"{path.name} 没恢复：{type(rollback_exc).__name__}: {rollback_exc}")
        got["checked"] = False
        got["problems"] = list(got.get("problems") or []) + [
            f"迁移中途失败（{type(exc).__name__}: {exc}）⇒ "
            + ("已恢复到迁移前" if not rollback_problems else
               "回滚有残留：" + "；".join(rollback_problems))]
        return got
    got["problems"] = list(got.get("problems") or []) + problems
    got["undo"] = undo
    return got


def _human(got: Mapping[str, Any]) -> list[str]:
    """把一份迁移读数打成几行给人看（CLI 用；`--json` 不走这里）。"""
    lines: list[str] = []
    mode = "apply（会写盘）" if got.get("apply") else "dry-run（一个字节都不写）"
    lines.append(f"程序命名迁移：{got.get('root') or '（没给根）'}    {mode}")
    if not got.get("checked"):
        lines.append("没查成：" + "；".join(str(p) for p in got.get("problems") or []))
        return lines
    programs = list(got.get("programs") or [])
    logs = list(got.get("logs") or [])
    lines.append(f"要搬的程序 {len(programs)} 份、日志 {len(logs)} 份；"
                 f"要改写的行 {int(got.get('rows_changed') or 0)}"
                 f"（路径映射 {len(got.get('rel_map') or {})} 条）")
    for one in programs:
        lines.append(f"  程序 exp:{one['row_id']}  {one['old']}  →  {one['new']}")
    for one in logs:
        lines.append(f"  日志 exp:{one['row_id']}  {one['old']}  →  {one['new']}")
    for table, rows in sorted((got.get("rows") or {}).items()):
        if rows:
            lines.append(f"  台账 {table}：{len(rows)} 行要改")
    if not programs and not logs:
        lines.append("  已经是规范名：0 变化（幂等）")
    for problem in got.get("problems") or []:
        lines.append(f"  问题：{problem}")
    return lines


__all__ = ["migrate", "plan"]
