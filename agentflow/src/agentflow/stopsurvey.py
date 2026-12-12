# -*- coding: utf-8 -*-
"""停一支之前的一次受控结算：把这一支"已落盘、还没入账"的产出按事实记进账。

## 为什么要有这一步（真机 `projects/my-research-3`，2026-12-12）

`conductor.stop` 的两条被停分支里有 3 条"已产出未入账"：

- `exp:000160` / `exp:000161`：跑一半被开关杀掉，行上 `exit_code=None`、
  `result=inconclusive`、`status=active` —— 台账里看着像"还在活着的证据"；
- `t-000006` 的签 `e-proof-000061`：`tasks.artifacts` 里写着 `via=sign_issued`，
  而 V 的颁发表里对不上这一份正文 sha。

`dispose` 只写任务行终态，产出留在盘上、收口读数丢了。于是"停了"与"这一支
到底产出了什么"在账上分家。这一步补的就是那一格：停之前先结算。

## 口径（三条，缺一条都会变成另一种假读数）

1. 事实入账：`exit_code=None` 的实验行按 `run_failed` 撤销（它确实没跑完，读数
   不该再算证据）；盘上有稿、产物台账里没有它的行 ⇒ 补一条归属登记。两件事都写
   真正的台账（`experiments` 表 / `ARTIFACTS.jsonl`），不是只写一份报告。
2. 结果不猜：判不了的一律记 `unknown` 并留理由 —— 缺 `code_hash` 的实验行不撤、
   记号没带路径的稿不登记、签对不上不替它改判"没签"。
3. 反真空：这一支一件可结算的东西都没有 ⇒ 一个字节都不写（不造空行、不写空台账）。

## 签的对账为什么只读不写

签是 V 的事实，不是停机这一步能补的。这里只用 `manuscriptsubmission.submission_reading`
把三态读出来（`signed` / `unsigned` / `unknown`），并把"记号自称 `sign_issued`
而签表对不上"单列成 `mismatch` —— 让停完之后读得到"这一支有一条签对不上"，
而不是替它把签补上或抹掉。

## 落点

每跑一次结算、只要有需要记账的条目，就往 `<工作区>/runs/stop-settlement.jsonl`
追加一行（append-only，一行一次停）。这是审计面；真正的台账写入在上面那两处。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from . import artifacts as ART
from . import manuscriptown as MOWN
from . import manuscriptsubmission as MSUB
from . import schema as S
from .agent_e.void_experiment import void_trail_for

#: 结算审计的落点（与 `stop-history.jsonl` 同一个 `runs/` 目录）。
LEDGER_NAME = "stop-settlement.jsonl"
#: 结算这一笔的 actor 名（写进实验行的 `voided_by` 与产物台账的 `producer` 兜底）。
DEFAULT_ACTOR = "conductor.stop"
#: 实验行"没跑完"的判据：行还 active 且从来没拿到退出码。唯一一处。
def unfinished_experiment(row: Mapping[str, Any]) -> bool:
    """这一行是"跑一半被停掉"的那种吗（唯一判据，读的是行上的事实）。

    `exit_code is None` = 这一趟从来没给出退出码（跑完了才有）。`status` 已 `voided`
    的不算候选：撤销是 append-only 的，第二次结算不许再撤一次。
    """
    return (not S.experiment_is_voided(row)) and row.get("exit_code") is None


def ledger_path(root: Any) -> Path:
    """结算审计落在哪：`<工作区>/runs/stop-settlement.jsonl`。"""
    return Path(str(root or "")) / "runs" / LEDGER_NAME


def _branch_rows(conductor: Any, scope: str) -> tuple[list[dict[str, Any]], str]:
    """这一停的作用面里有哪些任务行（`(rows, 判不出来的原因)`）。

    有 scope ⇒ 用 `Conductor.subtree_postorder`（销号次序的同一份实现，含根自己）；
    没有 scope（全工作区）⇒ 台账里的全部代理行（板项行不碰，与 `dispose` 同一条纪律）。
    """
    store = getattr(conductor, "store", None)
    if scope:
        look = getattr(conductor, "subtree_postorder", None)
        if not callable(look):
            return [], "这个主控没有 `subtree_postorder` ⇒ 判不了这一支"
        got = dict(look(scope) or {})
        if not got.get("checked"):
            return [], str(got.get("reason") or "子树判不了")
        return [dict(r) for r in got.get("rows") or ()], ""
    try:
        rows = [dict(r) for r in store.rows("tasks")]
    except Exception as exc:  # noqa: BLE001 —— 读不成不是"没有产出"
        return [], f"`tasks` 读不出来（{type(exc).__name__}: {exc}）"
    keep = getattr(conductor, "_is_instance_row", None)
    if callable(keep):
        rows = [r for r in rows if keep(r)]        # 板项行不是"产出这一支的活"
    return rows, ""


def _settle_experiments(store: Any, branch: Sequence[str], *, scope: str,
                        why: str, actor: str,
                        status_of: Mapping[str, str] | None = None) -> dict[str, Any]:
    """把这一支"没跑完"的实验行按 `run_failed` 撤销（缺证据的记 unknown）。"""
    out: dict[str, Any] = {"checked": False, "candidates": 0, "voided": [],
                           "unknown": [], "kept": 0, "why": ""}
    try:
        rows = [dict(r) for r in store.rows("experiments")]
    except Exception as exc:  # noqa: BLE001 —— 读不成是"没查成"
        out["why"] = f"`experiments` 读不出来（{type(exc).__name__}: {exc}）⇒ 这一格没查成"
        return out
    ids = {str(t) for t in branch}
    cands = [r for r in rows
             if str(r.get("owner_task") or "") in ids and unfinished_experiment(r)]
    out.update(checked=True, candidates=len(cands),
               kept=len([r for r in rows if str(r.get("owner_task") or "") in ids]) - len(cands))
    at = S.now_iso()
    updates: list[dict[str, Any]] = []
    for row in cands:
        eid = str(row.get("experiment_id") or "")
        owner = str(row.get("owner_task") or "")
        code_to = str(row.get("code_hash") or "").strip().lower()
        if not S.is_full_sha256(code_to):
            # 撤销五格里的 `voided_code_to` 只收 64 位整串（16 位截断值 / 路径当场拒，
            # `schema.Experiment.validate` 是判据本体）。拿不到合格指纹就不撤：这一条
            # 记 unknown 并留原值，让读的人知道该去补 `code_hash`，而不是猜一个 sha。
            out["unknown"].append({
                "experiment_id": eid, "owner_task": owner,
                "why": ("行上的 `code_hash` 不是 64 位整串"
                        f"（{code_to or '空'}）⇒ 撤销五格里的 `voided_code_to` 没有可填的"
                        " sha；这一条按 unknown 记，不撤（不猜）")})
            continue
        # 只写盘上能核的事实：这一行从来没有退出码（跑完了才有）。不写"被这一停打断"
        # —— 那一句要拿"停的那一刻这一趟还在跑"作证据，而停之后再读台账已经读不到它。
        reason_text = (f"停机结算：这一行从来没有退出码（`exit_code=None`，结果未知）"
                       f"⇒ 它的读数不再算证据（停 {scope or '全工作区'} 时处置）")
        trail = void_trail_for(row=row, reason_code=S.VOID_REASON_CODE_RUN_FAILED,
                               why=reason_text, actor=actor, at=at,
                               code_hash_to=code_to, actor_task=owner)
        updated = dict(row)
        updated.update(trail)
        try:
            S.row_from_dict("experiments", updated).validate()
        except ValueError as exc:
            out["unknown"].append({
                "experiment_id": eid, "owner_task": owner,
                "why": f"撤销五格被 schema 拒（{exc}）⇒ 不落库、按 unknown 记"})
            continue
        updates.append(updated)
        out["voided"].append({
            "experiment_id": eid, "owner_task": owner,
            "owner_status": str((status_of or {}).get(owner) or ""),
            "void_reason_code": S.VOID_REASON_CODE_RUN_FAILED,
            "voided_at": at, "exit_code": None})
    if updates:
        try:
            with store.tx("experiments", actor=actor,
                          note="stop.settle:unfinished_experiments") as tx:
                for updated in updates:
                    tx.upsert("experiments", updated,
                              note="stop.settle:unfinished_experiments")
        except Exception as exc:  # noqa: BLE001 —— 写不成是"没查成"，如实报
            out["why"] = (f"撤销写不进去（{type(exc).__name__}: {exc}）⇒ "
                          f"{len(updates)} 条实验行仍停在 active")
            out["voided"] = []
    return out


def _branch_tokens(rows: Sequence[Mapping[str, Any]]) -> list[tuple[str, dict[str, Any]]]:
    """这一支的 `tasks.artifacts` 里所有可读的 `mss:` 记号：`[(task_id, 记号结构)]`。

    用 `agent_f.submission.submissions_of` 解析（唯一实现）：`kind=polish` 的来源记录
    不是提交，它自己会跳过。
    """
    from .agent_f import submission as SUB

    out: list[tuple[str, dict[str, Any]]] = []
    for row in rows:
        tid = str(row.get("task_id") or "")
        try:
            tokens, _problems = SUB.submissions_of(row.get("artifacts"))
        except Exception:  # noqa: BLE001 —— 坏记号不让整支结算崩掉
            continue
        for rec in (tokens or {}).values():
            out.append((tid, dict(rec)))
    return out


def _reconcile_signs(store: Any, root: Any, tokens: Sequence[tuple[str, dict[str, Any]]],
                     *, root_task_id: str) -> dict[str, Any]:
    """签的对账：记号自称签过，就问 V 的颁发表（三态，绝不折平）。"""
    out: dict[str, Any] = {"checked": True, "rows": [], "signed": 0,
                           "mismatch": 0, "unsigned": 0, "unknown": 0, "why": ""}
    for tid, rec in tokens:
        rel = str(rec.get("path") or "")
        mid = str(rec.get("manuscript_id") or "")
        via = str(rec.get("via") or "")
        body_sha = str(rec.get("body_sha") or "")
        if not rel and not mid:
            continue
        kwargs: dict[str, Any] = {"manuscript": rel} if rel else {"manuscript_id": mid}
        try:
            reading = dict(MSUB.submission_reading(store, root, **kwargs) or {})
        except Exception as exc:  # noqa: BLE001 —— 读不成是 unknown，不是"没签"
            out["unknown"] += 1
            out["rows"].append({"task_id": tid, "manuscript": rel, "manuscript_id": mid,
                                "body_sha": body_sha, "token_via": via,
                                "sign_state": MSUB.SIGN_UNKNOWN,
                                "outcome": "unknown",
                                "why": f"签表与提交记号读不成（{type(exc).__name__}: {exc}）"})
            continue
        state = MSUB.sign_state_of(reading)
        claimed = bool(via) or bool(rec.get("sign_sha"))
        if state == MSUB.SIGN_SIGNED:
            outcome = "signed"
            out["signed"] += 1
        elif state == MSUB.SIGN_UNKNOWN:
            outcome = "unknown"
            out["unknown"] += 1
        elif claimed:
            # 记号说这一份签过（`via=sign_issued`），而颁发表里没有这一份正文的签 ——
            # 这就是"产物上有 sign_sha、台账对不上"那一档，单列出来，不改任何一边。
            outcome = "mismatch"
            out["mismatch"] += 1
        else:
            outcome = "unsigned"
            out["unsigned"] += 1
        out["rows"].append({
            "task_id": tid, "manuscript": str(reading.get("manuscript") or rel),
            "manuscript_id": mid, "body_sha": body_sha,
            "token_via": via, "claimed_sign": bool(claimed),
            "sign_state": state, "outcome": outcome,
            "why": str(reading.get("why") or ""),
            "problems": list(reading.get("problems") or ()),
        })
    out["root_task_id"] = root_task_id
    return out


def _manuscript_kind(rel: str) -> str:
    """稿的产物类别：能认族就写 `<族>manuscript`，认不出就用泛称 `manuscript`。"""
    try:
        from . import manuscriptfamily as MF

        fam = str(MF.classify_manuscript(rel).get("name_family") or "")
        if fam:
            return f"{MF.prefix_of(fam)}manuscript"
    except Exception:  # noqa: BLE001 —— 认不出族不是错误，退到泛称
        pass
    return "manuscript"


def _register_manuscripts(root: Any, store: Any, rows: Sequence[Mapping[str, Any]],
                          tokens: Sequence[tuple[str, dict[str, Any]]]) -> dict[str, Any]:
    """稿的归属登记：盘上有这一份、产物台账里没有它的行 ⇒ 补一条（补不上记 unknown）。"""
    out: dict[str, Any] = {"checked": True, "rows": [], "registered": 0,
                           "already": 0, "missing": 0, "unknown": 0, "refused": 0,
                           "why": ""}
    try:
        entries, bad = ART.read_ledger(root)
    except Exception as exc:  # noqa: BLE001 —— 台账读不成是"没查成"
        out.update(checked=False,
                   why=f"产物台账读不出来（{type(exc).__name__}: {exc}）⇒ 这一格没查成")
        return out
    if bad:
        out["why"] = f"产物台账里有 {len(bad)} 行读不出来（不静默）"
    known: dict[str, dict[str, Any]] = {}
    for entry in entries or ():
        rel = str(entry.get("path") or "")
        if rel:
            known.setdefault(rel, dict(entry))
    role_of = {str(r.get("task_id") or ""): str(r.get("role") or "") for r in rows}
    for tid, rec in tokens:
        rel = str(rec.get("path") or "")
        if not rel:
            out["unknown"] += 1
            out["rows"].append({"task_id": tid, "manuscript": "",
                                "outcome": "unknown",
                                "why": ("这条 `mss:` 记号没带 `path=` ⇒ 找不到是哪一份稿；"
                                        "归属按 unknown 记，不猜")})
            continue
        full = Path(str(root)) / rel
        if not full.is_file():
            out["missing"] += 1
            out["rows"].append({"task_id": tid, "manuscript": rel,
                                "outcome": "missing",
                                "why": "盘上没有这一份稿（记号指着的文件不在）"})
            continue
        owner = MOWN.owner_reading(root, rel)
        row: dict[str, Any] = {"task_id": tid, "manuscript": rel,
                               "owner": str(owner.get("owner") or ""),
                               "owner_checked": bool(owner.get("checked")),
                               "owner_why": str(owner.get("why") or "")}
        if rel in known:
            row.update(outcome="already_registered",
                       ledger_task_id=str(known[rel].get("task_id") or ""),
                       why="产物台账里已有这一份的行（归属已入账，不再写第二条）")
            out["already"] += 1
            out["rows"].append(row)
            continue
        producer = role_of.get(tid) or DEFAULT_ACTOR
        got, problem = ART.record_or_problem(
            root, path=rel, producer=str(producer), kind=_manuscript_kind(rel),
            task_id=tid, store=store,
            note=(f"停机结算：这一支被停之前，稿已落盘而产物台账里没有它的行 ⇒ "
                  f"补登记归属（{tid}）"))
        if problem:
            out["refused"] += 1
            row.update(outcome="refused", why=problem)
        else:
            out["registered"] += 1
            row.update(outcome="registered", ledger_task_id=tid,
                       why="已补一条归属登记（task_id = 这一支那一趟）")
        out["rows"].append(row)
    return out


def _has_items(exp: Mapping[str, Any], signs: Mapping[str, Any],
               mss: Mapping[str, Any]) -> bool:
    """这一次结算有没有"需要记账"的条目（反真空的唯一判据）。

    只算"写了台账"与"读出来是冲突/判不了"的那几档：一条已经签好、台账里也已经
    登记过的稿不是新事实，不为它写空行。
    """
    if exp.get("voided") or exp.get("unknown"):
        return True
    if mss.get("registered") or mss.get("unknown") or mss.get("refused"):
        return True
    return bool(signs.get("mismatch") or signs.get("unknown"))


def _append_ledger(root: Any, line: Mapping[str, Any]) -> tuple[bool, str]:
    """把这一笔结算追加进 `runs/stop-settlement.jsonl`；返回 `(写成了没有, 问题)`。"""
    try:
        path = ledger_path(root)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(dict(line), ensure_ascii=False, default=str) + "\n")
    except OSError as exc:
        return False, f"{type(exc).__name__}: {exc}"
    return True, ""


def settle_before_stop(conductor: Any, *, scope_task_id: str = "", why: str = "",
                       by: str = "", sid: str = "") -> dict[str, Any]:
    """停一支之前的一次受控结算（`conductor.stop` 在 `dispose` 之前调这一步）。

    返回 `{checked, scope, branch, experiments, signs, manuscripts, wrote, ledger, why}`。
    `checked=False` = 结算没走成（判不了这一支 / 读不到台账），调用方如实报，不许
    折成"没有产出"。不抛：停这个动作不许被结算的异常带走。
    """
    scope = str(scope_task_id or "")
    actor = str(by or "") or DEFAULT_ACTOR
    store = getattr(conductor, "store", None)
    root = str(getattr(store, "root", "") or "")
    out: dict[str, Any] = {"checked": False, "scope": scope, "branch": [],
                           "experiments": {}, "signs": {}, "manuscripts": {},
                           "wrote": False, "ledger": str(ledger_path(root)),
                           "why": ""}
    if store is None or not root:
        out["why"] = "没有 store 或没有工作区根 ⇒ 结算没查成"
        return out
    rows, problem = _branch_rows(conductor, scope)
    if problem:
        out["why"] = f"这一停的作用面判不了（{problem}）⇒ 结算没查成（不是「没有产出」）"
        return out
    branch = [str(r.get("task_id") or "") for r in rows if str(r.get("task_id") or "")]
    tokens = _branch_tokens(rows)
    status_of = {str(r.get("task_id") or ""): str(r.get("status") or "") for r in rows}
    exp = _settle_experiments(store, branch, scope=scope, why=why, actor=actor,
                              status_of=status_of)
    signs = _reconcile_signs(store, root, tokens, root_task_id=scope)
    mss = _register_manuscripts(root, store, rows, tokens)
    wrote = bool(exp.get("voided")) or bool(mss.get("registered"))
    out.update(checked=True, branch=branch, experiments=exp, signs=signs,
               manuscripts=mss)
    if _has_items(exp, signs, mss):
        line = {"at": S.now_iso(), "scope": scope, "why": str(why or ""),
                "by": actor, "sid": str(sid or ""), "branch": branch,
                "experiments": exp, "signs": signs, "manuscripts": mss}
        ok, problem = _append_ledger(root, line)
        out["wrote"] = wrote or ok
        if not ok:
            out["why"] = (f"结算审计写不进去（{problem}）⇒ 台账里那几笔已写，"
                          "但这一停的结算读数没落盘")
    if exp.get("checked") is False or mss.get("checked") is False:
        out["checked"] = False
        out["why"] = out["why"] or "有台账没读成 ⇒ 这一停的结算没查全"
    return out
