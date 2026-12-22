# -*- coding: utf-8 -*-
"""B 优化副本来源记录的读侧（`agent_b/open_polish_copy.py` 拆出）。

2026-12-01（SPLIT4）：`agent_b/open_polish_copy.py` 到 876 行，越过 800 行软基线
（业主铁律：体量基线一格不许抬 ⇒ 只能拆）。把来源记录那一族整块搬到本模块：
唯一解析口 `_polish_tokens` 与三个读口（`polish_copies_of_statement` /
`polish_source_reading` / `opened_polish_sources`）—— 函数、docstring 与三态口径
逐字未动；宿主末尾按名字回引，`open_polish_copy.<名字>` 仍取得到（开稿与批量入口
一个字没改）。

本模块只读 `tasks.artifacts` 与 `statements` 两处；`kind` 那枚字面量直接取
`agent_f.submission.POLISH_SOURCE_KIND`（与宿主 `_OpenPolishCopy.POLISH_KIND`
同一枚值，不另写一份），所以本模块不 import 宿主、没有环。
"""

from __future__ import annotations

from collections.abc import Mapping
import json
from pathlib import Path
from typing import Any

from . import vsigns as _VS
from .agent_f.submission import POLISH_SOURCE_KIND


def _polish_tokens(store: Any) -> dict[str, Any]:
    """`tasks.artifacts` 里全部 `kind=polish` 的来源记录（唯一读口；三态）。

    返回 `{checked, tokens, why}`，每条 token 是 `{mid, path, source, source_sign,
    at, token, task_id}`。解析只在这里做一次（三个调用点共用：
    `polish_source_reading` / `opened_polish_sources` / `polish_copies_of_statement`），
    免得"同一枚记号三种读法"。
    """
    out: dict[str, Any] = {"checked": False, "tokens": [], "why": ""}
    if store is None:
        out["why"] = "没有 store ⇒ 读不到 `tasks.artifacts`"
        return out
    try:
        rows = [dict(r) for r in store.rows("tasks")]
    except Exception as exc:  # noqa: BLE001 —— 读不出来 = 没查成
        out["why"] = f"`tasks` 读不出来（{type(exc).__name__}: {exc}）⇒ 没查成"
        return out
    out["checked"] = True
    for row in rows:
        tid = str(row.get("task_id") or "")
        for token in row.get("artifacts") or ():
            text = str(token or "").strip()
            if not text.startswith("mss:"):
                continue
            chunks = text.split("#")
            head = chunks[0][len("mss:"):].strip()
            fields: dict[str, str] = {}
            for chunk in chunks[1:]:
                key, sep, value = chunk.partition("=")
                if sep:
                    fields[key.strip()] = value.strip()
            if fields.get("kind") != POLISH_SOURCE_KIND:
                continue
            out["tokens"].append({
                "mid": head, "path": str(fields.get("path") or ""),
                "source": str(fields.get("source") or "").strip(),
                "source_sign": str(fields.get("source_sign") or ""),
                "state": str(fields.get("state") or "optimizing"),
                "at": str(fields.get("at") or ""), "token": text, "task_id": tid})
    return out


def polish_copies_of_statement(store: Any, statement_id: Any,
                               *, root: Any = "") -> dict[str, Any]:
    """这一条命题已经开过哪几份优化副本（`open_polish_copy` 的产物；三态）。

    ## 为什么需要一个"按命题查副本"的读口（R3，2026-12-01）

    `open_polish_copy` 只把来历写进 `tasks.artifacts`（`mss:<新稿号>#kind=polish#
    source=<源标记>`），`statements` 行一个字节都不动 —— 那一行要等收录才写。
    而 `land_manuscript` 的两道判据（`_polish_route_gate` 的 `polish_copy_required`
    与 `if_match_sha256` 的目标解析）都只读 `manuscript_id_for_statement`
    （逐路径记录 / 老名字）⇒ 看不见刚开的那份副本：

    真机 paper-rewrite-2 04:14:59 `own.open_polish_copy(statement_id="000009")` 成功
    （副本 `manuscripts/B/b-proof-000000.md`），接下来 18 次 `own.land_manuscript`
    全被 `polish_copy_required` 拒（"你必须先 `open_polish_copy`"——它已经走过了）。

    ## 源标记怎么对上这条命题（与开稿侧同一枚记号）

    源标记是"被复制的那份稿的号"（`open_polish_copy` 的 `source`），没有号时是
    `stmt:<命题号>`。这一格按命题行能指向的源逐个比：
    `stmt:<命题号>` ∪ `manuscripts[*]` 那份稿的号 ∪ 行上 `manuscript_id`。
    （与 `closing._optimization_draft` 的 `source_key` 同一条口径。）

    ## 三态

    - `checked=False` ⇒ `tasks` 读不出来 / 台账读不出来（"没查成"，不是"没开过"）；
    - `checked=True, found=False` ⇒ 查过了：这一条没有开过优化副本；
    - `found=True` ⇒ `copies` 逐份给（新→旧），`mid` / `path` 是最新那一份
      在盘上存在的那一份（调用方要改的就是它）。
    """
    from . import statementledger as _SL
    from . import vsigns as _VS

    out: dict[str, Any] = {"checked": False, "found": False, "keys": [], "copies": [],
                           "mid": "", "path": "", "stale": [], "why": ""}
    sid = str(statement_id or "").strip()
    if not sid:
        out.update(checked=True, why="没给命题号 ⇒ 没有可查的副本（不是「没开过」）")
        return out
    got = _SL.by_id(store, stmt_id=sid)
    if not got.get("checked"):
        out["why"] = ("`statements` 读不出来 ⇒ 不知道这一条该配哪几份副本（没查成）："
                      + str(got.get("error") or got.get("reason") or ""))
        return out
    row = dict(got.get("row") or {}) if got.get("found") else {}
    keys: list[str] = [f"stmt:{sid}"]
    per = row.get("manuscripts")
    if isinstance(per, Mapping):
        for rel in per.values():
            try:
                one = str(_VS.manuscript_id_of(str(rel or "")) or "")
            except Exception:  # noqa: BLE001 —— 认不出号就不当源标记
                one = ""
            if one and one not in keys:
                keys.append(one)
    mid_own = str(row.get("manuscript_id") or "").strip()
    if mid_own and mid_own not in keys:
        keys.append(mid_own)
    out["keys"] = list(keys)
    tokens = _polish_tokens(store)
    if not tokens.get("checked"):
        out["why"] = str(tokens.get("why") or "`tasks.artifacts` 没查成")
        return out
    picked = [t for t in tokens["tokens"] if str(t.get("source") or "") in keys]
    if not picked:
        out.update(checked=True,
                   why=(f"查过了：stmt:{sid} 没有开过优化副本（按源标记 {keys} 在 "
                        f"{len(tokens['tokens'])} 条 polish 记录里一条都没命中）"))
        return out
    picked.sort(key=lambda t: str(t.get("at") or ""))
    out.update(checked=True, found=True, copies=list(reversed(picked)))
    base = str(root or getattr(store, "root", "") or "")
    live = [t for t in reversed(picked)
            if str(t.get("path") or "") and base
            and (Path(base) / str(t.get("path"))).is_file()]
    for one in picked:
        if one not in live:
            out["stale"].append({"mid": one.get("mid"), "path": one.get("path"),
                                 "at": one.get("at")})
    if live:
        out.update(mid=str(live[0].get("mid") or ""), path=str(live[0].get("path") or ""))
        out["why"] = (f"查过了：stmt:{sid} 开过 {len(picked)} 份优化副本，"
                      f"最新一份在盘上：`{out['path']}`（{live[0].get('at')}）")
    else:
        out["why"] = (f"查过了：stmt:{sid} 开过 {len(picked)} 份优化副本，但它们的文件"
                      "都不在盘上了 ⇒ 这一格没有可改的载体（不是「没开过」）")
    return out


def polish_source_reading(store: Any, *, manuscript: Any = "") -> dict[str, Any]:
    """这份稿有没有「优化副本」来源记录（`open_polish_copy` 写的那一枚）。

    读口只有 `tasks.artifacts`（与 `mss:` 同一张表、同一族记号）：扫所有行，找
    `kind=polish` 且稿号 / 路径对得上这一份的那一枚。三态：
      · `checked=True, found=True`  ⇒ 它是优化副本，`source_manuscript_id` 是源稿号；
      · `checked=True, found=False` ⇒ 查过，没有这份稿的记录（按"不是优化副本"处置）；
      · `checked=False`             ⇒ 没查成（没有 store / tasks 读不出来）——
        调用方不许把这一档折成"没有记录"再当成"不是优化副本"而不留痕。
    """
    out: dict[str, Any] = {"checked": False, "found": False, "manuscript_id": "",
                           "source_manuscript_id": "", "token": "", "why": ""}
    rel = str(manuscript or "").strip().replace("\\", "/")
    if not rel:
        out["why"] = "没给稿路径 ⇒ 不知道问哪一份"
        return out
    try:
        from . import vsigns as _VS

        mid = str(_VS.manuscript_id_of(rel) or "")
    except Exception:  # noqa: BLE001 —— 认不出号就只按路径匹配
        mid = ""
    if store is None:
        out["why"] = "没有 store ⇒ 读不到 `tasks.artifacts`"
        return out
    tokens = _polish_tokens(store)
    if not tokens.get("checked"):
        out["why"] = str(tokens.get("why") or "`tasks.artifacts` 没查成")
        return out
    out["checked"] = True
    for one in tokens["tokens"]:
        if ((mid and one.get("mid") == mid)
                or (rel and one.get("path") == rel)):
            out.update(found=True, manuscript_id=str(one.get("mid") or ""),
                       token=str(one.get("token") or ""),
                       source_manuscript_id=str(one.get("source") or ""),
                       why="")
            return out
    out["why"] = "`tasks.artifacts` 里没有这份稿的优化副本来源记录"
    return out


def opened_polish_sources(store: Any) -> dict[str, Any]:
    """已经开过优化稿的源稿 ⇒ `{checked, by_source: {源标记: [新稿号…]}, count, why}`。

    「源标记」与 `_record_polish_source` 写的那一枚 `source` 是同一个记号：源稿有稿号
    就是稿号，没有稿号（行上正文那一档）就是 `stmt:<命题号>`。`closing.
    statements_optimization_candidates` 用它给逐条 `optimization_open`，幂等判据只用
    这一处（"这一条开过没有"不许各判一次）。

    三态：`checked=False`（没有 store / `tasks` 读不出来）不是"一条都没开过"。
    """
    out: dict[str, Any] = {"checked": False, "by_source": {}, "count": 0, "why": ""}
    if store is None:
        out["why"] = "没有 store ⇒ 读不到 `tasks.artifacts`"
        return out
    tokens = _polish_tokens(store)
    if not tokens.get("checked"):
        out["why"] = str(tokens.get("why") or "`tasks.artifacts` 没查成")
        return out
    out["checked"] = True
    by: dict[str, list[str]] = {}
    for one in tokens["tokens"]:
        src = str(one.get("source") or "").strip()
        if not src:
            continue
        head = str(one.get("mid") or "")
        if head not in by.setdefault(src, []):
            by[src].append(head)
    out["by_source"] = {k: sorted(v) for k, v in sorted(by.items())}
    out["count"] = sum(len(v) for v in out["by_source"].values())
    if not out["count"]:
        out["why"] = "`tasks.artifacts` 里一条优化副本来源记录都没有"
    return out


#: 承接优化义务的 B 仍活着（可能继续洗/签/收录）；其余状态（done/stopped/failed…）
#: ⇒ 优化中回到“未优化”，允许新的 B 接单（2026-12-22 业主口径）。
OPTIMIZING_TASK_STATES = frozenset({
    "pending", "queued", "running", "waiting", "blocked", "in_progress", "assigned",
})

_OPTIMIZE_RESUME_PREFIX = "b-optimize-resume@"


def _token_state(token: Mapping[str, Any]) -> str:
    return str(token.get("state") or "optimizing")


def _set_token_state(text: str, state: str) -> str:
    """把一条 `mss:..#kind=polish..#state=..` 记号的 state 改写（append if absent）。"""
    parts = str(text or "").split("#")
    out = [parts[0]]
    seen = False
    for p in parts[1:]:
        if p.startswith("state="):
            out.append(f"state={state}"); seen = True
        else:
            out.append(p)
    if not seen:
        out.append(f"state={state}")
    return "#".join(out)


def _roster_live_names(root: Any) -> dict[str, Any]:
    """名册里仍未销号的实例名（`out/roster/<owner>.jsonl` 折叠；retired 名单里的算已销号）。"""
    out: dict[str, Any] = {"checked": False, "live": set(), "why": ""}
    base = Path(str(root or ""))
    folder = base / "out" / "roster"
    if not str(root or "") or not folder.is_dir():
        # 还没建过名册 ⇒ 没有在册实例（空集，不是“没查成”）；有 token 的 B 不在册 ⇒ 复位未优化。
        out.update(checked=True, live=set(), why="名册目录不在盘上（按无在册实例）")
        return out
    try:
        from .secretary_roster_read import _fold_roster

        live: set[str] = set()
        retired: set[str] = set()
        for p in sorted(folder.glob("*.jsonl")):
            name = p.name
            if name.endswith(("-index.jsonl", "-retired.jsonl", "-surfaces.jsonl")):
                continue
            try:
                rows = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
            except Exception:  # noqa: BLE001
                continue
            for item in _fold_roster(rows):
                nm = str(item.get("name") or "")
                if not nm:
                    continue
                if item.get("retired"):
                    retired.add(nm)
                else:
                    live.add(nm)
        for p in sorted(folder.glob("*-retired.jsonl")):
            try:
                rows = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
            except Exception:  # noqa: BLE001
                continue
            for r in rows:
                nm = str(r.get("name") or "")
                if nm:
                    retired.add(nm)
        out.update(checked=True, live=live - retired)
    except Exception as exc:  # noqa: BLE001
        out["why"] = f"名册读不出来（{type(exc).__name__}: {exc}）"
    return out


def polish_progress(store: Any, *, keys: Any = (), statement_id: Any = "",
                    source_key: Any = "", optimized: bool = False) -> dict[str, Any]:
    """优化状态与 B 任务台账直连的读口（`{checked,state,label,copies,active_copies,active_tasks,why}`）。

    - 有 B 任务仍活着且它开过这份稿的副本 ⇒ `state="optimizing"`（优化中）；
    - 承接的 B 已收工/被停（任务不在 `OPTIMIZING_TASK_STATES`）而稿仍未洗 ⇒
      `state="unoptimized"`（未优化；若已有副本，继续既有副本、不重复开新副本）；
    - 稿已洗过 ⇒ `state="optimized"`（已完成）。
    """
    out: dict[str, Any] = {"checked": False, "state": "", "label": "", "copies": [],
                           "active_copies": [], "active_tasks": [], "why": ""}
    tokens = _polish_tokens(store)
    if not tokens.get("checked"):
        out["why"] = str(tokens.get("why") or "`tasks.artifacts` 没查成")
        return out
    key_set = {str(k or "").strip() for k in (keys or ()) if str(k or "").strip()}
    if statement_id:
        from . import statementledger as _SL
        from . import vsigns as _VS

        key_set.add(f"stmt:{statement_id}")
        got = _SL.by_id(store, stmt_id=str(statement_id))
        if got.get("checked") and got.get("found"):
            row = dict(got.get("row") or {})
            mid = str(row.get("manuscript_id") or "").strip()
            if mid:
                key_set.add(mid)
            for rel in (row.get("manuscripts") or {}).values():
                try:
                    pid = str(_VS.manuscript_id_of(str(rel or "")) or "").strip()
                except Exception:  # noqa: BLE001
                    pid = ""
                if pid:
                    key_set.add(pid)
    if source_key:
        key_set.add(str(source_key).strip())
    try:
        tasks = [dict(r) for r in store.rows("tasks")] if store is not None else []
    except Exception as exc:  # noqa: BLE001 —— 读不出来 = 没查成
        out["why"] = f"`tasks` 读不出来（{type(exc).__name__}: {exc}）⇒ 没查成"
        return out
    status = {str(r.get("task_id") or ""): str(r.get("status") or "") for r in tasks}
    root = str(getattr(store, "root", "") or "")
    roster = _roster_live_names(root)
    live_names = roster.get("live") or set()
    picked = [t for t in (tokens.get("tokens") or [])
              if str(t.get("source") or "") in key_set]
    active = [t for t in picked
              if _token_state(t) != "unoptimized"
              and status.get(str(t.get("task_id") or ""), "") in OPTIMIZING_TASK_STATES]
    returned: list[str] = []
    for r in tasks:
        key = str(r.get("input_key") or "")
        if not key.startswith(_OPTIMIZE_RESUME_PREFIX):
            continue
        if str(r.get("item_state") or "") == "done" or str(r.get("status") or "") == "done":
            continue
        payload = key[len(_OPTIMIZE_RESUME_PREFIX):]
        src, _sep, mid = payload.partition("@")
        inst = str(r.get("instance") or "")
        if (src in key_set or mid in key_set) and inst and inst in live_names:
            returned.append(str(r.get("task_id") or ""))
    out.update(
        checked=True,
        copies=sorted({str(t.get("mid") or "") for t in picked if t.get("mid")}),
        active_copies=sorted({str(t.get("mid") or "") for t in active if t.get("mid")}),
        active_tasks=sorted({str(t.get("task_id") or "") for t in active
                             if t.get("task_id")} | {x for x in returned if x}),
    )
    if optimized:
        out.update(state="optimized", label="已完成")
    elif active or returned:
        out.update(state="optimizing", label="优化中")
    else:
        out.update(state="unoptimized", label="未优化")
    out["why"] = (
        f"{out['label']}：来源记录 {len(picked)} 份、仍活着的优化任务 {out['active_tasks'] or '无'}"
        + ("（续跑：优化义务已送回对应 B，板项 %s）" % "、".join(returned) if returned else "")
        + ("（承接的 B 已收工/被停且仍未洗：已有副本的继续既有副本，不重复开）" if picked and not active
           and not returned and not optimized else ""))
    return out


def _reset_inherited_optimization_state(store: Any) -> dict[str, Any]:
    """继承落盘后：任何 polish 记号的 state 一律写回 `unoptimized`（继承不携带“优化中”）。"""
    out: dict[str, Any] = {"checked": False, "reset": [], "write_count": 0, "why": ""}
    if store is None:
        out["why"] = "没有 store"
        return out
    try:
        rows = [dict(r) for r in store.rows("tasks")]
    except Exception as exc:  # noqa: BLE001
        out["why"] = f"tasks 读不出来（{type(exc).__name__}: {exc}）"
        return out
    todo: list[tuple[str, list[str]]] = []
    for r in rows:
        arts = list(r.get("artifacts") or ())
        new = [_set_token_state(a, "unoptimized") if str(a).startswith("mss:") and "#kind=polish" in str(a) else a for a in arts]
        if new != arts:
            todo.append((str(r.get("task_id") or ""), new))
    if todo:
        try:
            with store.tx("tasks", actor="inherit", note="inherit: 优化中→未优化") as tx:
                for tid, arts in todo:
                    cur = tx.find("tasks", task_id=tid)
                    if cur is not None:
                        cur["artifacts"] = arts
                        tx.upsert("tasks", cur)
        except Exception as exc:  # noqa: BLE001
            out["why"] = f"复位写盘失败（{type(exc).__name__}: {exc}）"
            return out
    out.update(checked=True, reset=[tid for tid, _ in todo], write_count=len(todo))
    return out


def _reconcile_optimizing_on_startup(store: Any, conductor: Any, *, root: Any = "",
                                    apply: bool = True) -> dict[str, Any]:
    """自愈 S6（续跑）：台账里“优化中”的 polish 记号 ——

    - 对应 B 仍在名册（未销号）⇒ 把义务送回给它（开 `b-optimize-resume@<source>@<mid>`
      板项，定向到该 B 实例；状态保持 优化中）；
    - 对应 B 已销号/不在名册/无实例 ⇒ 复位 token state=unoptimized（状态变未优化，
      允许重新接单）；
    - 名册读不出来 ⇒ 不猜、不改（checked=False）。
    """
    out: dict[str, Any] = {"checked": False, "rows": [], "returned": [], "reset": [],
                           "expired_resume": [],
                           "snapshot": {}, "readback": [], "write_count": 0, "why": ""}
    tokens = _polish_tokens(store)
    if not tokens.get("checked"):
        out["why"] = str(tokens.get("why") or "tasks.artifacts 没查成")
        return out
    base = str(root or getattr(store, "root", "") or "")
    roster = _roster_live_names(base)
    if not roster.get("checked"):
        out["why"] = str(roster.get("why") or "名册读不出来 ⇒ 续跑不猜")
        return out
    live = roster.get("live") or set()
    try:
        tasks = [dict(r) for r in store.rows("tasks")]
    except Exception as exc:  # noqa: BLE001
        out["why"] = f"tasks 读不出来（{type(exc).__name__}: {exc}）"
        return out
    by = {str(r.get("task_id") or ""): r for r in tasks}
    seen: set[str] = set()

    def _wake_b(recipient_task: str, item_id: str, key: str) -> dict[str, Any]:
        if conductor is None:
            return {"attempted": False, "started": False, "reason": "没有 conductor"}
        try:
            return dict(conductor._ensure_consumer(
                item_id=item_id, kind="notice", recipient=str(recipient_task or ""),
                called_by="selfheal", input_key=key) or {})
        except Exception as exc:  # noqa: BLE001
            return {"attempted": False, "started": False,
                    "reason": f"{type(exc).__name__}: {exc}"}

    def _bind_and_wake(item_id: str, recipient_task: str, key: str) -> dict[str, Any]:
        """把续跑板项挂到对应 B 的任务行下（收件人），再叫醒它；无父的 B 板项会被当成
        “同角色顶趟在跑”而挡住 resume_refusal，所以必须先归到具体 B 任务。"""
        if not recipient_task:
            return _wake_b(recipient_task, item_id, key)
        try:
            with store.tx("tasks", actor="selfheal", note="selfheal S6: 续跑板项归到对应 B") as tx:
                cur = tx.find("tasks", task_id=item_id)
                if cur is not None and str(cur.get("parent_task_id") or "") != recipient_task:
                    cur["parent_task_id"] = recipient_task
                    tx.upsert("tasks", cur)
        except Exception as exc:  # noqa: BLE001
            return {"attempted": False, "started": False,
                    "reason": f"续跑板项归属写失败（{type(exc).__name__}: {exc}）"}
        return _wake_b(recipient_task, item_id, key)

    for t in tokens.get("tokens") or []:
        if _token_state(t) == "unoptimized":
            continue
        source = str(t.get("source") or "").strip()
        mid = str(t.get("mid") or "").strip()
        if not source or not mid:
            continue
        key_pair = f"{source}@{mid}"
        if key_pair in seen:
            continue
        seen.add(key_pair)
        task = by.get(str(t.get("task_id") or ""), {})
        inst = str(task.get("instance") or "").strip()
        key = _OPTIMIZE_RESUME_PREFIX + key_pair
        if inst and inst in live:
            existing = next((r for r in tasks
                             if str(r.get("input_key") or "") == key
                             and str(r.get("item_state") or "") != "done"
                             and str(r.get("status") or "") != "done"), None)
            if existing is not None:
                wake = _bind_and_wake(str(existing.get("task_id") or ""),
                                      str(t.get("task_id") or ""), key)
                out["returned"].append({"source": source, "mid": mid, "instance": inst,
                                        "item_id": str(existing.get("task_id") or ""),
                                        "existing": True, "wake": wake})
                out["rows"].append({"status": "nothing", "key": key,
                                    "why": f"续跑义务已在板上（{existing.get('task_id')}）"})
                continue
            if not apply:
                out["rows"].append({"status": "planned", "key": key,
                                    "why": f"计划把优化义务送回 B {inst}"})
                continue
            if conductor is None:
                out["rows"].append({"status": "unrepairable", "key": key,
                                    "why": "没有 conductor ⇒ 续跑义务送不回"})
                continue
            item = conductor.open_item(
                kind="notice", role="B", expects="work", action="notice",
                summary=f"续跑：把优化义务送回给 B {inst}（源 {source} / 副本 {mid}）",
                called_by="selfheal", parent_task_id=None, depth=1,
                input_key=key, recipient_instance=inst)
            body = (f"续跑自愈：源稿 `{source}` 的优化副本 `{mid}` 在上一趟/台账里处于"
                    f"「优化中」，承接的 B 实例 `{inst}` 仍在名册（未销号）。按续跑口径，"
                    "这份优化义务送回给你：请继续在这份副本上优化 → 送 V 重签 → 精准替换；"
                    "不要另开第二份副本（状态仍是优化中）。")
            conductor.set_item_detail(item, body)
            wake = _bind_and_wake(item, str(t.get("task_id") or ""), key)
            out["returned"].append({"source": source, "mid": mid, "instance": inst,
                                    "item_id": item, "existing": False, "wake": wake})
            out["write_count"] = int(out["write_count"]) + 1
            out["rows"].append({"status": "healed", "key": key, "item_id": item,
                                "why": f"续跑：优化义务已送回 B {inst}"})
        else:
            if not apply:
                out["rows"].append({"status": "planned", "key": key,
                                    "why": f"B {inst or '(无实例)'} 已销号/不在册 ⇒ 计划复位未优化"})
                continue
            tid = str(t.get("task_id") or "")
            row = by.get(tid)
            if row is None:
                out["rows"].append({"status": "unrepairable", "key": key,
                                    "why": "来源 token 的任务行不在账 ⇒ 复位不了"})
                continue
            arts = list(row.get("artifacts") or ())
            new = [_set_token_state(a, "unoptimized")
                   if str(a).startswith(f"mss:{mid}#") and "#kind=polish" in str(a)
                   and "#source=" in str(a) and f"#source={source}" in str(a) else a
                   for a in arts]
            if new == arts:
                out["rows"].append({"status": "nothing", "key": key,
                                    "why": "token 已是未优化（无需复位）"})
                continue
            try:
                with store.tx("tasks", actor="selfheal", note="selfheal S6: 优化中→未优化") as tx:
                    cur = tx.find("tasks", task_id=tid)
                    if cur is not None:
                        cur["artifacts"] = new
                        tx.upsert("tasks", cur)
            except Exception as exc:  # noqa: BLE001
                out["rows"].append({"status": "unrepairable", "key": key,
                                    "why": f"复位写盘失败（{type(exc).__name__}: {exc}）"})
                continue
            out["reset"].append({"source": source, "mid": mid,
                                 "instance": inst or "(无实例)", "key": key})
            out["write_count"] = int(out["write_count"]) + 1
            # 同一 task 里可能有多条 token（如一份稿多个副本）：把本行的新快照回写进内存表，
            # 下一条 token 复位时基于最新 artifacts 合并；否则后写覆盖前写，只剩最后一条复位。
            row["artifacts"] = new
            by[tid] = row
            # 对应 B 已销号/不在册：旧续跑板项也不许留在板上冒充待办（否则 60 条 pending 永不消）。
            if conductor is not None:
                for r0 in tasks:
                    if (str(r0.get("input_key") or "") == key
                            and str(r0.get("item_state") or "") != "done"
                            and str(r0.get("status") or "") != "done"):
                        try:
                            exp = conductor.expire_item(
                                str(r0.get("task_id") or ""),
                                why=("对应 B 已销号/不在册 ⇒ 优化中复位为未优化，"
                                     "续跑义务撤回"),
                                by_task_id=str(t.get("task_id") or ""))
                            out["expired_resume"].append(
                                {"item_id": str(r0.get("task_id") or ""),
                                 "state": str(exp.get("state") or ""),
                                 "closed": bool(exp.get("closed"))})
                        except Exception:  # noqa: BLE001
                            pass
            out["rows"].append({"status": "healed", "key": key,
                                "why": f"B {inst or '(无实例)'} 已销号/不在册 ⇒ 优化中复位为未优化"})
    out["checked"] = True
    if out["returned"] or out["reset"]:
        out["why"] = (f"续跑：送回 {len(out['returned'])} 条给在册 B，"
                      f"复位 {len(out['reset'])} 条为未优化")
    else:
        out["why"] = "没有需要续跑处理的优化中 token"
    return out
