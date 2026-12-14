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

## 这一格该由谁写（2026-12-14，按盘上三条事实判）

这一格的唯一写者是 V 的收方秘书（`v_pending_write.record_pending_sign`）。出问题的是
写口漏了参数之后的存量行，而存量行在角色面上没有写口：

1. D 到不了 V（`capabilities.ALLOWED_EDGES["D"]` 只有 A/B/C/E/F）；
2. V 的工具面按结构剥掉一切写工具（`tools.READ_ONLY_ROLES` 含 `"V"`），`fs.write`
   受控拒 `role_denied`；
3. E 到 V 的边在，但 V 那一侧仍然没有这一格的写口 —— 换谁去叫都一样。

所以只能由框架侧补，且只补「行上已经记着是哪一份稿、那份稿的正文 sha 就是这一行的
正文 sha」这一档：那不是替人挑，是把行上已有的事实读回来（第 1 档）。第二档（只有正文
sha、要替它选唯一那一份）是推导而不是读回，清扫不自动写，只列出来等显式入口或人裁定。
`fill_carrier` 是这一格的受控写口：调用方必须点名一份稿，正文 sha 不符就受控拒并点名
（越界不写），拒信四件事齐（动作 / 拒因 / 正路 / 读数）。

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
#: 清扫只自动写的那一档（`scope`）：计划里按什么认出来的。
TIER_RECORDED = "recorded"   # 行上记着载体，且那份稿的正文 sha 就是这一行的正文 sha
TIER_UNIQUE = "unique"       # 只有正文 sha，按它反查到唯一一份稿（推导，不自动写）
SCOPE_ALL = "all"
SCOPE_RECORDED = "recorded"

#: 受控补写口（`fill_carrier`）的拒码。每个都用 `_fill_refusal` 拼四件事。
FILL_ROW_NOT_FOUND = "carrier_fill_row_not_found"
FILL_NOT_A_SIGN = "carrier_fill_not_a_sign"
FILL_ALREADY_FILLED = "carrier_fill_already_filled"
FILL_MANUSCRIPT_MISSING = "carrier_fill_manuscript_missing"
FILL_BODY_MISMATCH = "carrier_fill_body_mismatch"
FILL_RECORDED_DISAGREES = "carrier_fill_recorded_disagrees"
FILL_UNREADABLE = "carrier_fill_unreadable"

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
        entry.update(status=PLANNED, tier=TIER_RECORDED, manuscript=op,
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
        entry.update(status=UNREPAIRABLE, tier="", manuscript="", why=why)
        return entry
    if len(hits) == 1:
        entry.update(status=PLANNED, tier=TIER_UNIQUE, manuscript=hits[0],
                     why="候选唯一")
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
    entry.update(status=UNREPAIRABLE, tier="", manuscript="", why=why)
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


def carrier_cell_reason(*, root: Any, sha: str,
                        rows: list[Mapping[str, Any]]) -> str:
    """「签在、载体格空」那一档的拒信：四件事齐（动作 / 拒因 / 正路 / 读数）。

    ## 为什么这一步要写这么长

    这一档的下一步以前写成「先把正文落成一份稿 → 派 V 带 `proof_manuscript` 审」。
    对存量行那是错的建议：稿已经在盘上、签也已经盖在它上面，缺的只是台账那一行
    上的 `manuscript` 格（写侧漏了参数）。照着旧建议去重签，会撞「同一份正文只认领
    一次」—— 那一签早就归了别的命题，重签只会多一份没人认的签。

    所以这里现算「这一格能不能确定性补上」：行上记着 `object_path`（`manuscripts/`
    下的一份稿）而那份稿的正文 sha 就是这一份 ⇒ 清扫（`selfheal` 的 S4）或
    `repair --fix-pending-carrier --apply` 会把这一格补成它；补不了（行上没记、
    多份候选、一份都对不上）就明说是人裁定的活。判据本体在
    `signcarrierrepair._plan_one`，这里只把它的读数念出来。
    """
    ids = [str(one.get("verification_id") or "") for one in rows]
    ids_text = "、".join(x for x in ids if x) or "（没有号）"
    recorded: dict[str, str] = {}
    try:
        from . import verifications as _VR

        pending, _bad = _VR.pending_rows(root)
        for item in pending:
            vid = str((item or {}).get("verification_id") or "")
            if vid in ids:
                recorded[vid] = str((item or {}).get("object_path") or "")
        by_sha = _body_shas_of_manuscripts(Path(str(root or ".")))
        hits = list(by_sha.get(str(sha or "").lower()) or [])
    except Exception as exc:  # noqa: BLE001 —— 反查不到就不猜，照实说没查成
        return (f"这一份正文（sha {sha[:12]}…）在 V 的台账里有 {len(rows)} 行「成立」"
                f"（{ids_text}），但那些行的 `manuscript` 格是空的 —— 签在、载体格空。"
                "这一格能不能确定性补上，反查没查成"
                f"（{type(exc).__name__}: {exc}）⇒ 请走 "
                "`repair --fix-pending-carrier`（缺省干跑，会逐行给出能补 / 判不了）。")
    fillable: list[str] = []
    stuck: list[str] = []
    for one in rows:
        vid = str(one.get("verification_id") or "")
        op = recorded.get(vid, "").replace("\\", "/")
        if op.startswith("manuscripts/") and op in hits:
            fillable.append(f"{vid} → `{op}`")
        elif len(hits) == 1:
            stuck.append(f"{vid}（行上没记载体，正文 sha 只对上一份 `{hits[0]}`）")
        elif hits:
            stuck.append(f"{vid}（行上记的载体与正文对不上，另有 {len(hits)} 份候选）")
        else:
            stuck.append(f"{vid}（一份稿的正文 sha 都对不上）")
    right = ("正路：这一格由框架侧按行上记着的载体确定性地补（`selfheal` 的 S4 在开工清扫"
             "里做；显式入口 `repair --fix-pending-carrier --apply`），不用重签、也不用"
             "另落一份稿 —— 稿已经在盘上、签也已经盖在它上面。")
    if stuck and not fillable:
        right += ("判不了的那几条要人裁定（" + "；".join(stuck[:5]) + "）："
                  "同一份正文落在多份稿上、或行上记的载体与正文已不一致时，这一格不猜。")
    elif stuck:
        right += "另有要人裁定的：" + "；".join(stuck[:5]) + "。"
    return (f"这一份正文（sha {sha[:12]}…）在 V 的台账里有签，但那一签是内联审出来的"
            f"（台账行上没有 `manuscript` 载体格；{len(rows)} 行：{ids_text}）—— "
            "内联签没有载体，签块 / `## 依赖` / 按号寻址三样都落不了盘。"
            + right
            + (("现在就能确定性补上的：" + "；".join(fillable[:5]) + "。")
               if fillable else ""))


def repair_pending_carrier(root: str | Path, *, apply: bool = False,
                           stamp: str = "", scope: str = SCOPE_ALL) -> dict[str, Any]:
    """`repair --fix-pending-carrier [--apply]` 的实现体（缺省 dry-run，一个字节都不写）。

    `scope` 决定"哪一档进计划"：

    - `all`（缺省，显式入口那一档）：记录载体那一档 + 候选唯一那一档都补；
    - `recorded`（清扫自动写那一档）：只补「记录载体 + 正文 sha 一致」—— 那是把行上
      已经记着的事实读回来；候选唯一那一档是推导，自动写它等于替人挑，列进 `deferred`。

    返回 `{checked, applied, root, files, signed, empty, counts, planned, deferred,
    unrepairable, written, snapshot, snapshot_sha256, ledger, problems, reason}`。
    """
    workspace = Path(str(root or "")).expanduser().resolve()
    out: dict[str, Any] = {
        "checked": False, "applied": False, "root": str(workspace),
        "files": 0, "signed": 0, "empty": 0, "counts": {},
        "planned": [], "deferred": [], "unrepairable": [], "written": [],
        "snapshot": "", "snapshot_sha256": {}, "ledger": "",
        "problems": [], "why": "", "scope": str(scope or SCOPE_ALL),
    }
    pending = workspace / "verifications" / "pending"
    if not pending.is_dir():
        out["why"] = f"`{pending}` 不在盘上 ⇒ 没查成（不是「没有要补的行」）"
        return out
    scan = scan_pending(workspace)
    by_sha = _body_shas_of_manuscripts(workspace)
    out.update(checked=True, files=scan["files"], signed=scan["signed"],
               empty=scan["empty"])
    recorded_only = str(scope or "") == SCOPE_RECORDED
    for raw in scan["rows"]:
        one = _plan_one(raw, by_sha)
        if one["status"] != PLANNED:
            out["unrepairable"].append(one)
        elif recorded_only and one.get("tier") != TIER_RECORDED:
            one = dict(one)
            one.update(status=UNREPAIRABLE, manuscript="",
                       why=("只有正文 sha、没有记录载体（候选唯一 = "
                            f"`{one.get('manuscript')}`）⇒ 自动清扫不替你挑；"
                            "要补就显式走 `repair --fix-pending-carrier --apply`"))
            out["unrepairable"].append(one)
        else:
            out["planned"].append(one)
    out["counts"] = {PLANNED: len(out["planned"]),
                     UNREPAIRABLE: len(out["unrepairable"])}
    deferred = sum(1 for x in out["unrepairable"] if x.get("tier") == TIER_UNIQUE)
    out["deferred"] = [{"verification_id": x["verification_id"],
                        "manuscript": x.get("manuscript") or "",
                        "why": x["why"]}
                       for x in out["unrepairable"] if x.get("tier") == TIER_UNIQUE]
    multi = sum(1 for x in out["unrepairable"]
                if len(x.get("candidates") or []) > 1)
    zero = len(out["unrepairable"]) - multi - deferred
    out["reason"] = (f"空载体的「成立」签 {out['empty']} 行（签行共 {out['signed']} 行 / "
                     f"{out['files']} 份文件）：能补的 {len(out['planned'])} 行"
                     f"（记录载体一致），判不了的 {len(out['unrepairable'])} 行"
                     f"（其中多份 {multi} 行、零份 {zero} 行、"
                     f"候选唯一但不在这一档 {deferred} 行）")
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
            "scope": str(out.get("scope") or SCOPE_ALL),
            "snapshot": out["snapshot"], "snapshot_sha256": snap,
            "files": sorted(files),
            "before": before_of,
            "written": {one["verification_id"]: one["manuscript"]
                        for one in out["planned"]},
            "unrepairable": [{"verification_id": x["verification_id"], "why": x["why"]}
                             for x in out["unrepairable"]],
        })
    return out


def _fill_refusal(code: str, *, action: str, why: str, right_path: str,
                  reading: Mapping[str, Any]) -> dict[str, Any]:
    """受控拒的四件事拼成同一份返回（动作 / 拒因 / 正路 / 读数），一个字节都不写。"""
    reading_now = dict(reading)
    return {"checked": True, "applied": False, "written": False, "refused": code,
            "action": action, "why": why, "right_path": right_path,
            "reading": reading_now,
            "message": (f"{code}：{why} 正路：{right_path} 读数："
                        + "；".join(f"{k}={v!r}" for k, v in reading_now.items()))}


def fill_carrier(root: str | Path, *, verification_id: str = "", file: str = "",
                 line: int = 0, manuscript: str = "", apply: bool = False,
                 stamp: str = "") -> dict[str, Any]:
    """这一格（`manuscript`）的受控补写口：只补「点名的那一份稿的正文 sha 就是这一行的」。

    谁可以调：框架侧（清扫 / 继承 / 运维入口）。不是模型可达的工具面 —— V 的只读是
    三条结构保证（声明、工具面、冷启动提示词），给它一个"事后指定载体"的写口等于让
    「V 的判词只是陈述」变成「V 可以事后挑稿」。所以这一口刻意落在框架这一侧，和这一格
    的写者（`v_pending_write`）同一边。

    判据（按顺序；任一不过就受控拒，一个字节都不写）：
    1. 行在不在（按 `verification_id`，或 `file` + `line`）；
    2. 这一行是不是「成立」签；
    3. 这一格是不是已经填过（已填 ⇒ 不改）；
    4. 点名的那份稿在不在、读不读得出；
    5. 它的正文 sha（`proofregistry.proof_sha`，与签同一把尺）是不是就是这一行的
       `proof_sha256` —— 不是就点名两个 sha 拒；
    6. 行上若记着另一份载体（`object_path` 是 `manuscripts/` 下的稿），点名的那一份
       必须就是它 —— 记录说 A、你要写 B ⇒ 拒（记录与请求互相矛盾时不由写口裁决）。

    返回 `{checked, applied, written, refused, action, why, right_path, reading,
    message, verification_id, manuscript, snapshot, ledger, problems}`。
    """
    workspace = Path(str(root or "")).expanduser().resolve()
    action = (f"给 pending 签 {verification_id or (f'{file}:{line}' if file else '（未点名）')}"
              " 的载体格补写一份稿")
    reading: dict[str, Any] = {"root": str(workspace), "verification_id": verification_id,
                               "file": file, "line": int(line or 0),
                               "manuscript": str(manuscript or "")}
    pending = workspace / "verifications" / "pending"
    if not pending.is_dir():
        return _fill_refusal(FILL_UNREADABLE, action=action,
                             why=f"`{pending}` 不在盘上 ⇒ 这一格读不出来",
                             right_path="确认工作区根给对了，再重交这一笔",
                             reading=reading)
    scan = scan_pending(workspace)
    if not scan["files"]:
        return _fill_refusal(FILL_UNREADABLE, action=action,
                             why="pending 目录下一份台账都没有 ⇒ 这一格读不出来",
                             right_path="先确认这一签真的落在 `verifications/pending/` 下",
                             reading={**reading, "files": 0})
    wanted = str(verification_id or "").strip()
    row = None
    for raw in scan["rows"]:
        if wanted and str(raw["verification_id"]).strip() == wanted:
            row = raw
            break
        if not wanted and file and raw["file"] == str(file) and int(raw["line"]) == int(line or 0):
            row = raw
            break
    if row is None:
        return _fill_refusal(FILL_ROW_NOT_FOUND, action=action,
                             why=("空载体的「成立」签里找不到这一行"
                                  f"（点了 {wanted or f'{file}:{line}'}）"),
                             right_path=("按 `scan_pending` 的读数点名："
                                         "`verification_id` 或 `file` + `line`"),
                             reading={**reading, "empty_rows": int(scan["empty"])})
    rel = str(manuscript or "").strip().replace("\\", "/")
    row_reading = {"verification_id": row["verification_id"],
                   "file": row["file"], "line": row["line"],
                   "proof_sha256": row["proof_sha256"],
                   "object_path": row["object_path"],
                   "verdict": _text(row["row"].get("verdict"))}
    if _text(row["row"].get("verdict")).strip() != SIGN_VERDICT:
        return _fill_refusal(FILL_NOT_A_SIGN, action=action,
                             why=(f"这一行不是「{SIGN_VERDICT}」签（读到 "
                                  f"{row_reading['verdict']!r}）"),
                             right_path="这一格只补「成立」签；别的判词不补",
                             reading={**reading, **row_reading})
    if _text(row["row"].get(CARRIER_KEY)).strip():
        return _fill_refusal(FILL_ALREADY_FILLED, action=action,
                             why=(f"这一格已经填着 `{row['row'].get(CARRIER_KEY)}`"),
                             right_path="已填的格不改写（要改就是另一件事，走人裁定）",
                             reading={**reading, **row_reading})
    if not rel:
        return _fill_refusal(FILL_MANUSCRIPT_MISSING, action=action,
                             why="没有点名要补哪一份稿（`manuscript` 空）",
                             right_path=("点名行上记着的那一份（`object_path`），"
                                         "或正文 sha 反查到的那唯一一份"),
                             reading={**reading, **row_reading})
    path = workspace / rel
    if not rel.startswith("manuscripts/") or not path.is_file():
        return _fill_refusal(FILL_MANUSCRIPT_MISSING, action=action,
                             why=(f"`{rel}` 不是 `manuscripts/` 下的一份稿，"
                                  "或盘上没有这一份"),
                             right_path="只认 `manuscripts/` 下真实存在的稿",
                             reading={**reading, **row_reading})
    try:
        body_sha = _PR.proof_sha(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError) as exc:
        return _fill_refusal(FILL_MANUSCRIPT_MISSING, action=action,
                             why=f"`{rel}` 读不出来（{type(exc).__name__}: {exc}）",
                             right_path="确认这份稿可读（编码 / 权限）再重交",
                             reading={**reading, **row_reading})
    want = row["proof_sha256"]
    if body_sha != want:
        return _fill_refusal(FILL_BODY_MISMATCH, action=action,
                             why=(f"`{rel}` 的正文 sha 是 {body_sha[:12]}…，"
                                  f"而这一行签的是 {want[:12]}… ⇒ 正文不一致"),
                             right_path=("换一份正文 sha 等于这一行的稿；"
                                         "一份都对不上就不补（这一格不猜）"),
                             reading={**reading, **row_reading,
                                      "manuscript_body_sha256": body_sha})
    recorded = _text(row["object_path"]).replace("\\", "/")
    if recorded.startswith("manuscripts/") and recorded != rel:
        return _fill_refusal(FILL_RECORDED_DISAGREES, action=action,
                             why=(f"这一行记着的载体是 `{recorded}`，而这一笔要写 `{rel}` "
                                  "⇒ 记录与请求互相矛盾"),
                             right_path=(f"写行上记着的那一份（`{recorded}`）；"
                                         "要换载体是另一件事，走人裁定"),
                             reading={**reading, **row_reading})
    out: dict[str, Any] = {"checked": True, "applied": False, "written": False,
                           "refused": "", "action": action, "why": "",
                           "right_path": "", "message": "",
                           "verification_id": row["verification_id"],
                           "manuscript": rel, "snapshot": "", "ledger": "",
                           "problems": [], "reading": {**reading, **row_reading,
                                                       "manuscript_body_sha256": body_sha}}
    if not apply:
        out.update(why="试运行：一个字节都没写", right_path="加 `apply=True` 才写盘")
        return out
    plans = {row["file"]: {int(row["line"]): {"status": PLANNED, "manuscript": rel,
                                              "row": row["row"]}}}
    files = {row["file"]: (workspace / row["file"]).read_text(encoding="utf-8")}
    stamp_now = str(stamp or _S.now_iso().replace(":", "").replace("+", "_"))
    try:
        snap = _snapshot(workspace, sorted(files), stamp_now)
    except (OSError, ValueError) as exc:
        out["problems"].append(f"快照没落成 ⇒ 这一笔不写盘（{exc}）")
        return out
    out["snapshot"] = f"{REPAIR_SNAPSHOT_DIR}/{stamp_now}"
    out["problems"].extend(_rewrite(files, plans, workspace))
    out["applied"] = True
    out["problems"].extend(_verify(workspace, files, plans))
    out["written"] = not bool(out["problems"])
    if out["written"]:
        out["ledger"] = _append_ledger(workspace, {
            "at": _S.now_iso(), "command": "fill_carrier",
            "verification_id": row["verification_id"], "manuscript": rel,
            "snapshot": out["snapshot"], "snapshot_sha256": snap,
            "files": sorted(files),
            "before": {row["verification_id"]: row["row"].get(CARRIER_KEY)},
            "written": {row["verification_id"]: rel}})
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
             f"{len(out.get('unrepairable') or [])} 行"
             + (f"（档位 {out.get('scope')}）" if out.get("scope") else "")]
    for one in (out.get("deferred") or [])[:10]:
        lines.append(f"  ~ {one.get('verification_id')}：{one.get('why')}")
    if len(out.get("deferred") or []) > 10:
        lines.append(f"  …另 {len(out['deferred']) - 10} 行候选唯一、留给显式入口")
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
