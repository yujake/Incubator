# -*- coding: utf-8 -*-
"""写权占用的释放（D2 治本，2026-12-13）：任务收尾 / 拒收回滚的唯一入口。

## 为什么单独成文件

`manuscriptids` 已贴着 `check_three_cells` 的 `gt800` 软基线（72 个文件不许再增）；
释放这一块与"发号 / 认领"是同一个登记文件的两件事，拆出来只为把行数留在基线内。
判据不搬家：占用登记仍是 `manuscriptids.CLAIMS_REL` 那一份，锁仍是
`manuscriptids._LOCK` —— 本模块不造第二个写口、不造第二份账。

## 释放的形态

- 条目保留 + `released_at/by/why/task_id`（墓碑）：读侧把同一实例读成 `mine`、
  把别的实例读成 `free`（`manuscriptids.claim_for_write`）；
- 审计台账 `runs/manuscript-claim-releases.jsonl` 逐行追加（按时间可复算）；
- 回滚专用 `restore` / `drop` / `only_rels`：把"写之前没有这一条"的占用摘掉
  （而不是留墓碑），或把被覆盖的上一笔原样写回。
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Mapping, Sequence

#: `manuscriptids` 在文件末尾导入本模块（两边互相引用）：本模块的 `_MID` 也放在
#: 末尾，保证不管从哪一边先导入，名字都已就位。

#: 写权释放的审计台账（append-only）：`runs/manuscript-claim-releases.jsonl`。
#:
#: 为什么另开一份而不是只把 `released_at` 写回 `manuscript-claims.json`：
#: 占用登记回答的是"此刻归谁写"（读侧要能把它读成"没人占"），而释放是一件事
#: （谁、哪一刻、为什么放开）—— 两件事各自有读者，混在一格里会让"当前状态"与
#: "历史事件"共用同一个键。登记文件里仍留 `released_at/by/why` 供人核对，
#: 本文件负责按时间追加。
RELEASES_REL = "runs/manuscript-claim-releases.jsonl"


def _append_release_audit(root: Any, rows: list[dict[str, Any]]) -> str:
    """把这一笔释放逐行追加到审计台账；写不进去 ⇒ 返回问题串（不抛）。

    为什么写失败不改变"释放"这个结论：占用登记已经写回（那一笔才是判据），
    审计只是留痕；但留痕失败必须如实报出来，不许静默吞掉。
    """
    if not rows:
        return ""
    path = Path(str(_MID._root_of(root))) / RELEASES_REL
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8", newline="\n") as fh:
            for row in rows:
                fh.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
    except OSError as exc:  # noqa: BLE001 —— 留痕失败如实报，不改变已落盘的登记
        return f"{type(exc).__name__}: {exc}"
    return ""


def _same_code(a: str, b: str) -> bool:
    """两个实例码是不是同一个（复用 `identity.same_task` 的唯一判据）。"""
    from . import identity as _ID

    try:
        return _ID.same_task(a, b) == "same"
    except Exception:  # noqa: BLE001 —— 判不了 ⇒ 不当成同一个
        return False


def _task_is_running(store: Any, task_id: str) -> bool:
    """那一趟还在不在飞（读不到 ⇒ `False`：不拿"读不到"当"它在跑"）。"""
    if store is None or not str(task_id or ""):
        return False
    try:
        from .conductor import UNFINISHED_STATUSES

        for row in store.rows("tasks"):
            if str(row.get("task_id") or "") == str(task_id):
                return str(row.get("status") or "") in UNFINISHED_STATUSES
    except Exception:  # noqa: BLE001 —— 读不成 ⇒ 不据此保留占用
        return False
    return False


def effective_holder(holder: Mapping[str, Any] | None, *, owner: Any = "",
                     task_id: Any = "", instance_code: Any = "",
                     store: Any = None, role: Any = "") -> dict[str, Any]:
    """已释放的墓碑在"归谁写"这一问上的有效 holder。

    同一实例 ⇒ 仍是墓碑（`claim_for_write` 据此判 `mine`，续写不用再登记）；
    别的实例 ⇒ 空字典（读成 `free`，谁都能接手）。未释放 ⇒ 原样返回。
    """
    raw = dict(holder or {})
    if not str(raw.get("released_at") or "").strip():
        return raw
    if _MID._claim_relation(
            raw, owner=owner, task_id=str(task_id or "").strip(),
            instance_code=str(instance_code or "").strip(), store=store,
            role=str(role or "")) == "same":
        return raw
    return {}


def write_claim_conflicts(root: Any) -> dict[str, Any]:
    """写者登记里「身份归因有冲突」的那些行（读数，不判处置、不改名册机制）。

    现场：两个父各自名下的第二个 F 都叫 `F2`，而 `identity.resolve_identity` 按
    「名册名 > 召唤标签 > `tasks.instance` > 台账号」定规范标签 —— 名册名是按父唯一的，
    于是两条 task 定出同一个 actor `agent-F-F2`。这不是名册机制的 bug（那是设计），
    但它是"两条 task 同名"的成因，得有一条可读的读数：冲突串由 `resolve_identity`
    生成、由 `claim_for_write` 原样落进 holder 的 `identity_conflict` 一格，
    这里只把那一格读出来。

    返回 `{checked, rows, count, why}`；`rows` 每行
    `{rel, task_id, owner, instance, conflict, at}`（按 `rel` 排序）。
    `checked=False` = 登记读不出来（不是"没有冲突"）。
    """
    out: dict[str, Any] = {"checked": True, "rows": [], "count": 0, "why": ""}
    claims, ok = _MID._read_claims(root)
    if not ok:
        out.update(checked=False,
                   why=(f"`{_MID.CLAIMS_REL}` 读不出来 ⇒ 身份冲突这一格没查成"
                        "（不是「没有冲突」）"))
        return out
    rows: list[dict[str, Any]] = []
    for rel, holder in claims.items():
        if str(holder.get("purpose") or ""):
            continue            # 收编那几格不是写者登记，不在这一格
        if str(holder.get("released_at") or "").strip():
            continue            # 已释放的墓碑不占写权，也不是"身份冲突"
        conflict = str(holder.get("identity_conflict") or "").strip()
        if not conflict:
            continue
        rows.append({"rel": str(rel),
                     "task_id": str(holder.get("task_id") or ""),
                     "owner": str(holder.get("owner") or ""),
                     "instance": str(holder.get("instance") or ""),
                     "instance_code": str(holder.get("instance_code") or ""),
                     "roster_name": str(holder.get("roster_name") or ""),
                     "conflict": conflict,
                     "at": str(holder.get("at") or "")})
    rows.sort(key=lambda r: (r["rel"], r["task_id"]))
    out.update(rows=rows, count=len(rows),
               why=("没有写者登记带身份冲突" if not rows else
                    f"{len(rows)} 份稿的写者登记带身份冲突（同名 actor、不同 task）"))
    return out


def release_claims_for(root: Any, *, instance_code: Any = "", task_id: Any = "",
                       role: Any = "", reason: str = "", by: str = "",
                       store: Any = None, include_intake: bool = False,
                       restore: Mapping[str, Mapping[str, Any]] | None = None,
                       drop: Sequence[str] | None = None,
                       only_purpose: str = "",
                       only_rels: Sequence[str] | None = None
                       ) -> dict[str, Any]:
    """释放一个实例的写权占用（任务收尾／拒收回滚的唯一入口）。

    ## 判据键（2026-12-10 口径，与 `claim_for_write` 同一把锁、同一份文件）

    - 归谁写只看 `instance_code`（名册项出生号）；`task_id` 是"哪一趟写的"记录格。
      给了 `task_id` 时，只释放"这一趟"或"那一趟已经不在飞"的登记 —— 同一实例
      并发另一趟仍在跑时，不抢它的占用（那一趟收尾时自己会释放）。
    - `include_intake=False`（缺省）只释放写者登记（裸 `rel` 键）；收编登记
      （`intake:<rel>`）是事件，不随写权释放。`only_purpose` 可把范围再收窄到
      某一档（收编拒收只放 `intake` 那一格）。

    ## 释放的形态：墓碑，不是删除

    条目本身保留，补 `released_at` / `released_by` / `released_why` /
    `released_task_id`。读侧据此把同一实例读成 `mine`、把别的实例读成 `free`
    （见 `claim_for_write`）；审计台账（`RELEASES_REL`）再逐行追加一笔。

    ## `restore` / `drop` / `only_rels`（只给拒收回滚用）

    - `restore={rel: holder}`：把被覆盖的上一笔原样写回；
    - `drop=[rel]`：写之前没有这一条 ⇒ 摘掉（"claims 无新增行"）；
    - `only_rels=[rel]`：回滚只碰这一份稿，不顺手释放同一实例的别的稿。
    三者与释放同一把锁、同一份文件，不是第二个写口。

    返回 `{checked, released, count, rows, why, audit_problem}`。读不出来 /
    写不进去 ⇒ `checked=False`（"没查成"不是"没占用"）。
    """
    out: dict[str, Any] = {"checked": True, "released": [], "count": 0,
                           "rows": [], "why": "", "audit_problem": ""}
    code = str(instance_code or "").strip()
    drop_list = [str(x).replace("\\", "/") for x in (drop or []) if str(x).strip()]
    if not code and not drop_list:
        out.update(checked=False,
                   why="没有实例级绝对编码 ⇒ 不知道释放谁的占用（不拿 task_id 兜底）")
        return out
    mine_task = str(task_id or "").strip()
    restore_map = {str(k): dict(v) for k, v in dict(restore or {}).items()
                   if isinstance(v, Mapping)}
    with _MID._LOCK:
        lock_path = _MID.claims_path(root).with_name(_MID.claims_path(root).name + ".lock")
        try:
            from filelock import FileLock, Timeout

            lock_path.parent.mkdir(parents=True, exist_ok=True)
            _gate = FileLock(str(lock_path), timeout=10.0)
            _gate.acquire()
        except Timeout:
            out.update(checked=False,
                       why=(f"`{_MID.CLAIMS_REL}` 的写锁等不到（另一个写者卡住了）⇒ "
                            "释放没查成（不是「没有占用」）"))
            return out
        except OSError as exc:
            out.update(checked=False,
                       why=(f"`{_MID.CLAIMS_REL}` 的写锁建不出来（{type(exc).__name__}: "
                            f"{exc}）⇒ 释放没查成（不是「没有占用」）"))
            return out
        try:
            claims, ok = _MID._read_claims(root)
            if not ok:
                out.update(checked=False,
                           why=(f"`{_MID.CLAIMS_REL}` 读不出来 ⇒ 释放没查成"
                                "（不是「没有占用」）"))
                return out
            drop_set = set(drop_list)
            only_rels_set = ({str(x).replace("\\", "/") for x in only_rels}
                             if only_rels else None)
            now = _MID._now_iso()
            audit: list[dict[str, Any]] = []
            to_drop: list[str] = []
            for rel, holder in sorted(claims.items()):
                if not isinstance(holder, Mapping):
                    continue
                if rel in restore_map:
                    # 回滚写回的那一条不参与本次释放（它是"写之前"的状态，
                    # 不是这一趟要放开的占用）。
                    continue
                if only_rels_set is not None and rel not in only_rels_set:
                    continue
                purpose = str(holder.get("purpose") or "")
                if only_purpose and purpose != str(only_purpose):
                    continue
                if purpose and not include_intake:
                    continue
                if not include_intake and purpose == _MID.INTAKE_PURPOSE:
                    continue
                if str(holder.get("released_at") or "").strip():
                    continue
                held_code = str(holder.get("instance_code") or "").strip()
                held_task = str(holder.get("task_id") or "").strip()
                if not held_code and held_task and store is not None:
                    try:
                        from . import identity as _ID

                        held_code = str(_ID.absolute_identity(
                            store, str(role or ""), task_id=held_task).get("code") or "").strip()
                    except Exception:  # noqa: BLE001 —— 解析不出 ⇒ 不认这一条
                        held_code = ""
                if rel not in drop_set:
                    # 释放（墓碑）必须按实例码认；`drop` 是回滚专用的显式目标，
                    # 调用方已经知道"写之前没有这一条"，不再要求实例码。
                    if not held_code or not _same_code(held_code, code):
                        continue
                    if mine_task and held_task and held_task != mine_task:
                        # 同一实例的另一趟仍在飞 ⇒ 不抢它的占用；终态 / 读不到 ⇒ 释放。
                        if store is not None and _task_is_running(store, held_task):
                            continue
                if rel in drop_set:
                    # 回滚用：写之前没有这一条 ⇒ 摘掉，而不是留墓碑（"无新增行"）。
                    to_drop.append(rel)
                else:
                    row = dict(holder)
                    row.update(released_at=now, released_by=str(by or ""),
                               released_why=str(reason or ""),
                               released_task_id=held_task)
                    claims[rel] = row
                    out["released"].append(str(rel))
                audit.append({"at": now, "rel": str(rel), "task_id": held_task,
                              "instance_code": held_code,
                              "owner": str(holder.get("owner") or ""),
                              "purpose": purpose, "by": str(by or ""),
                              "why": str(reason or ""),
                              "release_task_id": mine_task,
                              "tombstone": rel not in drop_set})
            for rel in to_drop:
                claims.pop(rel, None)
            for rel, holder in restore_map.items():
                claims[rel] = dict(holder)
            if out["released"] or restore_map or to_drop:
                try:
                    _MID._write_claims(root, claims)
                except _MID.ManuscriptIdError as exc:
                    out.update(checked=False, why=str(exc))
                    return out
            out["rows"] = audit
            out["count"] = len(audit)
            out["audit_problem"] = _append_release_audit(root, audit)
            out["why"] = ("没有要释放的写权占用" if not audit else
                          f"释放了 {len(audit)} 条写权占用（实例 {code}"
                          + (f"，本趟 {mine_task}" if mine_task else "") + "）")
            return out
        finally:
            try:
                _gate.release()
            except Exception:  # noqa: BLE001 —— 释放失败不改变本笔已落盘的结论
                pass

#: 与 `manuscriptids` 的互引收口：本模块所有名字已定义，再把对方绑进来。
from . import manuscriptids as _MID  # noqa: E402
