# -*- coding: utf-8 -*-
"""`repair --fix-proof-history`：把 `proof_history[*].text` 修回条目自己记的那个 sha。

## 为什么需要这条命令（2026-12-10）

继承写入侧的同一形态（`inherit_renumber` 把历史正文里的旧命题号重编号）在真机
`projects/my-research-2` 留下了 7 条坏条目（5 条命题：64 两处、65、68 两处、73、74）。
证据与逐条读数在 `temp/e1_probe/REPORT.md`：源工作区按 sha 能 7/7 逐字节取回；
产品现有的三条写口都修不了已有历史条目（通用写口拒 `statements`、
`amend_statement_meta` 白名单只有状态/种类/理由、register/refute 只追加）。

## 修法（只认 sha，不认相似度）

- 坏条目的判据只有一条：`proof_sha(text) != entry["sha"]`。相等的一律不动。
- 取回顺序：源工作区同一行的 `proof_history`（按条目 sha 配对）→ 源工作区
  `manuscripts/` 下某份稿的 `## 证明` → 本工作区 `manuscripts/` 下某份稿的
  `## 证明`。每个候选都必须先用同一把尺 `proofregistry.proof_sha` 算回条目 sha；
  一个都对不上就记 `unrecoverable`，不猜、不拿最像的那一份顶替。
- 源工作区从 `data/inherit-ledger.json` 的 `sources` 反查：台账的
  `tables.statements` 是「源命题号 → 目标命题号」，这里反过来建
  「目标 → 源」的索引；`--from` 可以显式点名，对不上台账里的源时按同号反查
  （候选仍按 sha 取回，不按相似度）。
- dry-run 一个字节都不写。apply 时先快照 `data/statements.json`，再把所有能修的条目
  放进一个 `store.tx("statements")`；写后逐条回读，只有盘上正文 sha 复算等于条目 sha
  才记 `written`，并往 `data/repair-proof-history.jsonl` 追加一行账。
- 幂等：修完再跑一次，`repaired` 为 0。

## 读写

读：目标 `statements`、`data/inherit-ledger.json`、源工作区（只读）、两边的
`manuscripts/`。写：`--apply` 时写 `statements`（一笔事务）、快照与修复账；
dry-run 不写任何文件，连快照与账都不留。
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
from pathlib import Path
from typing import Any, Mapping

from . import depsection as DS
from . import proofregistry as PR
from . import schema as S
from . import statementledger as SL

#: 修复账（工作区自己的账，不是表）：每跑一次 apply 追加一行 JSON。
REPAIR_LEDGER_REL = "data/repair-proof-history.jsonl"
#: 写入前快照的落点：`<root>/data/repairs/proof-history/<ts>-statements.json`。
REPAIR_SNAPSHOT_DIR = "data/repairs/proof-history"
#: 继承台账（源工作区映射与命题号对照都在这里）。
LEDGER_REL = "data/inherit-ledger.json"
#: 命题表。
STATEMENTS_REL = "data/statements.json"
#: 稿的落点（按 sha 取回时扫这一层的 `## 证明`）。
MANUSCRIPTS_DIR = "manuscripts"

#: 逐条的三个处置（三态不折平）。
REPAIRED = "repaired"
UNRECOVERABLE = "unrecoverable"
CONSISTENT = "consistent"


def _text(value: Any) -> str:
    """把任意值读成文本（`None` 读成空串；本模块只做这一种归一）。"""
    return str(value or "")


def _sha256_file(path: Path) -> str:
    """文件内容的 sha256（64 位整串）。"""
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _load_table(workspace: Path) -> tuple[list[dict[str, Any]] | None, str]:
    """读一份工作区的 `data/statements.json`：`(行, 为什么读不到)`。

    `rows` 为 `None` 才是没查成；空列表是「读成了、0 行」。
    """
    path = Path(workspace) / STATEMENTS_REL
    if not path.is_file():
        return None, f"`{path}` 不在盘上"
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        return None, f"`{path}` 读不出来（{type(exc).__name__}: {exc}）"
    rows = raw.get("rows") if isinstance(raw, dict) else None
    if not isinstance(rows, list):
        return None, f"`{path}` 没有 `rows` 数组"
    return [dict(one) for one in rows if isinstance(one, Mapping)], ""


def _read_ledger(workspace: Path) -> tuple[dict[str, Any], str]:
    """读 `data/inherit-ledger.json`：`(台账, 为什么读不到)`（读不到只影响取回路径）。"""
    path = Path(workspace) / LEDGER_REL
    if not path.is_file():
        return {}, f"`{path}` 不在盘上 ⇒ 没有源工作区映射（只能从本工作区的稿取回）"
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        return {}, f"`{path}` 读不出来（{type(exc).__name__}: {exc}）⇒ 没有源工作区映射"
    if not isinstance(raw, dict):
        return {}, f"`{path}` 不是对象 ⇒ 没有源工作区映射"
    return raw, ""


def _matching_source_key(payloads: Mapping[str, Any], wanted: Path) -> str:
    """在台账的 `sources` 里找与 `wanted` 同一个目录的那一条（Windows 不分大小写）。"""
    target = os.path.normcase(str(Path(wanted).expanduser().resolve()))
    for key in payloads:
        try:
            here = os.path.normcase(str(Path(str(key)).expanduser().resolve()))
        except OSError:
            continue
        if here == target:
            return str(key)
    return ""


def _source_reading(key: str, payload: Any) -> dict[str, Any]:
    """把台账里一条源读成「工作区 + 目标号到源号的映射 + 读不到的原因」。

    `tables.statements` 的方向是「源命题号 → 目标命题号」（真机实测：值的集合恰好
    等于目标表的全部命题号），所以这里反着建成「目标 → 源」。
    """
    root = Path(str(key)).expanduser()
    rows, why = _load_table(root)
    table_map: dict[str, str] = {}
    tables = payload.get("tables") if isinstance(payload, Mapping) else None
    table = tables.get("statements") if isinstance(tables, Mapping) else None
    if isinstance(table, Mapping):
        for src_id, tgt_id in table.items():
            tgt = _text(tgt_id).strip()
            if tgt:
                table_map[tgt] = _text(src_id).strip()
    return {"label": str(key), "root": root, "rows": rows, "why": why,
            "map": table_map, "mapped": len(table_map), "map_note": ""}


def _source_readings(workspace: Path, source: str) -> tuple[list[dict[str, Any]], str]:
    """这一趟能用的源工作区清单（`--from` 优先；否则用台账里的全部源）。"""
    ledger, ledger_why = _read_ledger(workspace)
    payloads = ledger.get("sources")
    if not isinstance(payloads, Mapping):
        payloads = {}
    if not str(source or "").strip():
        return [_source_reading(str(key), value) for key, value in payloads.items()], ledger_why
    wanted = Path(str(source)).expanduser()
    key = _matching_source_key(payloads, wanted)
    if not key:
        one = _source_reading(str(wanted.resolve()), {})
        one["map_note"] = ("`--from` 与台账里的源都对不上 ⇒ 没有映射，按同号反查源行"
                           "（候选仍按条目 sha 取回，不按相似度）")
        return [one], ledger_why
    return [_source_reading(key, payloads.get(key) or {})], ledger_why


def _proof_no(entry: Mapping[str, Any]) -> int:
    """历史条目自己记的证明号（缺省/坏值按 0 = 不知道；不猜成 1）。"""
    try:
        got = int(entry.get("proof_no") or 0)
    except (TypeError, ValueError):
        got = 0
    return got if got >= 1 else 0


def _history_candidates(row: Mapping[str, Any], sha: str,
                        label: str) -> list[dict[str, Any]]:
    """源工作区同一行里、条目 sha 与 `sha` 相等的那些历史正文（按出现次序）。"""
    out: list[dict[str, Any]] = []
    entries = row.get("proof_history")
    if not isinstance(entries, (list, tuple)):
        return out
    for index, entry in enumerate(entries):
        if not isinstance(entry, Mapping):
            continue
        if _text(entry.get("sha")).strip().lower() != sha:
            continue
        text = _text(entry.get("text"))
        if not text:
            continue
        out.append({
            "text": text,
            "source": f"源工作区 `{label}` 的 `proof_history[{index}]`",
            "basis": (f"那一行的历史条目 sha 与条目 sha 逐字相符（{sha[:12]}…）"
                      "⇒ 用它的正文替换"),
        })
    return out


def _manuscript_index(workspace: Path) -> dict[str, list[dict[str, Any]]]:
    """扫一份工作区的 `manuscripts/**/*.md`：正文 sha → 候选正文。

    只认 `## 证明` 那一节；同一段正文按原样与去首尾空行两种形态各算一次 sha
    （两者都可能命中条目 sha，命中哪一把就交哪一份字节）。
    """
    index: dict[str, list[dict[str, Any]]] = {}
    base = Path(workspace) / MANUSCRIPTS_DIR
    if not base.is_dir():
        return index
    for path in sorted(base.rglob("*.md")):
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        body = DS.proof_body(text)
        if not body.strip():
            continue
        rel = path.relative_to(workspace).as_posix()
        seen: set[str] = set()
        for candidate in (body, body.strip("\n")):
            if not candidate or candidate in seen:
                continue
            seen.add(candidate)
            sha = PR.proof_sha(candidate)
            index.setdefault(sha, []).append({
                "text": candidate,
                "source": f"`{rel}` 的 `## 证明`",
                "basis": f"这份稿的 `## 证明` 正文 sha 与条目 sha 相符（{sha[:12]}…）",
            })
    return index


def _index_candidates(cache: dict[str, dict[str, list[dict[str, Any]]]], root: Any,
                      sha: str, *, prefix: str) -> list[dict[str, Any]]:
    """从（按工作区缓存的）稿索引里取这一 sha 的候选；`root` 读不出就跳过。"""
    if root is None or not str(root).strip():
        return []
    workspace = Path(str(root)).expanduser().resolve()
    key = os.path.normcase(str(workspace))
    if key not in cache:
        cache[key] = _manuscript_index(workspace)
    return [{**one, "source": prefix + _text(one.get("source"))}
            for one in (cache[key].get(sha) or [])]


def _candidates_for_entry(row: Mapping[str, Any], entry: Mapping[str, Any],
                          source_readings: list[dict[str, Any]], own_root: Path,
                          cache: dict[str, dict[str, list[dict[str, Any]]]]
                          ) -> list[dict[str, Any]]:
    """这一条历史正文能取回的候选（源历史 → 源稿 → 本工作区的稿）。"""
    sha = _text(entry.get("sha")).strip().lower()
    sid = _text(row.get("stmt_id"))
    out: list[dict[str, Any]] = []
    for src in source_readings:
        rows = src.get("rows")
        if not rows:
            continue
        mapping = src.get("map") or {}
        if mapping:
            src_sid = mapping.get(sid, "")
            if not src_sid:
                continue
        else:
            src_sid = sid
        match = next((one for one in rows
                      if _text(one.get("stmt_id")) == src_sid), None)
        if match is None:
            continue
        label = _text(src.get("label")) or str(src.get("root") or "")
        out.extend(_history_candidates(match, sha, label))
        out.extend(_index_candidates(cache, src.get("root"), sha,
                                     prefix=f"源工作区 `{label}` 的 "))
    out.extend(_index_candidates(cache, own_root, sha, prefix="本工作区的 "))
    return out


def _pick_candidate(candidates: list[dict[str, Any]], sha: str) -> dict[str, Any] | None:
    """候选里唯一认的判据：正文现算 sha 与条目 sha 逐字相等。

    这是本模块「不猜」的唯一落点：候选的出处只决定先试谁，决定能不能用的是这一格。
    """
    for one in candidates:
        text = _text(one.get("text"))
        if text and PR.proof_sha(text) == sha:
            return one
    return None


def _plan_entry(row: Mapping[str, Any], index: int, entry: Mapping[str, Any],
                source_readings: list[dict[str, Any]], own_root: Path,
                cache: dict[str, dict[str, list[dict[str, Any]]]]) -> dict[str, Any]:
    """算这一条历史正文该不该修、修成什么（纯计算，不写盘）。"""
    sha = _text(entry.get("sha")).strip().lower()
    text = _text(entry.get("text"))
    before = PR.proof_sha(text)
    one: dict[str, Any] = {
        "stmt_id": _text(row.get("stmt_id")), "index": index, "sha": sha,
        "before_sha": before, "before_chars": len(text),
        "after_chars": 0, "source": "", "basis": "", "status": CONSISTENT, "why": "",
    }
    if not sha:
        one.update(status=UNRECOVERABLE,
                   why=("条目没有可对拍的 sha（空或非 64 位十六进制）⇒ 没有目标，不猜"))
        return one
    if before == sha:
        return one
    candidates = _candidates_for_entry(row, entry, source_readings, own_root, cache)
    picked = _pick_candidate(candidates, sha)
    if picked is None:
        tried = "；".join(_text(one_.get("source")) for one_ in candidates[:8]) or "一个都没有"
        one.update(status=UNRECOVERABLE,
                   why=(f"没有任何候选正文的 sha 等于 {sha[:12]}…"
                        f"（候选：{tried}）⇒ 不猜，没改"))
        return one
    after = _text(picked.get("text"))
    one.update(status=REPAIRED, after=after, after_chars=len(after),
               source=_text(picked.get("source")), basis=_text(picked.get("basis")))
    return one


def _public(one: Mapping[str, Any]) -> dict[str, Any]:
    """读数字典的公开形态（不带整段正文：`--json` 与账都不该把 7 KB 正文抄一遍）。"""
    return {key: one.get(key) for key in
            ("stmt_id", "index", "sha", "before_sha", "before_chars",
             "after_chars", "source", "basis", "status", "why")}


def _group_plans(plans: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """按命题号分组（一个命题可能有多条历史正文要修，一次事务里一起写）。"""
    grouped: dict[str, list[dict[str, Any]]] = {}
    for one in plans:
        grouped.setdefault(_text(one.get("stmt_id")), []).append(one)
    return grouped


def _would_rows(rows: list[dict[str, Any]],
                plans: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """把计划应用在行副本上（只为写前整表校验，不碰盘）。"""
    would = copy.deepcopy(rows)
    by_id = {_text(one.get("stmt_id")): one for one in would}
    for plan in plans:
        row = by_id.get(_text(plan.get("stmt_id")))
        if row is None:
            continue
        history = row.get("proof_history")
        index = int(plan.get("index") or 0)
        if not isinstance(history, list) or not 0 <= index < len(history):
            continue
        entry = history[index]
        if isinstance(entry, Mapping):
            history[index] = {**dict(entry), "text": _text(plan.get("after"))}
    return would


def _snapshot(workspace: Path) -> tuple[str, str]:
    """写入前快照：把 `data/statements.json` 原字节拷到 `data/repairs/proof-history/`。

    返回 `(相对路径, 快照 sha256)`。快照失败直接抛：宁可这一趟不写。
    """
    src = Path(workspace) / STATEMENTS_REL
    stamp = S.now_iso().replace(":", "").replace("+", "_")
    dest = Path(workspace) / REPAIR_SNAPSHOT_DIR / f"{stamp}-statements.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    payload = src.read_bytes()
    dest.write_bytes(payload)
    got = _sha256_file(dest)
    if got != hashlib.sha256(payload).hexdigest():
        raise OSError(f"快照写完回读不一致：{dest}（这一趟不写盘）")
    return dest.relative_to(workspace).as_posix(), got


def _append_ledger(workspace: Path, entry: Mapping[str, Any]) -> str:
    """把这一趟的修复账追加一行（JSONL；换行固定 `\n`）。"""
    rel = REPAIR_LEDGER_REL
    path = Path(workspace) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(dict(entry), ensure_ascii=False, sort_keys=True,
                            default=str) + "\n")
    return rel


def _readback(store: Any, attempted: list[dict[str, Any]],
              out: dict[str, Any]) -> None:
    """写后逐条回读：盘上是目标文本且正文 sha 复算等于条目 sha 才记 `written`。"""
    rows, problem, error = SL.rows_of(store)
    if problem:
        out["problems"].append(
            f"写完之后再读盘失败（{error.get('type') or '?'}: "
            f"{error.get('message') or problem}）⇒ 这一条是「没查成」，不是「没动」")
        out["failed"].extend(_public(one) | {"why": "写后读盘失败"}
                             for one in attempted)
        return
    disk = SL.index_by_id(rows or [])
    for one in attempted:
        row = disk.get(_text(one.get("stmt_id"))) or {}
        history = row.get("proof_history")
        index = int(one.get("index") or 0)
        entry = history[index] if isinstance(history, list) and 0 <= index < len(history) else {}
        text = _text(entry.get("text")) if isinstance(entry, Mapping) else ""
        if text != _text(one.get("after")):
            out["unmoved"].append(_public(one) | {"why": "写后回读：盘上不是目标文本"})
        elif PR.proof_sha(text) != _text(one.get("sha")):
            out["failed"].append(_public(one) | {
                "why": "写后回读：正文 sha 复算与条目 sha 不等（写进去的不是原件）"})
        else:
            out["written"].append(_public(one))


def _write_plan(workspace: Path, store: Any, plans: list[dict[str, Any]],
                out: dict[str, Any]) -> None:
    """apply 的写盘半：一次快照、一笔事务、写后逐条回读、一行账。"""
    try:
        snapshot, before_sha = _snapshot(workspace)
    except OSError as exc:
        out["problems"].append(f"快照没写成（{type(exc).__name__}: {exc}）⇒ 一个字节都不写")
        return
    out["snapshot"] = snapshot
    out["snapshot_sha256"] = before_sha
    attempted: list[dict[str, Any]] = []
    committed = False
    try:
        with store.tx("statements", actor="repair",
                      note="repair.fix-proof-history") as tx:
            live = {_text(row.get("stmt_id")): dict(row) for row in tx.rows("statements")}
            for sid, wanted in _group_plans(plans).items():
                row = live.get(sid)
                if not row:
                    out["unmoved"].extend(
                        _public(one) | {"why": "事务里找不到这一行（两次读之间盘变过）"}
                        for one in wanted)
                    continue
                history = list(row.get("proof_history") or [])
                changed = False
                for one in wanted:
                    index = int(one.get("index") or 0)
                    if not 0 <= index < len(history) or not isinstance(history[index], Mapping):
                        out["unmoved"].append(
                            _public(one) | {"why": "事务里这一条历史正文的下标不在了"})
                        continue
                    here = dict(history[index])
                    if _text(here.get("sha")).strip().lower() != _text(one.get("sha")):
                        out["unmoved"].append(
                            _public(one) | {"why": "事务里条目 sha 变过（盘在两次读之间变过）"})
                        continue
                    if PR.proof_sha(_text(here.get("text"))) != _text(one.get("before_sha")):
                        out["unmoved"].append(
                            _public(one) | {"why": "事务里正文变过（盘在两次读之间变过）"})
                        continue
                    here["text"] = _text(one.get("after"))
                    history[index] = here
                    changed = True
                    attempted.append(one)
                if changed:
                    row["proof_history"] = history
                    tx.upsert("statements", row, note=f"repair.fix-proof-history:{sid}")
                    committed = True
    except Exception as exc:  # noqa: BLE001 —— 写失败要说出口，快照还在
        out["problems"].append(
            f"写盘失败（{type(exc).__name__}: {exc}）；快照在 {snapshot}，可用它还原")
        return
    out["applied"] = bool(committed)
    if attempted:
        _readback(store, attempted, out)


def repair_proof_history(root: Any, store: Any, *, source: str = "",
                         apply: bool = False) -> dict[str, Any]:
    """`repair --fix-proof-history` 的实现体（缺省 dry-run）。

    ## 读数（`--json` 原样给这个 dict）

    - `checked`：目标 `statements` 与（给了 `--from` 时的）源都读到了吗；
    - `rows` / `entries`：扫了几行、几条 `proof_history` 条目；
    - `bad`：正文 sha 与条目 sha 不等的条数（= `repaired` + `unrecoverable`）；
    - `repaired`：能修的那些（dry-run 的「会修」；每条带 `sha` / 字数 / 取回出处）；
    - `unrecoverable`：找不到原文的那些（不猜、不改；每条带 `why`）；
    - `consistent`：本来就对的条数（不动）；
    - `written` / `unmoved` / `failed`：apply 的写后回读三档；
    - `snapshot` / `ledger`：写入前快照与修复账的落点；
    - `sources`：这一趟用到的源工作区与映射条数；`ledger_why` 是台账读不到的原因。
    """
    workspace = Path(str(root or "")).expanduser().resolve()
    out: dict[str, Any] = {
        "checked": False, "state": "unknown", "apply": bool(apply),
        "root": str(workspace), "source": _text(source),
        "sources": [], "ledger_why": "",
        "rows": 0, "entries": 0, "bad": 0, "consistent": 0,
        "repaired": [], "unrecoverable": [], "changes": 0,
        "snapshot": "", "snapshot_sha256": "", "ledger": "",
        "written": [], "unmoved": [], "failed": [], "applied": False,
        "problems": [], "why": "",
    }
    if not str(root or "").strip():
        out["why"] = "没给工作区根 ⇒ 这一问没查成（不是「没有可修的条目」）"
        return out
    table = workspace / STATEMENTS_REL
    if not table.is_file():
        out["why"] = f"`{table}` 不在盘上 ⇒ 这不像一个工作区（没查成，不是「没有条目」）"
        return out
    rows, problem, error = SL.rows_of(store)
    if problem:
        out["why"] = (f"`statements` 读不出来（{error.get('type') or '?'}: "
                      f"{error.get('message') or problem}）⇒ 没查成")
        return out
    if str(source or "").strip() and not Path(str(source)).expanduser().is_dir():
        out["why"] = f"`--from {source}` 不是目录 ⇒ 源工作区没读到（没查成，不是「没有条目」）"
        return out
    source_readings, ledger_why = _source_readings(workspace, str(source or ""))
    out["ledger_why"] = ledger_why
    if source_readings and source_readings[0].get("rows") is None and str(source or "").strip():
        out["why"] = (f"`--from {source}` 的 `data/statements.json` 没读到："
                      f"{source_readings[0].get('why') or '（没有理由）'} ⇒ 源工作区没查成")
        return out
    out["checked"] = True
    out["state"] = "checked"
    out["sources"] = [{"label": one.get("label"), "root": str(one.get("root")),
                       "mapped": one.get("mapped", 0), "map_note": one.get("map_note", ""),
                       "why": one.get("why", "")} for one in source_readings]
    out["rows"] = len(rows or [])
    plans: list[dict[str, Any]] = []
    cache: dict[str, dict[str, list[dict[str, Any]]]] = {}
    for row in rows or []:
        history = row.get("proof_history")
        if not isinstance(history, (list, tuple)):
            continue
        for index, entry in enumerate(history):
            if not isinstance(entry, Mapping):
                continue
            out["entries"] += 1
            one = _plan_entry(row, index, entry, source_readings, workspace, cache)
            if one["status"] == REPAIRED:
                plans.append(one)
                out["repaired"].append(_public(one))
            elif one["status"] == UNRECOVERABLE:
                out["unrecoverable"].append(_public(one))
            else:
                out["consistent"] += 1
    out["changes"] = len(plans)
    out["bad"] = len(plans) + len(out["unrecoverable"])
    if not (apply and plans):
        return out
    try:
        S.validate_table("statements",
                         {"schema_version": S.SCHEMA_VERSION,
                          "rows": _would_rows(rows or [], plans)})
    except ValueError as exc:
        out["checked"] = False
        out["why"] = f"修完仍有行过不了整表校验 ⇒ 这一趟一个字节都没写：{exc}"
        return out
    _write_plan(workspace, store, plans, out)
    if out.get("applied"):
        out["ledger"] = _append_ledger(workspace, {
            "at": S.now_iso(), "command": "repair --fix-proof-history",
            "root": str(workspace), "source": _text(source),
            "snapshot": out.get("snapshot", ""),
            "snapshot_sha256": out.get("snapshot_sha256", ""),
            "after_sha256": _sha256_file(workspace / STATEMENTS_REL),
            "repaired": list(out.get("written") or []),
            "unmoved": list(out.get("unmoved") or []),
            "failed": list(out.get("failed") or []),
            "unrecoverable": list(out.get("unrecoverable") or []),
        })
    return out


def repair_proof_history_lines(out: Mapping[str, Any]) -> list[str]:
    """`repair --fix-proof-history` 的人读读数（判定全在 :func:`repair_proof_history`）。"""
    if not out.get("checked"):
        return ["[fix-proof-history] 没查成（一个字节都没写）："] + [
            f"  - {one}" for one in (out.get("problems") or [])] + [
            f"  - {out.get('why') or '（没有理由）'}"]
    head = ("[fix-proof-history] 已写盘" if out.get("applied")
            else "[fix-proof-history] 试运行（没有写盘）")
    lines = [f"{head}：读 statements {out.get('rows', 0)} 行，"
             f"扫 {out.get('entries', 0)} 条历史；sha 对不上 {out.get('bad', 0)}"
             f"（会修 {len(out.get('repaired') or [])} / "
             f"找不到原文 {len(out.get('unrecoverable') or [])}），"
             f"一致 {out.get('consistent', 0)}"]
    for src in out.get("sources") or []:
        line = f"  源：{src.get('label')}（映射 {src.get('mapped', 0)} 条）"
        if src.get("why"):
            line += f"；{src.get('why')}"
        if src.get("map_note"):
            line += f"；{src.get('map_note')}"
        lines.append(line)
    if out.get("ledger_why"):
        lines.append(f"  台账：{out.get('ledger_why')}")
    for one in (out.get("repaired") or [])[:40]:
        lines.append(
            f"  - stmt:{one.get('stmt_id')}[{one.get('index')}] "
            f"sha={_text(one.get('sha'))[:12]}…"
            f"（{one.get('before_chars', 0)} → {one.get('after_chars', 0)} 字）"
            f"← {one.get('source') or '（没写来源）'}")
    for one in (out.get("unrecoverable") or [])[:20]:
        lines.append(
            f"  ! stmt:{one.get('stmt_id')}[{one.get('index')}] "
            f"sha={_text(one.get('sha'))[:12]}… 找不到原文：{one.get('why')}")
    if out.get("snapshot"):
        lines.append(f"  写入前快照：{out.get('snapshot')}")
    if out.get("ledger"):
        lines.append(f"  修复账：{out.get('ledger')}（已追加一行）")
    if out.get("apply"):
        lines.append(f"  写后回读：已写 {len(out.get('written') or [])} / "
                     f"未动 {len(out.get('unmoved') or [])} / "
                     f"失败 {len(out.get('failed') or [])}")
        for one in (out.get("unmoved") or [])[:20]:
            lines.append(f"  未动 stmt:{one.get('stmt_id')}[{one.get('index')}]："
                         f"{one.get('why')}")
        for one in (out.get("failed") or [])[:20]:
            lines.append(f"  失败 stmt:{one.get('stmt_id')}[{one.get('index')}]："
                         f"{one.get('why')}")
    for one in (out.get("problems") or []):
        lines.append(f"  ! {one}")
    return lines
