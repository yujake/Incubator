# -*- coding: utf-8 -*-
"""存量修复：给「成立、但没有载体格」的 pending 签补上 `manuscript`（缺省干跑）。

## 现场（2026-12-13，真机 `projects/my-research-4`，只读取证）

`verifications/pending/*.jsonl` 里 `verdict=成立` 而 `manuscript` 空（`""` 或 `null`）
的行共 59 行：27 行的 `manuscript_kind=proof`，另 32 行是缺这一格的旧行。它们全部
出自散文签那个不传载体的写口（`agent_v/core.py` 的未在册散文支，R1）。写口已补齐，
但存量行的载体格还是空的 —— 下游 `secretary_evidence.proof_text_manuscript_sign_gate`
只把 `manuscript` 非空的行收进 `covers`，所以这 59 行对应的签，B 收不进去。

V 没有 pending 写面（`fs.write` 受控拒 `role_denied`；V 的写面只有
`clock.*` / `conductor.ack|escalate|post_task` / `verify.verify_proof`），所以只能由
运维面补这一格 —— 这就是本模块。

## 判据（2026-12-13 第二版：记录载体优先）

三档，按顺序判：

1. 这一行记的 `object_path` 是 `manuscripts/` 下的一份稿，且它的正文 sha 等于
   这一行的 `proof_sha256` ⇒ 就用它（理由写「记录载体，正文一致」）。同一份正文
   落在多份稿上时，这一档把「记录里本来就写着是哪一份」认下来 —— 它不是替人挑，
   是把已经记在行上的事实读回来；
2. 否则，若按正文 sha 反查只对上一份稿（`proof_sha256` 在 `manuscripts//*.md` 里
   唯一的那个文件）⇒ 用它（旧行为）；
3. 否则进 `unrepairable` 并给理由：正文 sha 对不上任何稿；或者记录里那个
   `manuscripts/` 路径的正文已经被改写、与签不一致 —— 后者不许拿「恰好只剩一份
   候选」顶替（记录说 A、正文说 B，这一格不猜）。

`object_path` 不在 `manuscripts/` 下（例如 `out/experiments/...`）时不算载体记录，
照旧走第 2 / 3 档。

## 三条纪律

- 缺省 dry-run：`apply=False` 时一个字节都不写（只读 `verifications/pending/` 与
  `manuscripts/`）；
- 只改 `manuscript` 一格：写前把每个要改的文件整份快照进
  `data/repairs/pending-carrier/<stamp>/`，写后逐行回读 —— 目标行只多这一格、其余行
  逐字节不变、行数不变；对不上就把这一趟记成问题（快照可还原）；
- 留账：`data/repair-pending-carrier.jsonl` 追加一行（`at` / `snapshot` / 每行的
  `before`→`after` / 判不了那几条的理由）。

写文件一律 `open(..., newline="\\n")`（Windows 上不把 `\\n` 刷成 `\\r\\n`）。
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any, Mapping

from . import jsonlfile as _JF
from . import proofregistry as _PR
from . import schema as _S
from . import v_vocab as _VV

#: 修复账（工作区自己的账）。
REPAIR_LEDGER_REL = "data/repair-pending-carrier.jsonl"
#: 写入前快照的落点。
REPAIR_SNAPSHOT_DIR = "data/repairs/pending-carrier"
#: 逐行三档处置。
PLANNED = "planned"
UNREPAIRABLE = "unrepairable"

#: 这一格补的就是它（唯一允许改的键）。
CARRIER_KEY = "manuscript"
#: 这一行是不是签：`verdict` 的「成立」那一档（按位置引用真身，不抄字面量）。
SIGN_VERDICT = _VV.VERDICTS[-1]


def _text(value: Any) -> str:
    return "" if value is None else str(value)


def _sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _write_lf(path: Path, text: str) -> None:
    """按 UTF-8 + LF 写（`newline="\\n"` 关掉 Windows 的行尾转换）。"""
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def _body_shas_of_manuscripts(workspace: Path) -> dict[str, list[str]]:
    """`正文 sha -> [稿相对路径]`（扫 `manuscripts//*.md`；读不出的文件跳过）。"""
    out: dict[str, list[str]] = {}
    base = workspace / "manuscripts"
    if not base.is_dir():
        return out
    for path in sorted(base.rglob("*.md")):
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        out.setdefault(_PR.proof_sha(text), []).append(
            path.relative_to(workspace).as_posix())
    return out


def scan_pending(workspace: Path) -> dict[str, Any]:
    """pending 台账的读数：扫了几份文件、签了几行、其中几行没有载体。

    返回 `{files, signed, empty, rows}`；`rows` 逐行带 `file` / `line` / 原行。
    """
    base = workspace / "verifications" / "pending"
    out: dict[str, Any] = {"files": 0, "signed": 0, "empty": 0, "rows": []}
    if not base.is_dir():
        return out
    for path in sorted(base.glob("*.jsonl")):
        out["files"] += 1
        rows, _problems = _JF.read_jsonl(path)
        for index, row in enumerate(rows, 1):
            if _text(row.get("verdict")).strip() != SIGN_VERDICT:
                continue
            out["signed"] += 1
            if _text(row.get(CARRIER_KEY)).strip():
                continue
            out["empty"] += 1
            out["rows"].append({
                "file": path.relative_to(workspace).as_posix(), "line": index,
                "row": dict(row),
                "verification_id": _text(row.get("verification_id")),
                "proof_sha256": _text(row.get("proof_sha256")).strip().lower(),
                "object_path": _text(row.get("object_path")),
                "manuscript_kind": _text(row.get("manuscript_kind")),
            })
    return out


def _plan_one(one: Mapping[str, Any], by_sha: Mapping[str, list[str]]) -> dict[str, Any]:
    """一行怎么处置：记录载体一致 ⇒ 用它；否则唯一稿 ⇒ 用它；再否则判不了。

    `object_path` 只有在「它是 `manuscripts/` 下的稿，且它的正文 sha 就是这一行的
    `proof_sha256`」时才算证据。记录写着一个稿、而那个稿的正文与签不一致时，这一行
    回 `unrepairable`，不拿别的唯一候选顶替（记录与正文互相矛盾，这一格不猜）。
    """
    sha = str(one.get("proof_sha256") or "")
    hits = list(by_sha.get(sha) or []) if sha else []
    entry = {k: one.get(k) for k in
             ("file", "line", "verification_id", "proof_sha256", "object_path",
              "manuscript_kind")}
    entry["candidates"] = hits
    entry["object_path_is_candidate"] = bool(entry["object_path"] in hits)
    op = _text(entry.get("object_path")).replace("\\", "/")
    op_is_manuscript = op.startswith("manuscripts/")
    if op_is_manuscript and op in hits:
        entry.update(status=PLANNED, manuscript=op,
                     why="记录载体，正文一致")
        return entry
    if op_is_manuscript and op not in hits:
        if not hits:
            why = (f"没有一份稿的正文 sha 等于 {sha[:12]}… "
                   f"⇒ 反查不到（记录里的载体 {op} 也对不上；这一格不猜）")
        else:
            why = (f"记录里的载体 {op} 的正文 sha 不等于签的 {sha[:12]}…，"
                   f"而另有 {len(hits)} 份候选 ⇒ 记录与正文不一致，这一格不猜"
                   "（更不拿别的候选顶替）")
        entry.update(status=UNREPAIRABLE, manuscript="", why=why)
        return entry
    if len(hits) == 1:
        entry.update(status=PLANNED, manuscript=hits[0], why="候选唯一")
        return entry
    if not sha:
        why = "这一行没有正文 sha（`proof_sha256` 空）⇒ 反查不了是哪一份稿"
    elif not hits:
        why = (f"没有一份稿的正文 sha 等于 {sha[:12]}… "
               "⇒ 反查不到（旧稿可能已被改写；这一格不猜）")
    else:
        why = (f"同一份正文（sha {sha[:12]}…）在 {len(hits)} 份稿上："
               + "、".join(hits) + " ⇒ 多份 = 判不了（不由这一趟替你挑；"
               + ("`object_path` 逐字是其中一份，由人裁定" if entry["object_path_is_candidate"]
                  else "`object_path` 不在候选里") + "）")
    entry.update(status=UNREPAIRABLE, manuscript="", why=why)
    return entry


def _render_line(row: Mapping[str, Any]) -> str:
    """台账的一行怎么落盘（与 `v_ledger_write._verification_line` 同一口径）。"""
    return json.dumps(dict(row), ensure_ascii=False, sort_keys=True, default=str) + "\n"


def _snapshot(workspace: Path, files: list[str], stamp: str) -> dict[str, str]:
    """把要改的文件整份快照；返回 `{相对路径: 字节 sha256}`（写完回读核对）。"""
    out: dict[str, str] = {}
    dest_dir = workspace / REPAIR_SNAPSHOT_DIR / stamp
    dest_dir.mkdir(parents=True, exist_ok=True)
    for rel in files:
        payload = (workspace / rel).read_bytes()
        dest = dest_dir / Path(rel).name
        dest.write_bytes(payload)
        want = _sha256_bytes(payload)
        if _sha256_file(dest) != want:
            raise ValueError(f"快照写完回读不一致：{dest}（这一趟不写盘）")
        out[rel] = want
    return out


def _rewrite(files: Mapping[str, str],
             plans: Mapping[str, Mapping[int, dict[str, Any]]],
             workspace: Path) -> list[str]:
    """按行改：目标行只多 `manuscript` 一格，其余行逐字节照抄。返回问题清单。"""
    problems: list[str] = []
    for rel, text in files.items():
        new_lines: list[str] = []
        by_line = plans.get(rel) or {}
        for index, raw in enumerate(text.splitlines(keepends=True), 1):
            one = by_line.get(index)
            if not one or one.get("status") != PLANNED:
                new_lines.append(raw)
                continue
            row = dict(one["row"])
            row[CARRIER_KEY] = one["manuscript"]
            line = _render_line(row)
            if not line.endswith("\n"):
                problems.append(f"{rel}:{index} 重写的那一行没有换行符")
            new_lines.append(line)
        path = workspace / rel
        tmp = path.with_suffix(path.suffix + ".tmp")
        _write_lf(tmp, "".join(new_lines))
        os.replace(tmp, path)
    return problems


def _verify(workspace: Path, before: Mapping[str, str],
            plans: Mapping[str, Mapping[int, dict[str, Any]]]) -> list[str]:
    """写后回读：目标行只多这一格、其余行逐字节不变、行数不变。返回问题清单。"""
    problems: list[str] = []
    for rel, raw_before in before.items():
        after = (workspace / rel).read_text(encoding="utf-8")
        before_lines = raw_before.splitlines(keepends=True)
        after_lines = after.splitlines(keepends=True)
        if len(before_lines) != len(after_lines):
            problems.append(f"{rel}：行数 {len(before_lines)} → {len(after_lines)}"
                            "（这一族不删行、不加行）")
            continue
        by_line = plans.get(rel) or {}
        for index, (old, new) in enumerate(zip(before_lines, after_lines), 1):
            one = by_line.get(index)
            if not one or one.get("status") != PLANNED:
                if old != new:
                    problems.append(f"{rel}:{index} 不是目标行却变了")
                continue
            got = json.loads(new)
            if _text(got.get(CARRIER_KEY)) != one["manuscript"]:
                problems.append(f"{rel}:{index} 回读的 {CARRIER_KEY} 不是 "
                                f"{one['manuscript']!r}")
            want = dict(one["row"])
            want[CARRIER_KEY] = one["manuscript"]
            if {k: v for k, v in got.items() if k != CARRIER_KEY} != {
                    k: v for k, v in want.items() if k != CARRIER_KEY}:
                problems.append(f"{rel}:{index} 除 {CARRIER_KEY} 之外的格子变了")
    return problems


def _append_ledger(workspace: Path, entry: Mapping[str, Any]) -> str:
    path = workspace / REPAIR_LEDGER_REL
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(dict(entry), ensure_ascii=False, sort_keys=True,
                            default=str) + "\n")
    return REPAIR_LEDGER_REL


def repair_pending_carrier(root: str | Path, *, apply: bool = False,
                           stamp: str = "") -> dict[str, Any]:
    """`repair --fix-pending-carrier [--apply]` 的实现体（缺省 dry-run，一个字节都不写）。

    返回 `{checked, applied, root, files, signed, empty, counts, planned,
    unrepairable, written, snapshot, snapshot_sha256, ledger, problems, reason}`。
    """
    workspace = Path(str(root or "")).expanduser().resolve()
    out: dict[str, Any] = {
        "checked": False, "applied": False, "root": str(workspace),
        "files": 0, "signed": 0, "empty": 0, "counts": {},
        "planned": [], "unrepairable": [], "written": [],
        "snapshot": "", "snapshot_sha256": {}, "ledger": "",
        "problems": [], "why": "",
    }
    pending = workspace / "verifications" / "pending"
    if not pending.is_dir():
        out["why"] = f"`{pending}` 不在盘上 ⇒ 没查成（不是「没有要补的行」）"
        return out
    scan = scan_pending(workspace)
    by_sha = _body_shas_of_manuscripts(workspace)
    out.update(checked=True, files=scan["files"], signed=scan["signed"],
               empty=scan["empty"])
    for raw in scan["rows"]:
        one = _plan_one(raw, by_sha)
        (out["planned"] if one["status"] == PLANNED
         else out["unrepairable"]).append(one)
    out["counts"] = {PLANNED: len(out["planned"]),
                     UNREPAIRABLE: len(out["unrepairable"])}
    multi = sum(1 for x in out["unrepairable"] if x["candidates"])
    out["reason"] = (f"空载体的「成立」签 {out['empty']} 行（签行共 {out['signed']} 行 / "
                     f"{out['files']} 份文件）：能按正文反查到唯一稿的 "
                     f"{len(out['planned'])} 行，判不了的 {len(out['unrepairable'])} 行"
                     f"（多份 {multi} 行、零份 {len(out['unrepairable']) - multi} 行）")
    if not apply or not out["planned"]:
        return out
    # ---- 写盘：先快照、再逐文件重写、再逐行回读 ---------------------------------
    #
    # 计划按（文件, 行号）对上原行（`scan["rows"]` 里那一份 dict）：改写要以原行为底
    # 只换一格，不许拿计划表里那份"摘要"当行来写（那会丢键）。
    carrier_of = {(one["file"], int(one["line"])): one["manuscript"]
                  for one in out["planned"]}
    id_of = {(one["file"], int(one["line"])): one["verification_id"]
             for one in out["planned"]}
    before_of: dict[str, Any] = {}
    plans: dict[str, dict[int, dict[str, Any]]] = {}
    for raw in scan["rows"]:
        key = (str(raw["file"]), int(raw["line"]))
        if key not in carrier_of:
            continue
        before_of[id_of[key]] = raw["row"].get(CARRIER_KEY)
        plans.setdefault(key[0], {})[key[1]] = {
            "status": PLANNED, "manuscript": carrier_of[key], "row": raw["row"]}
    files = {rel: (workspace / rel).read_text(encoding="utf-8") for rel in plans}
    stamp_now = str(stamp or _S.now_iso().replace(":", "").replace("+", "_"))
    try:
        snap = _snapshot(workspace, sorted(files), stamp_now)
    except (OSError, ValueError) as exc:
        out["problems"].append(f"快照没落成 ⇒ 这一趟不写盘（{exc}）")
        return out
    out["snapshot"] = f"{REPAIR_SNAPSHOT_DIR}/{stamp_now}"
    out["snapshot_sha256"] = dict(snap)
    out["problems"].extend(_rewrite(files, plans, workspace))
    out["applied"] = True
    out["problems"].extend(_verify(workspace, files, plans))
    if not out["problems"]:
        out["written"] = [one["verification_id"] for one in out["planned"]]
        out["ledger"] = _append_ledger(workspace, {
            "at": _S.now_iso(), "command": "repair --fix-pending-carrier",
            "snapshot": out["snapshot"], "snapshot_sha256": snap,
            "files": sorted(files),
            "before": before_of,
            "written": {one["verification_id"]: one["manuscript"]
                        for one in out["planned"]},
            "unrepairable": [{"verification_id": x["verification_id"], "why": x["why"]}
                             for x in out["unrepairable"]],
        })
    return out


def repair_lines(out: Mapping[str, Any]) -> list[str]:
    """`repair --fix-pending-carrier` 的人读读数（判定全在 :func:`repair_pending_carrier`）。"""
    if not out.get("checked"):
        return ["[fix-pending-carrier] 没查成（一个字节都没写）："
                + str(out.get("why") or "（没有理由）")]
    head = ("[fix-pending-carrier] 已写盘" if out.get("applied")
            else "[fix-pending-carrier] 试运行（没有写盘）")
    lines = [f"{head}：空载体的「成立」签 {out.get('empty')} 行；"
             f"补 {len(out.get('planned') or [])} 行、判不了 "
             f"{len(out.get('unrepairable') or [])} 行"]
    for one in (out.get("planned") or [])[:20]:
        lines.append(f"  + {one.get('verification_id')}（{one.get('file')}:"
                     f"{one.get('line')}）→ {one.get('manuscript')}")
    if len(out.get("planned") or []) > 20:
        lines.append(f"  …另 {len(out['planned']) - 20} 行（--json 看全量）")
    for one in (out.get("unrepairable") or [])[:20]:
        lines.append(f"  - {one.get('verification_id')}：{one.get('why')}")
    if len(out.get("unrepairable") or []) > 20:
        lines.append(f"  …另 {len(out['unrepairable']) - 20} 行判不了（--json 看全量）")
    if out.get("snapshot"):
        lines.append(f"  写入前快照：{out['snapshot']}")
    if out.get("ledger"):
        lines.append(f"  修复账：{out['ledger']}（已追加一行）")
    for one in out.get("problems") or []:
        lines.append(f"  ! {one}")
    return lines
