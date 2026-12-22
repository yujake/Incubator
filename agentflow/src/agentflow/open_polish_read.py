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


def polish_progress(store: Any, *, keys: Any = (), statement_id: Any = "",
                    source_key: Any = "", optimized: bool = False) -> dict[str, Any]:
    """优化状态与 B 任务台账直连的读口（`{checked,state,label,copies,active_copies,active_tasks,why}`）。

    - 有 B 任务仍活着且它开过这份稿的副本 ⇒ `state="optimizing"`（优化中）；
    - 承接的 B 已收工/被停（任务不在 `OPTIMIZING_TASK_STATES`）而稿仍未洗 ⇒
      `state="unoptimized"`（未优化，接受新的开优化请求）；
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
    picked = [t for t in (tokens.get("tokens") or [])
              if str(t.get("source") or "") in key_set]
    active = [t for t in picked
              if status.get(str(t.get("task_id") or ""), "") in OPTIMIZING_TASK_STATES]
    out.update(
        checked=True,
        copies=sorted({str(t.get("mid") or "") for t in picked if t.get("mid")}),
        active_copies=sorted({str(t.get("mid") or "") for t in active if t.get("mid")}),
        active_tasks=sorted({str(t.get("task_id") or "") for t in active
                             if t.get("task_id")}),
    )
    if optimized:
        out.update(state="optimized", label="已完成")
    elif active:
        out.update(state="optimizing", label="优化中")
    else:
        out.update(state="unoptimized", label="未优化")
    out["why"] = (
        f"{out['label']}：来源记录 {len(picked)} 份、仍活着的优化任务 {out['active_tasks'] or '无'}"
        + ("（承接的 B 已收工/被停且仍未洗，接受新的开优化请求）" if picked and not active
           and not optimized else ""))
    return out
