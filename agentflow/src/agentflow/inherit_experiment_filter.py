# -*- coding: utf-8 -*-
"""经验继承（实验行筛选）：`experiments` 的签筛、V 凭据随行与悬空引用读数。

业主裁定（2026-12-15 逐字）：「那继承时不是只继承好的东西吗？半吊子的为什么继承？」
命题层早就有 `statement_triage`（只收有真 V 签的），实验层此前整表复制。本模块把同一
把尺补到 `experiments` 上：非 formal 的 `evidence_kind=proof` 只认
`numericproof.exhaustion_backing(...).state == "signed"`；formal proof 按
`verifier_output` 非空；`cross_check` / `heuristic` 不声称 proof 档，照旧继承；
`status=voided` 不再作为证据（先判）。本模块只读：不写盘、不发号。
"""
from __future__ import annotations

import copy
import re
from pathlib import Path
from typing import Any, Iterable, Mapping

from . import inherit_closure as IC
from . import schema as S

#: 实验行筛选（2026-12-15，业主「继承时不是只继承好的东西吗？半吊子的为什么继承？」）。
#:
#: 与命题层对称：`experiments` 里声称 proof 的行，只有产品唯一签读口
#: `numericproof.exhaustion_backing(...).state == "signed"` 才继承；formal 那一档按
#: `verifier_output` 非空；`cross_check` / `heuristic` 不声称 proof 档，照旧继承。
KEPT_PROOF_SIGNED = "inherit_proof_signed"
KEPT_PROOF_FORMAL = "inherit_proof_formal"
KEPT_NON_PROOF = "inherit_non_proof"

#: 实验行的拒因（逐条点名，读数里看得见"为什么不要这一条"）。
REJECT_PROOF_DEFECTIVE = "reject_proof_defective"
REJECT_PROOF_UNSIGNED = "reject_proof_unsigned"
REJECT_PROOF_STALE = "reject_proof_stale"
REJECT_PROOF_UNCHECKED = "reject_proof_unchecked"
REJECT_PROOF_NO_VERIFIER_OUTPUT = "reject_proof_no_verifier_output"
REJECT_PROOF_UNKNOWN_ROUTE = "reject_proof_unknown_route"
REJECT_EXPERIMENT_UNKNOWN_ROUTE = "reject_experiment_unknown_route"

#: 实验行拒因的固定顺序（新增只许往后加；三条 kept 排在前面）。
EXPERIMENT_REASONS: tuple[str, ...] = (
    KEPT_PROOF_SIGNED,
    KEPT_PROOF_FORMAL,
    KEPT_NON_PROOF,
    REJECT_PROOF_DEFECTIVE,
    REJECT_PROOF_UNSIGNED,
    REJECT_PROOF_STALE,
    REJECT_PROOF_UNCHECKED,
    REJECT_PROOF_NO_VERIFIER_OUTPUT,
    REJECT_PROOF_UNKNOWN_ROUTE,
    REJECT_EXPERIMENT_UNKNOWN_ROUTE,
)

#: 裁剪 exp: 引用的非签绑定字段（表 ⇒ 字段路径）。proof_text / statement_full 不在表里：
#: 它们被 V 签绑定，改了 sha 就变，一律原样保留并记进 `dangling_exp_refs`。
_EXP_TRIM_FIELDS: Mapping[str, tuple[str, ...]] = {
    "statements": ("quote_reason", "line_range.label"),
    "experiments": ("notes", "void_reason", "void_reason_note",
                    "params.tier_note", "params.cited_rows"),
}

_EXP_TOKEN_RE = re.compile(r"(?<![\w#.-])exp:(\d{4,6})(?![\w])")


def experiment_triage(source_root: str | Path, rows: Iterable[Mapping[str, Any]], *,
                      statements: Iterable[Mapping[str, Any]] = (),
                      backing_reader: Any = None) -> dict[str, Any]:
    """逐条判定实验行进不进目标（与 `statement_triage` 同形，带拒因与三态）。

    规则（2026-12-15）：
    - `status == "voided"` 不单独裁量：报告 §4.1 明说"作废行不继承"不是本次 proof
      签筛的必需条件；既有继承判据钉着历史作废行要原样继承（兼容）。作废的 proof 行
      仍按 V 签读（本真机 34 条作废 proof 全是 defective/unsigned ⇒ 照样拒），voided 的
      cross_check / heuristic 照旧继承；读数 `voided` 里把这一决定与条数写清；
    - `evidence_kind == "proof"` 且 `method == "formal"`：按 `verifier_output` 非空；
    - `evidence_kind == "proof"` 且非 formal：只认 `numericproof.is_exhaustion_proof`
      的结构判据，且 `exhaustion_backing(...).state == "signed"`；unsigned / defective /
      stale / unchecked 各有独立拒因，不折成同一句「没签」；
    - `cross_check` / `heuristic`：不声称 proof 档，照旧继承；
    - 词表外的 `evidence_kind`：fail-closed（三态读数里看得见）。
    """
    from . import numericproof as _NP      # 延迟导入：筛选是低层，避免导入环/贵依赖

    root = Path(source_root).expanduser().resolve()
    if backing_reader is None:
        backing_reader = _NP.exhaustion_backing
    problems: list[str] = []
    kept: list[str] = []
    kept_rows: dict[str, Mapping[str, Any]] = {}
    rejected: list[dict[str, Any]] = []
    unknown: list[dict[str, str]] = []
    by_reason: dict[str, int] = {code: 0 for code in EXPERIMENT_REASONS}
    states: dict[str, int] = {s: 0 for s in _NP.EXHAUSTION_BACKING_STATES}
    formal = 0
    scanned = 0
    voided_ids: set[str] = set()
    for row in rows:
        if not isinstance(row, Mapping):
            continue
        scanned += 1
        eid = str(row.get("experiment_id") or "")
        kind = str(row.get("evidence_kind") or "")
        status = str(row.get("status") or "")
        method = str(row.get("method") or "")
        record: dict[str, Any] = {"experiment_id": eid, "evidence_kind": kind,
                                  "method": method, "status": status}

        def _reject(code: str, detail: str, *,
                    backing: Mapping[str, Any] | None = None) -> None:
            record.update(verdict="reject", reason=code, detail=detail)
            if backing:
                record.update({k: backing.get(k) for k in
                               ("sign_state", "sign_checked", "v_verdict", "defect_step",
                                "ledger", "report_sha256") if k in backing})
            rejected.append(record)
            by_reason[code] = int(by_reason.get(code) or 0) + 1
            if code == REJECT_PROOF_UNCHECKED:
                unknown.append({"experiment_id": eid, "why": detail})

        if status == "voided" or str(row.get("voided_by") or "").strip():
            voided_ids.add(eid)
        if kind == "proof":
            if method == "formal":
                formal += 1
                if str(row.get("verifier_output") or "").strip():
                    record.update(verdict="inherit", reason=KEPT_PROOF_FORMAL,
                                  detail=("formal proof：verifier_output 非空 ⇒ "
                                          "按检查器原话继承（不要求 V 签）"))
                    kept.append(eid)
                    kept_rows[eid] = row
                    by_reason[KEPT_PROOF_FORMAL] += 1
                else:
                    _reject(REJECT_PROOF_NO_VERIFIER_OUTPUT,
                            "method=formal 但 verifier_output 为空 ⇒ 没有检查器原话，"
                            "不按 proof 档继承")
                continue
            if not _NP.is_exhaustion_proof(row):
                _reject(REJECT_PROOF_UNKNOWN_ROUTE,
                        (f"evidence_kind=proof 但 method={method!r} 既不是 formal、"
                         "也不是 E 的穷举证明行（is_exhaustion_proof=False）"
                         "⇒ fail-closed，不猜它换过什么形状"))
                continue
            try:
                got = backing_reader(row, root=root, statements=statements)
            except Exception as exc:  # noqa: BLE001 —— 读不出来是 unknown，不是 unsigned
                got = {"checked": False, "state": _NP.EXHAUSTION_BACKING_UNCHECKED,
                       "why": f"签读口抛异常（{type(exc).__name__}: {exc}）",
                       "report_sha256": "", "verdict": "", "defect_step": None,
                       "ledger": ""}
            if not isinstance(got, Mapping):
                got = {"checked": False, "state": _NP.EXHAUSTION_BACKING_UNCHECKED,
                       "why": "签读口没有返回读数"}
            state = str(got.get("state") or _NP.EXHAUSTION_BACKING_UNCHECKED)
            if state in states:
                states[state] += 1
            else:
                states[_NP.EXHAUSTION_BACKING_UNCHECKED] += 1
            backing = {"sign_state": state, "sign_checked": bool(got.get("checked")),
                       "v_verdict": str(got.get("verdict") or ""),
                       "defect_step": got.get("defect_step"),
                       "ledger": str(got.get("ledger") or ""),
                       "report_sha256": str(got.get("report_sha256") or "")}
            if state == _NP.EXHAUSTION_BACKING_SIGNED and got.get("checked"):
                ledger = str(got.get("ledger") or "")
                # 签凭据随行：这一格由后续 `inherit_closure` 显式加入文件闭包。
                record.update(verdict="inherit", reason=KEPT_PROOF_SIGNED,
                              detail=("V 签「" + str(got.get("verdict") or "") +
                                      "」盖住这一份 E 报告（"
                                      f"{str(got.get('report_sha256') or '')[:12]}…，"
                                      f"ledger={ledger}）⇒ 继承"),
                              **backing)
                kept.append(eid)
                kept_rows[eid] = row
                by_reason[KEPT_PROOF_SIGNED] += 1
                continue
            if state == _NP.EXHAUSTION_BACKING_SIGNED:
                _reject(REJECT_PROOF_UNCHECKED,
                        "签读口报 signed 但 checked=false（没查成不是签住）",
                        backing=backing)
            elif state == _NP.EXHAUSTION_BACKING_DEFECTIVE:
                _reject(REJECT_PROOF_DEFECTIVE,
                        (f"V 判「{got.get('verdict') or ''}」"
                         f"（defect_step={got.get('defect_step')}，"
                         f"ledger={got.get('ledger') or ''}）⇒ 有毛病的 proof 不继承；"
                         "欠改稿留在源盘"), backing=backing)
            elif state == _NP.EXHAUSTION_BACKING_STALE:
                _reject(REJECT_PROOF_STALE,
                        (f"签的是旧版报告（{got.get('why') or ''}）⇒ 不继承，"
                         "拿旧判词定生死会把半吊子带进来"), backing=backing)
            elif state == _NP.EXHAUSTION_BACKING_UNSIGNED:
                _reject(REJECT_PROOF_UNSIGNED,
                        (f"V 从没审过这一份 E 报告（{got.get('why') or ''}）"
                         "⇒ 没签的 proof 不继承"), backing=backing)
            elif state == _NP.EXHAUSTION_BACKING_UNCHECKED:
                _reject(REJECT_PROOF_UNCHECKED,
                        (f"签读口没查成（{got.get('why') or ''}）⇒ fail-closed 不继承；"
                         "三态：没查成不是没签"), backing=backing)
            else:
                _reject(REJECT_PROOF_UNKNOWN_ROUTE,
                        f"签读口回了词表外的 state={state!r} ⇒ fail-closed 不继承",
                        backing=backing)
            continue
        if kind in ("cross_check", "heuristic"):
            record.update(verdict="inherit", reason=KEPT_NON_PROOF,
                          detail=(f"evidence_kind={kind}（不声称 proof 档、不要 V 签）"
                                  "⇒ 照旧继承"))
            kept.append(eid)
            kept_rows[eid] = row
            by_reason[KEPT_NON_PROOF] += 1
            continue
        _reject(REJECT_EXPERIMENT_UNKNOWN_ROUTE,
                f"evidence_kind={kind!r} 不在产品词表 experiments 档内 ⇒ fail-closed")
    invariant = {"kept": len(kept), "rejected": len(rejected), "scanned": scanned,
                 "ok": len(kept) + len(rejected) == scanned}
    if not invariant["ok"]:
        problems.append(
            f"实验行筛选自己坏了：kept {len(kept)} + rejected {len(rejected)} "
            f"≠ scanned {scanned}（同一个事实两个算法不一致）")
    voided_reading = {
        "scanned": len(voided_ids),
        "inherited": [eid for eid in kept if eid in voided_ids],
        "rejected": [str(one.get("experiment_id") or "") for one in rejected
                     if str(one.get("experiment_id") or "") in voided_ids],
        "decision": "sign_rule_only",
        "why": ("本次不按 status=voided 单独裁量：报告 §4.1 把「作废行不继承」列为独立"
                "裁量（不是 proof 签筛的必需条件），既有历史作废行兼容判据也钉着它们可"
                "继承。作废 proof 行仍按 V 签读（defective/unsigned 照样拒），voided 的"
                " cross_check / heuristic 照旧继承。"),
    }
    return {"checked": not problems, "problems": problems, "scanned": scanned,
            "kept": kept, "kept_rows": kept_rows, "rejected": rejected,
            "by_reason": by_reason, "unknown": unknown, "states": states,
            "formal": formal, "voided": voided_reading,
            "dangling_exp_refs": [], "invariant": invariant}


def _clean_exp_tokens(value: Any,
                      keep: set[str]) -> tuple[Any, set[str]]:
    """把一段串/列表里指向「不在 kept 里的 exp:号」删除；返回 (新值, 被删的号)。"""
    removed: set[str] = set()

    def _repl(match: re.Match[str]) -> str:
        ident = match.group(1)
        if ident in keep:
            return match.group(0)
        removed.add(ident)
        return ""

    if isinstance(value, str):
        return _EXP_TOKEN_RE.sub(_repl, value), removed
    if isinstance(value, list):
        out: list[Any] = []
        for one in value:
            if isinstance(one, str):
                text, gone = _clean_exp_tokens(one, keep)
                out.append(text)
                removed |= gone
            else:
                out.append(one)
        return out, removed
    return value, removed


def _clean_at_path(node: Any, parts: list[str],
                   keep: set[str]) -> tuple[Any, set[str]]:
    """在 `copy.deepcopy` 之后的行上沿字段路径裁 exp: 引用。"""
    if not parts:
        return _clean_exp_tokens(node, keep)
    key = parts[0]
    if isinstance(node, Mapping) and key in node:
        new, removed = _clean_at_path(node[key], parts[1:], keep)
        node[key] = new
        return node, removed
    return node, set()


def _iter_exp_ref_fields(node: Any, keep: set[str], path: str = ""):
    """遍历一行里仍指向被丢实验号的字段（`(字段路径, 号集合)`）。"""
    if isinstance(node, str):
        ids = {m.group(1) for m in _EXP_TOKEN_RE.finditer(node)
               if m.group(1) not in keep}
        if ids:
            yield path, sorted(ids)
    elif isinstance(node, Mapping):
        for key, value in node.items():
            child = f"{path}.{key}" if path else str(key)
            yield from _iter_exp_ref_fields(value, keep, child)
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from _iter_exp_ref_fields(value, keep, f"{path}[{index}]")


def _trim_dangling_experiment_refs(tables: Mapping[str, list[dict]],
                                   keep: set[str]) -> list[dict[str, Any]]:
    """裁「非签绑定」字段里的 exp: 悬空引用，其余逐条记下来（可见，不静默）。

    不能改的是 V 签绑定的 `statements.proof_text` / `statement_full`：改一个字
    `proof_sha256` 就变，签当场失效。所以这一类留在原字节里，只在
    `dangling_exp_refs` 点名（`_id_closure` 也会照实报 dangling）。
    """
    records: list[dict[str, Any]] = []
    for table, paths in _EXP_TRIM_FIELDS.items():
        id_field = S.TABLES[table]["id_field"]
        for row in tables.get(table) or []:
            rid = str(row.get(id_field) or "")
            for path in paths:
                _new, removed = _clean_at_path(row, path.split("."), keep)
                if removed:
                    records.append({"table": table, "id": rid, "field": path,
                                    "exp_ids": sorted(removed), "action": "trimmed",
                                    "why": "非签绑定字段：指向被丢实验号的引用裁掉"})
    for table in ("statements", "experiments"):
        id_field = S.TABLES[table]["id_field"]
        for row in tables.get(table) or []:
            rid = str(row.get(id_field) or "")
            for path, ids in _iter_exp_ref_fields(row, keep):
                if table == "statements" and path in ("proof_text", "statement_full"):
                    why = "V 签绑定的正文不改写（改了 sha 签就失效）；只记读数"
                elif table == "experiments" and path == "observations.e_signature.proof_text":
                    why = "E 证明正文（statement_id_for_column 的认号键，保守保留）"
                else:
                    why = "非签绑定但不在本次列明的裁剪格，保守保留并逐条点名"
                records.append({"table": table, "id": rid, "field": path,
                                "exp_ids": ids, "action": "kept", "why": why})
    return records


def _add_experiment_credentials(root: Path, tables: Mapping[str, list[dict]],
                                files: dict[str, set[str]]) -> dict[str, Any]:
    """留存的 proof 实验行：把 `exhaustion_backing.ledger` 显式加入闭包。

    为什么不能只靠「碰巧被某条命题的签格/稿头签块引到」：那份可读性来自别人的
    文脉，命题一被拒、稿头一改签就丢。现在规则是"源盘 signed ⇒ 目标盘 signed"，
    凭据必须随行；formal 那一档不要求 V 签，不在此列。
    """
    out: dict[str, Any] = {"checked": True, "exhaustion_rows": 0, "signed": 0,
                           "ledgers": [], "added": [], "missing": [], "why": ""}
    rows = tables.get("experiments") or []
    if not rows:
        return out
    try:
        from . import numericproof as _NP      # 延迟导入：闭包是低层模块
    except Exception as exc:  # noqa: BLE001 —— 读不到判据模块是"没查成"
        out.update(checked=False, why=f"numericproof 读不到（{type(exc).__name__}: {exc}）")
        return out
    statements = tables.get("statements") or []
    for row in rows:
        if str(row.get("evidence_kind") or "") != "proof":
            continue
        if not _NP.is_exhaustion_proof(row):
            continue
        eid = str(row.get("experiment_id") or "")
        out["exhaustion_rows"] += 1
        try:
            got = _NP.exhaustion_backing(row, root=root, statements=statements)
        except Exception as exc:  # noqa: BLE001
            out["missing"].append({"experiment_id": eid,
                                   "why": f"exhaustion_backing 抛异常（{type(exc).__name__}: {exc}）"})
            continue
        if str(got.get("state") or "") != _NP.EXHAUSTION_BACKING_SIGNED:
            continue
        out["signed"] += 1
        ledger = IC._as_rel(got.get("ledger") or "")
        if ledger:
            out["ledgers"].append({"experiment_id": eid, "ledger": ledger})
            if (root / ledger).is_file():
                before = ledger in files
                IC._add(files, ledger,
                     f"experiments[{eid}] 的 V 凭据（exhaustion_backing.ledger）")
                if not before:
                    out["added"].append(ledger)
            else:
                out["missing"].append({
                    "experiment_id": eid, "path": ledger,
                    "why": "exhaustion_backing.ledger 记在台账上、盘上没有"})
        sha = str(got.get("report_sha256") or "").strip().lower()
        if not IC._HEX64.match(sha):
            continue
        for rel in (f"verifications/pending/{sha}.jsonl",
                    f"out/vsigns/{sha}.json"):
            if not (root / rel).is_file():
                continue
            before = rel in files
            IC._add(files, rel,
                 f"experiments[{eid}] 的 V 凭据（报告 sha {sha[:12]}…）")
            if not before:
                out["added"].append(rel)
    return out
