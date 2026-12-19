# -*- coding: utf-8 -*-
"""经验继承（筛选口径）：来源台账里哪些行进目标 —— 「唯一判据」在这一处。

## 业主口径（2026-12-02 逐字，唯一依据）

> 「继承命题台账时「只继承有真 V 签的」，「不继承 refuted 和猜想或是假 V 签占位之类的」」

这句话有三层，本模块逐层落成可复算的读数：

| 层 | 判据 | 拒因码（读数里逐条点名） |
|---|---|---|
| ① 不可用状态 | `status ∈ schema.STATEMENT_UNUSABLE_STATUSES`（`refuted` / `abandoned` / `superseded` / `disputed` / `pending_definition`） | `reject_status_refuted`（refuted 单列）/ `reject_status_unusable` |
| ② 猜想 | `kind == "conjecture"` | `reject_kind_conjecture` |
| ③ 假 V 签占位 | `proof_source == "citation"`，或"V 签位"那一格填的不是签凭据（`lit:000002` 这种文献号） | `reject_sign_placeholder` |
| ④ 真 V 签 | 上述都不成立时，问「产品唯一的签读口」 `vsigns.sign_reading`：`state == "signed"` 才算真签；`state == "signed_other_copy"`（签盖的正文 sha 与本行稿的正文 sha 逐字相同，只是签里记的稿路径是同一段正文的另一份副本）按真签收，单列 `inherit_real_v_sign_other_copy` | 不是 ⇒ `reject_no_real_v_sign`（带 `state` / `why`）；读不出来 ⇒ `reject_sign_unknown`（三态，不折成"没有"） |

## 为什么"真签"要问 `vsigns.sign_reading`，而不是"盘上有没有 `<sha>.json`"

`out/vsigns/<sha>.json` 在盘上「不等于」签过：那一份可能复算不上（票数不够 /
锚点行签不住）、可能属于同一命题的「另一版」正文（`stale` / `rejected`）、也可能是
别人那份稿的签（`borrowed`）。`vsigns.sign_reading` 是产品里"有没有签、签的是哪一版"
的唯一读口（其 docstring 逐字："唯一的『有没有签、签的是哪一版』"）；继承若自己再写
一套"文件在就算签"，两把尺分家时「收工门读 13、继承台账写 19」，而没有任何一处会报错。

所以：「判据只有一处实现」（本模块），它读的签「只有一处实现」（`vsigns.sign_reading`）。
拒绝时把 state 与 why 原样带出来 —— 读的人看得见"为什么这一条不算真签"。

## `signed_other_copy` 为什么按真签收（2026-12-12）

`vsigns.sign_reading` 把"签盖的正文 sha 与本行稿逐字相同、但签里记的稿路径是同一段
正文的另一份副本"单列成 `signed_other_copy`，而不是 `signed`：那一份稿自己没有
签。这个区分对「某一份稿签没签」是对的（收工门按稿读），但对继承这件事问的不是
同一句话：继承问的是「这条命题的证明正文有没有一份真 V 签」。签的 `artifact_sha`
已由 `sign_reading` 复算通过、并且与本行 `manuscripts[proof_no]` 那一份稿的
`## 证明` 正文 sha 逐字相等 ⇒ 签盖的就是这一行现在的正文，只是签里记的载体路径是
另一份副本（同一段字节的拷贝）。这既不是「借光」（`borrowed`：签是别条命题的，本模块
照样拒）、也不是「复算不上」（`unbacked`），更不是「没签过」（`unsigned`）。

所以这里单列一档收下，不改任何一格：被收下的行、它的 `manuscripts` 指针、
`proof_text` 与签文件都按原样搬走（正文不重写、指针不改写）。读数里点名
`inherit_real_v_sign_other_copy` 与两份路径，谁看继承台账都能看出"签在哪一份副本上"。

判据的反真空（`tests/test_inherit_signed_other_copy_counts.py`）：把行里的稿指针换成
另一份正文不同的稿 ⇒ `sign_reading` 不再回 `signed_other_copy`（正文 sha 对不上）
⇒ 照样 `reject_no_real_v_sign`。也就是说放行的不是"有这个状态词"，而是"签盖的字节
== 本行稿现在的字节"。

## 非命题行（`concept` / `definition`）：按同一把审核尺，只在依赖面里保留未签概念

业主那句管的是「命题」。产品自己的词表把 `concept` / `definition` 单列为
`schema.STATEMENT_NON_PROPOSITION_KINDS`（非命题行：它要的是"良定义"，不是"把证明
写清楚"，见 `closing.py` 的 `well_defined` 一档）。它们「按设计没有 V 签」：

- 若把它们一起按"没有真签"拒掉，依赖面会当场塌掉 —— p2 实测：只留 13 条有签命题时，
  `dependencies` 只剩 6 条（125 里 119 条的前提是概念行）；业主点名要"依赖面号漂移"
  跟着漂，漂成 6 条不是漂、是塌；
- 非命题行不冒充"成立的事实"：`evidencebits.derive_grade` 对它短路，收工门不算它承重。

2026-12-19（projects/orientation 真机取证）：旧口径「状态可用就继承」把
63 条 active 概念全搬进新工作区，其中只有 5 条 `bits.reviewed=true`（审过的
好概念），另 58 条未签（含 57 条不在任何被继承命题的依赖面里）—— 概念类
审核被绕开了。新口径与命题同一把尺：

- `bits.reviewed=true` 的概念（好概念）⇒ 继承，原因仍记 `inherit_non_proposition`；
- 未签概念（`bits.reviewed` 不为真）默认拒，记 `reject_concept_unreviewed`；
- 但若它是被继承命题的依赖面（`dependencies.source_stmt_id` 且
  `used_by=stmt:<kept>`，或该命题 `derived_from[]` 里点到它）⇒ 必须继承，
  原因单列 `inherit_dependency_concept`，并记进 `needs_proof[]`；
  新工作区的启动自愈（S5）据此开补证义务、派 M 安排补良定义证明并送审。
  不继承它会让依赖面悬空；无条件继承它又会把未审概念混进"好资产"。

## 三态（读不到 ≠ 没有）

- 源七张表读不出来 ⇒ 由 `inherit_closure.cited_closure` 受控失败，根本走不到这里；
- 某条命题的手稿路径记着、盘上没有 / 读不出来，或 `sign_reading` 自己抛异常 ⇒
  `reject_sign_unknown`（「fail-closed：不继承」，但读数记 unknown，不折成"没签"）。

## 行集连带改动（筛选的下游，必须一起做，否则目标里留死号）

| 表 | 处置 | 读数 |
|---|---|---|
| `statements` | 只留 `kept`；`derived_from[]` 里被拒的号删掉 | `derived_from` |
| `dependencies` | 两端（`used_by` / `source_stmt_id`）都必须在 `kept` 里；否则整条丢 | `dependencies.dropped[]` |
| `relations` | `concept_ids[]` / `concept_group_key` 指到被拒命题 ⇒ 整条丢 | `relations.dropped[]` |
| `analysis_reports` | 正文/键里引到的 `stmt:` 只要有一条不在 `kept` ⇒ 整份丢（它分析的是不进来的命题） | `analysis_reports.dropped[]` |
| `documents` | 保留（它是资产），只把 `claims[].citations` 里指向被拒命题的那几条摘掉 | `documents.citations_removed[]` |

"整条丢"与"摘引用"都逐条点名：继承的承诺是"目标里没有指向没搬进来的东西的号"，
不是"少拷一点、静默地少拷"。实测 p2 ⇒ 新工作区：`dependencies` 86/125（另 34 条消费方、
5 条行内引用被拒）、`analysis_reports` 1/3、`documents` 2/2（摘 1 条 citation、删 1 条
claim）、`statements` 23/29。

## 实验行（`experiments`）：同一把尺的另一半（2026-12-15）

业主「继承时不是只继承好的东西吗？半吊子的为什么继承？」把同一口径补到证据主张上：
非 formal 的 `evidence_kind=proof` 只认 `numericproof.exhaustion_backing(...).state
== "signed"`，formal proof 按 `verifier_output` 非空，`cross_check` / `heuristic`
照旧；`voided` 不单独裁量（理由与读数落进 `triage.experiments.voided`）。实现与
悬空引用裁剪在 :mod:`agentflow.inherit_experiment_filter`，本模块再导出并把
`experiment_triage` 接入 `filter_tables` / `registrable_closure`。

本模块只读源、不改源；不写盘、不发号。
"""
from __future__ import annotations

import copy
from pathlib import Path
from typing import Any, Iterable, Mapping

from . import schema as S
from . import inherit_closure as IC
from .inherit_experiment_filter import (EXPERIMENT_REASONS, KEPT_NON_PROOF,
                                          KEPT_PROOF_FORMAL, KEPT_PROOF_SIGNED,
                                          REJECT_EXPERIMENT_UNKNOWN_ROUTE,
                                          REJECT_PROOF_DEFECTIVE,
                                          REJECT_PROOF_NO_VERIFIER_OUTPUT,
                                          REJECT_PROOF_STALE, REJECT_PROOF_UNCHECKED,
                                          REJECT_PROOF_UNKNOWN_ROUTE,
                                          REJECT_PROOF_UNSIGNED, _EXP_TOKEN_RE,
                                          _EXP_TRIM_FIELDS, _clean_at_path,
                                          _clean_exp_tokens,
                                          _iter_exp_ref_fields,
                                          _trim_dangling_experiment_refs,
                                          experiment_triage)

#: 进了目标台账的三档（读数按它们数 `kept`）。
KEPT_SIGNED = "inherit_real_v_sign"
#: 真签，但签里记的稿路径是同一段正文的另一份副本（`signed_other_copy`）。
KEPT_SIGNED_OTHER_COPY = "inherit_real_v_sign_other_copy"
KEPT_NON_PROPOSITION = "inherit_non_proposition"
KEPT_DEPENDENCY_CONCEPT = "inherit_dependency_concept"

#: 没进目标台账的拆档（业主点名的三档 + 状态兜底 + 无真签 + 三态 + 未审概念）。
REJECT_STATUS_REFUTED = "reject_status_refuted"
REJECT_STATUS_UNUSABLE = "reject_status_unusable"
REJECT_KIND_CONJECTURE = "reject_kind_conjecture"
REJECT_SIGN_PLACEHOLDER = "reject_sign_placeholder"
REJECT_NO_REAL_SIGN = "reject_no_real_v_sign"
REJECT_SIGN_UNKNOWN = "reject_sign_unknown"
REJECT_CONCEPT_UNREVIEWED = "reject_concept_unreviewed"
REJECT_CONCEPT_PROOF_UNSIGNED = "reject_concept_proof_unsigned"

#: 拒因的固定顺序（读数与判据按它排；新增只许往后加）。
REASONS: tuple[str, ...] = (
    KEPT_SIGNED,
    KEPT_NON_PROPOSITION,
    REJECT_STATUS_REFUTED,
    REJECT_STATUS_UNUSABLE,
    REJECT_KIND_CONJECTURE,
    REJECT_SIGN_PLACEHOLDER,
    REJECT_NO_REAL_SIGN,
    REJECT_SIGN_UNKNOWN,
       # 2026-12-12 新增。按"新增只许往后加"排在最后；它算 kept（`by_reason` 与
       # `kept` 一起读），不是拒因 —— 排位不代表它是拒的那一档。
       KEPT_SIGNED_OTHER_COPY,
       KEPT_DEPENDENCY_CONCEPT,
       REJECT_CONCEPT_UNREVIEWED,
       REJECT_CONCEPT_PROOF_UNSIGNED,
   )

#: 非命题行（产品词表；不在本模块另立一份）。
NON_PROPOSITION_KINDS: tuple[str, ...] = tuple(S.STATEMENT_NON_PROPOSITION_KINDS)

def _id_field() -> str:
    return str(S.TABLES["statements"]["id_field"])


def _as_stmt_id(value: Any) -> str:
    """`stmt:000010` / `000010` / `" 000010 "` ⇒ `"000010"`；不是号 ⇒ 空串。"""
    text = str(value or "").strip()
    if text.startswith("stmt:"):
        text = text[len("stmt:"):]
    return text if text.isdigit() else ""


def latest_manuscript(row: Mapping[str, Any]) -> tuple[str, str]:
    """这一行的「现行」手稿：`(证明号, 路径)`（按行上的 `proof_no` 取）。

    现行稿不是"证明号最大的那一份"：台账行上的 `proof_no` 才是指向现行稿的那根指针；
    行上没有 `proof_no` 的旧行才退回最大证明号（唯一实现：
    `statementrowcells.current_manuscript`）。`sign_reading` 问的是"这一版正文签没签"，
    拿另一份号去问会把"改稿后没签"读成"签过"、或反过来。
    没有 `manuscripts` ⇒ `("", "")`（不猜 `manuscript_id`：那一格没有族、也没有版本）。
    """
    from . import statementrowcells as SRC   # 惰性：现行稿选择的唯一实现

    picked = SRC.current_manuscript(row)
    return str(picked.get("proof_no") or ""), str(picked.get("path") or "")


def _placeholder_reading(row: Mapping[str, Any]) -> dict[str, str]:
    """"V 签位"那一格填的是不是占位（文献号 / 别的非签凭据）。

    两种都被业主点名为"假 V 签占位"：

    - `bits.evidence.proof_source == "citation"`：这一行的"证明"是文献里的引文，
      V 签位填的是文献编号（`evidencebits` 写这一格的原话）；
    - V 签位（`reviewed_by.evidence` / `_kind_upgrade.basis` / `_grade_recomputed.basis`）
      非空，但 `inherit_closure._sign_pointer` 认不出它是签凭据（不是
      `verifications/**/*.jsonl`，例如 `lit:000002`）。

    `proof_source="citation"` 与"签位填了非签指针"只要命中一条就算占位。
    """
    ev = (row.get("bits") or {}).get("evidence") or {}
    source = str(ev.get("proof_source") or "")
    for cell, raw in IC._sign_cells(row):
        form, _rel, _anchor = IC._sign_pointer(raw)
        text = str(raw or "").strip().replace("\\", "/")
        if not text or form:
            continue
        # `out/vsigns/<sha>.json` 是「已发签的侧文件」（`test_kind_upgrade_pointer_is_the
        # _issued_sign` 钉的那一格），不是占位；其余"不是签凭据、也不是一条工作区相对
        # 路径"的串（`lit:000002` / 裸文献号 / 一句"待补"）才是占位。
        if text.startswith("out/vsigns/") and text.endswith(".json"):
            continue
        if IC._is_rel_path(text):
            continue
        if IC._CITATION_RE.fullmatch(text) or text.replace("-", "").isdigit():
            return {"cell": cell, "value": text,
                    "why": "V 签位填的是编号（不是签凭据）"}
    if source == "citation":
        cell = "bits.evidence.reviewed_by.evidence"
        for name, _raw in IC._sign_cells(row):
            cell = name
            break
        return {"cell": cell, "value": str((ev.get("reviewed_by") or {})),
                "why": "proof_source=citation（文献侧录入：V 签位填的是文献编号）"}
    return {}


def _sign_state(root: Path, row: Mapping[str, Any], *, reader: Any) -> dict[str, Any]:
    """这一条命题的「现行稿」有没有真 V 签（三态；唯一读口是 `vsigns.sign_reading`）。"""
    sid = str(row.get(_id_field()) or "")
    _key, rel = latest_manuscript(row)
    out: dict[str, Any] = {"checked": False, "state": "", "why": "", "manuscript": rel,
                           "proof_sha256": ""}
    if not rel:
        out.update(checked=True, state="body_absent",
                   why="这一行没有手稿路径 ⇒ 没有可比对的正文（不是「没签」，是「没有正文」）")
        return out
    path = root / rel
    if not path.is_file():
        out.update(checked=False, state="unknown",
                   why=f"手稿 {rel} 记在台账上、盘上没有 ⇒ 读不到正文（unknown，不折成没签）")
        return out
    try:
        got = reader(root, statement_id=sid, manuscript_path=rel)
    except Exception as exc:  # noqa: BLE001 —— 读不出来要报成 unknown，不许折成"没有"
        out.update(checked=False, state="unknown",
                   why=f"签读口抛异常（{type(exc).__name__}: {exc}）")
        return out
    if not isinstance(got, Mapping):
        out.update(checked=False, state="unknown", why="签读口没有返回读数")
        return out
    state = str(got.get("state") or "")
    out.update(checked=bool(state), state=state or "unknown",
               why=str(got.get("why") or ""),
               proof_sha256=str(got.get("sha") or ""))
    if not state:
        out.update(checked=False, state="unknown", why="签读口没有给 state")
    if state == "signed_other_copy":
        # 这一档要放行，判据必须落在"签盖的字节 == 本行稿现在的字节"上，而不是
        # 落在状态词上：把 `credential.manuscript` 那三格原样带出来（认签的目标稿
        # 路径 / 签里记的副本路径 / 两份正文 sha 是否相等）。
        cred = got.get("credential")
        mm = (cred.get("manuscript") if isinstance(cred, Mapping) else None) or {}
        out["other_copy"] = {
            "checked": bool(mm.get("checked")),
            "sha_matched": bool(mm.get("sha_matched")),
            "path_matched": bool(mm.get("path_matched")),
            "target_path": str(mm.get("target_path") or ""),
            "sign_path": str(mm.get("effective_path") or ""),
            "target_sha": str(mm.get("target_sha") or ""),
        }
    return out


def statement_triage(source_root: str | Path, rows: Iterable[Mapping[str, Any]], *,
                     sign_reader: Any = None,
                     tables: Mapping[str, list[dict]] | None = None) -> dict[str, Any]:
    """逐条判定"这一行进不进目标"，带拒因与三态（纯读）。

    返回::

        {"checked": bool, "problems": [str], "scanned": int,
         "kept": [stmt_id], "kept_rows": {stmt_id: row},
         "rejected": [{stmt_id, kind, status, reason, detail, sign_state}],
         "by_reason": {原因码: 条数}, "unknown": [...],
         "signed_other_copy": [{stmt_id, sign_path, row_path, body_sha}],
         "invariant": {"kept": n, "rejected": n, "scanned": n, "ok": bool}}

    判据顺序 = 业主那句话的顺序：状态 → 猜想 → 占位 → 真签。
    """
    root = Path(source_root).expanduser().resolve()
    if sign_reader is None:
        from . import vsigns as _VS      # 延迟导入：筛选是低层，避免导入环/贵依赖

        sign_reader = _VS.sign_reading
    problems: list[str] = []
    kept: list[str] = []
    kept_rows: dict[str, Mapping[str, Any]] = {}
    rejected: list[dict[str, Any]] = []
    unknown: list[dict[str, str]] = []
    other_copy_rows: list[dict[str, str]] = []
    pending_concepts: dict[str, Mapping[str, Any]] = {}
    pending_records: dict[str, dict[str, Any]] = {}
    needs_proof: list[dict[str, Any]] = []
    by_reason: dict[str, int] = {code: 0 for code in REASONS}
    scanned = 0
    field = _id_field()
    for row in rows:
        if not isinstance(row, Mapping):
            continue
        scanned += 1
        sid = str(row.get(field) or "")
        kind = str(row.get("kind") or "")
        status = str(row.get("status") or "")
        record: dict[str, Any] = {"stmt_id": sid, "kind": kind, "status": status}

        def _reject(code: str, detail: str, sign: Mapping[str, Any] | None = None) -> None:
            record.update(verdict="reject", reason=code, detail=detail)
            if sign:
                record["sign_state"] = str(sign.get("state") or "")
                record["sign_checked"] = bool(sign.get("checked"))
            rejected.append(record)
            by_reason[code] = int(by_reason.get(code) or 0) + 1
            if code == REJECT_SIGN_UNKNOWN:
                unknown.append({"stmt_id": sid, "why": detail})

        # ① 不可用状态（refuted 单列：业主点名的那一档）
        if status in S.STATEMENT_UNUSABLE_STATUSES:
            code = (REJECT_STATUS_REFUTED if status == "refuted"
                    else REJECT_STATUS_UNUSABLE)
            _reject(code, f"status={status}（不在册的依据：继承只登记还算数的命题）")
            continue
        # ② 猜想
        if kind == "conjecture":
            _reject(REJECT_KIND_CONJECTURE, "kind=conjecture（猜想不是已成立的结果）")
            continue
        # ③ 非命题行：审过的好概念跟着走；未签的等依赖面算完再决定（见模块 docstring）
        if kind in NON_PROPOSITION_KINDS:
            bits = row.get("bits") if isinstance(row.get("bits"), Mapping) else {}
            reviewed = bool(bits.get("reviewed"))
            proof_text = str(row.get("proof_text") or "")
            good_proof = True
            if reviewed and proof_text.strip():
                # 2026-12-19（orientation 真机验收）：bits.reviewed 为真还不够 ——
                # 概念行带 proof_text 时 verify 要求它是被 V 签过的良定义证明，且
                # 签的载体稿要随行继承（只认有 manuscripts 指针且 sign_reading=signed）。
                # 否则搬进目标就是 concept_row_carries_proof_text / unsigned 错。
                from . import conceptrows as _CR
                try:
                    _proof_no, _path = latest_manuscript(row)
                    wd = _CR.well_definedness_reading(
                        root, row, manuscript_path=_path,
                        proof_no=(_proof_no or None))
                except Exception:  # noqa: BLE001 —— 读不成按未签处理（fail-closed）
                    wd = {"state": "unsigned"}
                good_proof = (bool(row.get("manuscripts"))
                              and str(wd.get("state") or "") == "signed")
            if reviewed and good_proof:
                record.update(verdict="inherit", reason=KEPT_NON_PROPOSITION,
                              detail=f"kind={kind}（bits.reviewed=true：审过的好概念，按同一把审核尺继承）")
                kept.append(sid)
                kept_rows[sid] = row
                by_reason[KEPT_NON_PROPOSITION] += 1
            elif reviewed:
                record.update(verdict="reject", reason=REJECT_CONCEPT_PROOF_UNSIGNED,
                              detail=(f"kind={kind} 的 bits.reviewed 为真，但 proof_text 未获 "
                                      "V 签（或缺 manuscripts 载体指针）⇒ 不是好概念，不继承"))
                rejected.append(record)
                by_reason[REJECT_CONCEPT_PROOF_UNSIGNED] += 1
            else:
                pending_concepts[sid] = row
                pending_records[sid] = record
            continue
        # ④ 假 V 签占位
        placeholder = _placeholder_reading(row)
        if placeholder:
            _reject(REJECT_SIGN_PLACEHOLDER,
                    f"{placeholder['why']}（格 {placeholder['cell']} = "
                    f"{placeholder['value']}）")
            continue
        # ⑤ 真 V 签（唯一读口）
        sign = _sign_state(root, row, reader=sign_reader)
        if not sign.get("checked"):
            _reject(REJECT_SIGN_UNKNOWN, str(sign.get("why") or "签读不出来"), sign)
            continue
        state = str(sign.get("state") or "")
        if state == "signed_other_copy":
            other = sign.get("other_copy") or {}
            body = str(sign.get("proof_sha256") or "")
            # 放行的三条（缺一不许）：认签那一格查成了；签的正文 sha == 本行稿的
            # 正文 sha；签里记的稿路径与本行稿不是同一条（否则那叫 signed）。
            if (other.get("checked") and other.get("sha_matched")
                    and not other.get("path_matched")
                    and body and body == str(other.get("target_sha") or "")):
                record.update(
                    verdict="inherit", reason=KEPT_SIGNED_OTHER_COPY,
                    detail=("真 V 签（同一段正文的另一份副本）：签 `"
                            f"{other.get('sign_path')}` 的正文 sha {body[:12]}… 与本行稿 `"
                            f"{other.get('target_path')}` 的 `## 证明` 正文逐字相同 ⇒ "
                            "签盖的就是本行的正文；只是这一份稿没有它自己的签"
                            "（不改指针、不改正文，原样搬走）"),
                    sign_state=state, sign_checked=True,
                    other_copy=dict(other))
                other_copy_rows.append({"stmt_id": sid,
                                        "sign_path": str(other.get("sign_path") or ""),
                                        "row_path": str(other.get("target_path") or ""),
                                        "body_sha": body})
                kept.append(sid)
                kept_rows[sid] = row
                by_reason[KEPT_SIGNED_OTHER_COPY] += 1
                continue
        if state != "signed":
            _reject(REJECT_NO_REAL_SIGN,
                    f"签读数 state={sign.get('state')}（{sign.get('why') or '没有真签'}）",
                    sign)
            continue
        record.update(verdict="inherit", reason=KEPT_SIGNED,
                      detail=("真 V 签：`vsigns.sign_reading` 对现行稿读到 signed"
                              f"（正文 sha {str(sign.get('proof_sha256') or '')[:12]}…）"),
                      sign_state="signed", sign_checked=True)
        kept.append(sid)
        kept_rows[sid] = row
        by_reason[KEPT_SIGNED] += 1
    # 未签概念：只在"被继承命题的依赖面"里才保留，并点名为 needs_proof。
    if pending_concepts:
        needed: dict[str, str] = {}
        kept_set = set(kept)
        for dep in (tables or {}).get("dependencies") or []:
            used = _as_stmt_id(dep.get("used_by"))
            src = _as_stmt_id(dep.get("source_stmt_id"))
            if used in kept_set and src in pending_concepts:
                needed.setdefault(src, f"dependencies.dep_id={dep.get('dep_id')}"
                                       f" used_by={dep.get('used_by')}")
        for row in (tables or {}).get("statements") or []:
            sid = str(row.get(_id_field()) or "")
            if sid not in kept_set:
                continue
            for ref in row.get("derived_from") or []:
                rid = _as_stmt_id(ref)
                if rid in pending_concepts:
                    needed.setdefault(rid, f"statements[{sid}].derived_from")
        for sid, row in pending_concepts.items():
            record = pending_records[sid]
            if sid in needed:
                record.update(
                    verdict="inherit", reason=KEPT_DEPENDENCY_CONCEPT,
                    detail=(f"kind={row.get('kind')}（未签概念，但被继承命题的依赖面"
                            f"点到：{needed[sid]}）⇒ 必须继承；新工作区启动自愈会开补证义务"),
                    needs_proof=True, needed_by=needed[sid])
                kept.append(sid)
                kept_rows[sid] = row
                by_reason[KEPT_DEPENDENCY_CONCEPT] += 1
                needs_proof.append({
                    "stmt_id": sid, "label": str(row.get("label") or ""),
                    "kind": str(row.get("kind") or ""), "via": needed[sid],
                    "status": "needs_proof",
                })
            else:
                record.update(
                    verdict="reject", reason=REJECT_CONCEPT_UNREVIEWED,
                    detail=(f"kind={row.get('kind')} 的 bits.reviewed 不为真（未签概念），"
                            "且不在被继承命题的依赖面 ⇒ 不继承；先审成好概念再继承"))
                rejected.append(record)
                by_reason[REJECT_CONCEPT_UNREVIEWED] += 1

    invariant = {"kept": len(kept), "rejected": len(rejected), "scanned": scanned,
                 "ok": len(kept) + len(rejected) == scanned}
    if not invariant["ok"]:
        problems.append(
            f"筛选自己坏了：kept {len(kept)} + rejected {len(rejected)} "
            f"≠ scanned {scanned}（同一个事实两个算法不一致）")
    return {"checked": not problems, "problems": problems, "scanned": scanned,
            "kept": kept, "kept_rows": kept_rows, "rejected": rejected,
            "by_reason": by_reason, "unknown": unknown,
            "signed_other_copy": other_copy_rows, "needs_proof": needs_proof,
            "invariant": invariant}


# ---------------------------------------------------------------- 行集连带改动


def _deep_stmt_refs(obj: Any) -> set[str]:
    """一段 JSON 里指向 statements 的号（`stmt:` 记号出现在字符串值/字典键，
    以及 `stmt_id` 那一格的裸号）。"""
    refs: set[str] = set()

    def _walk(node: Any, key: str = "") -> None:
        if isinstance(node, Mapping):
            for k, value in node.items():
                if isinstance(k, str):
                    for match in IC._CITATION_RE.finditer(k):
                        if match.group(1) == "stmt":
                            refs.add(match.group(2))
                _walk(value, str(k) if isinstance(k, str) else key)
            return
        if isinstance(node, list):
            for value in node:
                _walk(value, key)
            return
        if isinstance(node, str):
            for match in IC._CITATION_RE.finditer(node):
                if match.group(1) == "stmt":
                    refs.add(match.group(2))
            if key == "stmt_id" and node.strip().isdigit():
                refs.add(node.strip())

    _walk(obj)
    return refs


def _keep_signed_proof_paths(root: str | Path, row: Mapping[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """命题的证明路径只留「自己的 V 签盖住的」那些，并重编路径号。

    2026-12-19 真机验收（000000 继承后 10 条路径、其中混着借用签的副本与未签
    历史稿）：源 000030 的 manuscripts 有 10 槽；继承时若整行搬，会把未签/借签的
    路径与手稿一起带进目标。口径：
      - 好路径 = vsigns.sign_reading(该路径) 的 state 为 signed（签盖的就是这一份）；
      - 现行 proof_no 若只读到 signed_other_copy（同一正文的另一份副本有签），
        保留它以免断现行指针；其余 unsigned / signed_other_copy / rejected 全剔除；
      - 其余已签路径（含历史版本、同路径多槽）全保留，手稿照搬；
      - 剩余路径的 proof_no 按旧号升序重编为 1..N，并同步 proofs / proof_history /
        reviewed_by / _grade_recomputed 里的 proof_no（sha 不动）；被剔除路径对应
        的 proofs / proof_history 条目一并去掉。
    返回 (新行, 读数)。读数进 filter_tables 的 readings.proof_paths 供台账复核。
    """
    sid = str(row.get(_id_field()) or "")
    kind = str(row.get("kind") or "")
    mss = row.get("manuscripts")
    report: dict[str, Any] = {"stmt_id": sid, "kept": [], "dropped": [],
                              "renumbered": []}
    if kind in NON_PROPOSITION_KINDS or not isinstance(mss, Mapping) or not mss:
        return dict(row), report
    from . import vsigns as _VS
    current = str(row.get("proof_no") or "")
    kept: dict[str, str] = {}
    states: dict[str, str] = {}

    def _path_sort_key(raw: Any) -> tuple[int, int, str]:
        text = str(raw)
        return (0, int(text), text) if text.isdigit() else (1, 0, text)

    for raw_key in sorted(mss, key=_path_sort_key):
        key = str(raw_key)
        path = str(mss.get(raw_key) or "")
        try:
            reading = _VS.sign_reading(root, statement_id=sid, proof_no=key,
                                       manuscript_path=path)
            state = str(reading.get("state") or "")
            checked = bool(reading.get("checked"))
        except Exception:  # noqa: BLE001 —— 读不成按不合格路径处理（fail-closed）
            state, checked = "unreadable", False
        states[key] = state
        keep = state == "signed" or (key == current and state == "signed_other_copy")
        if keep:
            kept[key] = path
            report["kept"].append({"proof_no": key, "path": path, "state": state})
        else:
            report["dropped"].append({"proof_no": key, "path": path,
                                      "state": state, "checked": checked})
    if not kept:
        # 一条已签路径都没有（异常源）：整行原样退回，不靠猜重编把现行指针改坏。
        report["kept"] = []
        return dict(row), report
    order = sorted(kept, key=_path_sort_key)
    remap = {old: str(i + 1) for i, old in enumerate(order)}
    for old, new in remap.items():
        if old != new:
            report["renumbered"].append({"old": old, "new": new})
    new_row = copy.deepcopy(dict(row))

    def _same_type(old: Any, new: str) -> Any:
        return int(new) if isinstance(old, int) and not isinstance(old, bool) else str(new)

    def _remap_proof_nos(obj: Any) -> None:
        if isinstance(obj, dict):
            for k, v in list(obj.items()):
                if k == "proof_no" and not isinstance(v, (dict, list)):
                    old = str(v)
                    if old in remap:
                        obj[k] = _same_type(v, remap[old])
                elif isinstance(v, (dict, list)):
                    _remap_proof_nos(v)
        elif isinstance(obj, list):
            for one in obj:
                if isinstance(one, (dict, list)):
                    _remap_proof_nos(one)

    new_mss: dict[str, Any] = {}
    for old in order:
        new_mss[remap[old]] = kept[old]
    new_row["manuscripts"] = new_mss
    old_shas = row.get("manuscript_sha256")
    if isinstance(old_shas, Mapping):
        new_row["manuscript_sha256"] = {remap[old]: old_shas[old]
                                        for old in order if old in old_shas}
    kept_old = set(order)
    for list_key in ("proofs", "proof_history"):
        items = new_row.get(list_key)
        if not isinstance(items, list):
            continue
        kept_items: list[Any] = []
        for item in items:
            # 这里还处在「旧 proof_no」坐标里：先按 kept_old 筛，重编在 _remap_proof_nos。
            pn = item.get("proof_no") if isinstance(item, Mapping) else None
            if pn in (None, "") or str(pn) in kept_old:
                kept_items.append(item)
            else:
                report.setdefault("dropped_proof_entries", []).append(
                    {"list": list_key, "proof_no": str(pn)})
        new_row[list_key] = kept_items
    _remap_proof_nos(new_row)
    return new_row, report


def filter_tables(tables: Mapping[str, list[dict]], triage: Mapping[str, Any], *,
                  root: str | Path,
                  experiments_triage: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """按筛选结果裁表（命题与实验两层；并逐条记"丢了什么、为什么"）。"""
    kept = {str(x) for x in (triage.get("kept") or [])}
    if experiments_triage is None:
        experiments_triage = experiment_triage(
            root, tables.get("experiments") or [],
            statements=tables.get("statements") or [])
    exp_tri = dict(experiments_triage)
    exp_kept = {str(x) for x in (exp_tri.get("kept") or [])}
    out: dict[str, list[dict]] = {table: list(rows or [])
                                  for table, rows in tables.items()}
    field = _id_field()
    out["statements"] = [dict(row) for row in (tables.get("statements") or [])
                         if str(row.get(field) or "") in kept]
    out["experiments"] = [dict(row) for row in (tables.get("experiments") or [])
                          if str(row.get("experiment_id") or "") in exp_kept]
    # 引用面：裁掉非签绑定字段里的 exp: 悬空引用，保留签绑定字段并逐条记读数。
    for table in ("statements", "experiments"):
        out[table] = [copy.deepcopy(row) for row in out[table]]
    # 只保留好命题的已签证明路径与手稿；坏路径剔除后路径号按 1..N 重编。
    proof_paths: list[dict[str, Any]] = []
    for idx, row in enumerate(out["statements"]):
        cleaned, report = _keep_signed_proof_paths(root, row)
        out["statements"][idx] = cleaned
        if report.get("dropped") or report.get("renumbered"):
            proof_paths.append(report)
    # 2026-12-19（orientation 真机验收）：research_questions 按设计不继承；实验行
    # 的 for_question_id 若原样搬走就是 dangling_question_ref（error）。清掉这一格，
    # 逐条记读数（它不是证明依据，问题归属由源工作区保留）。
    question_refs_cleared: list[dict[str, str]] = []
    for exp in out["experiments"]:
        qid = str(exp.get("for_question_id") or "")
        if qid:
            exp["for_question_id"] = None
            question_refs_cleared.append({
                "experiment_id": str(exp.get("experiment_id") or ""),
                "for_question_id": qid})
    dangling = _trim_dangling_experiment_refs(out, exp_kept)
    exp_tri["dangling_exp_refs"] = dangling
    # ---- `derived_from[]`（裸号，`_CITATION_RE` 不认它）
    derived_rows: list[dict[str, Any]] = []
    for row in out["statements"]:
        refs = [str(x) for x in (row.get("derived_from") or [])]
        stale = [x for x in refs if _as_stmt_id(x) not in kept]
        if stale:
            row["derived_from"] = [x for x in refs if _as_stmt_id(x) in kept]
            derived_rows.append({"stmt_id": str(row.get(field) or ""),
                                 "removed": stale})
    # ---- dependencies：两端都得在 kept 里
    deps_kept: list[dict] = []
    deps_dropped: list[dict[str, Any]] = []
    deps_unparsed: list[str] = []
    for row in out.get("dependencies") or []:
        used = _as_stmt_id(row.get("used_by"))
        source = _as_stmt_id(row.get("source_stmt_id"))
        raw_used = str(row.get("used_by") or "").strip()
        if not used:
            deps_unparsed.append(str(row.get("dep_id") or ""))
        if raw_used and not used:
            # 2026-12-19（orientation 取证）：9 条依赖的 used_by 是 `doc:000003/4/5`，
            # 而 documents 表按设计不继承 ⇒ 搬过去就是 9 条指向不存在文档的悬空引用。
            # 依赖是"给某个消费者用的"；消费者本身没进目标，这条边就不该进目标。
            deps_dropped.append({"dep_id": str(row.get("dep_id") or ""),
                                 "reason": "consumer_not_a_statement",
                                 "used_by": raw_used})
            continue
        if used and used not in kept:
            deps_dropped.append({"dep_id": str(row.get("dep_id") or ""),
                                 "reason": "consumer_not_inherited", "stmt_id": used})
            continue
        if source and source not in kept:
            deps_dropped.append({"dep_id": str(row.get("dep_id") or ""),
                                 "reason": "premise_not_inherited", "stmt_id": source})
            continue
        # 行里任何一处 `stmt:`（`label` / `quote` 这些自由文本也算）指到被拒命题 ⇒
        # 整条丢：留着就是"指向旧号的悬挂引用"，而依赖面的承诺是 0 条。
        stale_refs = sorted(_deep_stmt_refs(row) - kept)
        if stale_refs:
            deps_dropped.append({"dep_id": str(row.get("dep_id") or ""),
                                 "reason": "references_not_inherited",
                                 "stmt_ids": stale_refs})
            continue
        deps_kept.append(row)
    out["dependencies"] = deps_kept
    # ---- relations：`concept_ids[]` / `concept_group_key` 指到被拒命题 ⇒ 整条丢
    #
    # 真机 `ode-cdc-p346` 实测：354 条 relations 里有 21 条引到了被拒的定理/猜想
    # （`verify` 读成 `dangling_concept`）。不裁的话，目标里就带着 21 条指向没搬进来
    # 的号的边 —— "依赖面 0 悬挂"那条判据只扫 dependencies，会漏掉这一族。
    relation_kept: list[dict] = []
    relation_dropped: list[dict[str, Any]] = []
    for row in out.get("relations") or []:
        refs = {str(x) for x in (row.get("concept_ids") or []) if str(x).isdigit()}
        group = str(row.get("concept_group_key") or "")
        refs |= {part for part in group.split("|") if part.isdigit()}
        stale = sorted(refs - kept)
        if stale:
            relation_dropped.append({"relation_id": str(row.get("relation_id") or ""),
                                     "reason": "references_not_inherited",
                                     "stmt_ids": stale})
            continue
        relation_kept.append(row)
    out["relations"] = relation_kept
    # ---- analysis_reports：引到被拒命题 ⇒ 整份丢（它分析的是不进来的东西）
    reports_kept: list[dict] = []
    reports_dropped: list[dict[str, Any]] = []
    for row in out.get("analysis_reports") or []:
        refs = _deep_stmt_refs(row)
        stale = sorted(refs - kept)
        if stale:
            reports_dropped.append({"report_id": str(row.get("report_id") or ""),
                                    "reason": "references_not_inherited",
                                    "stmt_ids": stale})
            continue
        reports_kept.append(row)
    out["analysis_reports"] = reports_kept
    # ---- documents：留着（资产），只摘掉指向被拒命题的 citation
    #
    # `claims[]` 的规矩是"没有引用的断言不许存在"（`schema.Document.validate` 的 FC-02）。
    # 一条 claim 的 citations 若全指向被拒命题 ⇒ 这条 claim 本身没有出处了 ⇒ 删掉它
    # （不是留一条空引用去炸写库）；整份稿删空且不是"空研究稿"那一档 ⇒ 整份丢。
    citations_removed: list[dict[str, Any]] = []
    claims_removed: list[dict[str, Any]] = []
    docs_dropped: list[dict[str, Any]] = []
    residual: list[dict[str, Any]] = []
    docs_kept: list[dict] = []
    for row in out.get("documents") or []:
        row = dict(row)
        claims = row.get("claims")
        kept_claims: list[Any] = []
        if isinstance(claims, list):
            for claim in claims:
                if not isinstance(claim, Mapping):
                    kept_claims.append(claim)
                    continue
                claim = dict(claim)
                cits = claim.get("citations")
                if not isinstance(cits, list):
                    kept_claims.append(claim)
                    continue
                kept_cits: list[Any] = []
                removed_here: list[str] = []
                for cite in cits:
                    sid = _as_stmt_id(cite)
                    if sid and sid not in kept:
                        removed_here.append(str(cite))
                        citations_removed.append({
                            "doc_id": str(row.get("doc_id") or ""),
                            "claim_id": str(claim.get("claim_id") or ""),
                            "citation": str(cite)})
                        continue
                    kept_cits.append(cite)
                if cits and not kept_cits:
                    claims_removed.append({
                        "doc_id": str(row.get("doc_id") or ""),
                        "claim_id": str(claim.get("claim_id") or ""),
                        "removed": removed_here})
                    continue
                claim["citations"] = kept_cits
                kept_claims.append(claim)
            row["claims"] = kept_claims
        blank_report = (str(row.get("kind") or "") == "research"
                        and any(str(x or "").strip()
                                for x in (row.get("open_problems") or [])))
        if not kept_claims and not blank_report:
            docs_dropped.append({"doc_id": str(row.get("doc_id") or ""),
                                 "reason": "all_claims_reference_not_inherited"})
            continue
        docs_kept.append(row)
        stale_text = sorted(_deep_stmt_refs(row) - kept)
        if stale_text:
            residual.append({"doc_id": str(row.get("doc_id") or ""),
                             "stmt_ids": stale_text})
    out["documents"] = docs_kept
    readings = {
        "statements": {"scanned": int(triage.get("scanned") or 0),
                       "kept": len(out["statements"]),
                       "rejected": len(triage.get("rejected") or []),
                       "by_reason": dict(triage.get("by_reason") or {})},
        "experiments": {"scanned": int(exp_tri.get("scanned") or 0),
                        "kept": len(out["experiments"]),
                        "rejected": len(exp_tri.get("rejected") or []),
                        "by_reason": dict(exp_tri.get("by_reason") or {}),
                        "states": dict(exp_tri.get("states") or {}),
                        "formal": int(exp_tri.get("formal") or 0),
                        "voided": dict(exp_tri.get("voided") or {}),
                        "unknown": [dict(x) for x in (exp_tri.get("unknown") or [])],
                        "dangling_exp_refs": list(dangling)},
        "dependencies": {"scanned": len(tables.get("dependencies") or []),
                         "kept": len(deps_kept), "dropped": deps_dropped,
                         "unparsed_used_by": deps_unparsed},
        "relations": {"scanned": len(tables.get("relations") or []),
                      "kept": len(relation_kept), "dropped": relation_dropped},
        "analysis_reports": {"scanned": len(tables.get("analysis_reports") or []),
                             "kept": len(reports_kept), "dropped": reports_dropped},
        "documents": {"scanned": len(tables.get("documents") or []),
                      "kept": len(out["documents"]),
                      "citations_removed": citations_removed,
                      "claims_removed": claims_removed,
                      "dropped": docs_dropped,
                      "residual_refs": residual},
           "derived_from": {"rows": derived_rows},
           "question_refs_cleared": question_refs_cleared,
           "proof_paths": proof_paths,
       }
    return {"tables": out, "readings": readings, "experiments_triage": exp_tri}


def triage_summary(triage: Mapping[str, Any]) -> dict[str, Any]:
    """落进继承台账/CLI 的那一小份（够回答"跳过了哪几条、为什么"）。"""
    out: dict[str, Any] = {
        "scanned": int(triage.get("scanned") or 0),
        "kept": list(triage.get("kept") or []),
        "rejected": [dict(one) for one in (triage.get("rejected") or [])],
        "by_reason": dict(triage.get("by_reason") or {}),
        "unknown": [dict(one) for one in (triage.get("unknown") or [])],
           "signed_other_copy": [dict(one) for one in
                                 (triage.get("signed_other_copy") or [])],
           "needs_proof": [dict(one) for one in (triage.get("needs_proof") or [])],
           "invariant": dict(triage.get("invariant") or {}),
    }
    exp = triage.get("experiments")
    if isinstance(exp, Mapping):
        out["experiments"] = {
            "scanned": int(exp.get("scanned") or 0),
            "kept": list(exp.get("kept") or []),
            "rejected": [dict(one) for one in (exp.get("rejected") or [])],
            "by_reason": dict(exp.get("by_reason") or {}),
            "unknown": [dict(one) for one in (exp.get("unknown") or [])],
            "states": dict(exp.get("states") or {}),
            "formal": int(exp.get("formal") or 0),
            "voided": dict(exp.get("voided") or {}),
            "dangling_exp_refs": [dict(one) for one in
                                  (exp.get("dangling_exp_refs") or [])],
            "invariant": dict(exp.get("invariant") or {}),
        }
    return out


def registrable_closure(source_root: str | Path, *, triage: Mapping[str, Any] | None = None,
                        sign_reader: Any = None) -> dict[str, Any]:
    """「继承真正照着搬的那一份闭包」：先按业主口径筛命题台账，再算文件闭包。

    与 `inherit_closure.cited_closure`（源里被引的全部）共用 `_build_closure`：
    —— 筛选之后文件集只能从留下来的行走，否则会搬进"被拒命题自己的稿与签"。
    """
    root = Path(source_root).expanduser().resolve()
    raw = IC.cited_closure(root)
    if not raw.get("checked"):
        return raw
    tri = (dict(triage) if triage is not None else
           statement_triage(root, raw["tables"].get("statements") or [],
                            sign_reader=sign_reader, tables=raw["tables"]))
    etri: Mapping[str, Any] = (dict(tri.get("experiments"))
                               if isinstance(tri.get("experiments"), Mapping)
                               else experiment_triage(
                                   root, raw["tables"].get("experiments") or [],
                                   statements=raw["tables"].get("statements") or []))
    if (not tri.get("checked") or not etri.get("checked")):
        problems = list(tri.get("problems") or []) + list(etri.get("problems") or [])
        return {"checked": False, "problems": problems,
                "root": str(root), "tables": raw.get("tables") or {}, "files": {},
                "skipped": [], "readings": {"statement_triage": tri,
                                            "experiment_triage": etri},
                "counters": {}, "triage": {"statements": tri, "experiments": etri}}
    filtered = filter_tables(raw["tables"], tri, root=root,
                             experiments_triage=etri)
    closure = IC._build_closure(root, filtered["tables"])
    combined = dict(tri)
    combined["experiments"] = filtered.get("experiments_triage") or etri
    closure["triage"] = combined
    closure["filtered"] = filtered["readings"]
    closure["readings"]["statement_triage"] = tri
    closure["readings"]["experiment_triage"] = combined["experiments"]
    closure["readings"]["filtered_out"] = filtered["readings"]
    closure["readings"]["source_raw"] = {
        "copied": int((raw.get("readings") or {}).get("copied") or 0),
        "skipped": int((raw.get("readings") or {}).get("skipped") or 0),
        "tables": {table: len(rows or []) for table, rows in raw["tables"].items()},
    }
    return closure
