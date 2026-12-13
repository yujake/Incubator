# -*- coding: utf-8 -*-
"""已认领的 pending 复核必须算在册（真机 `projects/ode-cdc-p346` 的 stmt:000039#p2）。

## 现场（只读复算见 `temp/promote/`）

```text
statements 行：proof_no=2、proof_text 的正文 sha = 015e6b9a…、
              bits.evidence.reviewed_by_proof = {"1": true, "2": true}
verifications/000039.jsonl：4 行，全是 #p1、正文 sha a6a5b733… / c013168b…（旧版）
verifications/pending/015e6b9a….jsonl：6 行「成立」，且 statement_id / stmt_id 已回写
              000039、claimed_at=2026-11-29T17:49:08+08:00（6 行里最新一趟 3/3 是 u-000069/70/71）
```

⇒ `proof_review_gap` 读成 `unsigned`、`_signature_basis` 读成 `signed=False`，于是
B 在 17:49:08 同一笔里把 kind 从 theorem 降到 conjecture
（`_kind_upgrade.downgraded=true`，理由逐字「V 的一签（`verifications/<命题号>.jsonl` 里
没有盖住现行正文、判「成立」的签）」）。

## 既有设计怎么说的（本文件守的就是这几句）

1. pending 台账是"V 在命题还没在册时审的那一签"的正本；B 收录拿到号之后，
   唯一写口 `vsigns.bind_pending_claim` 只回写 `statement_id`，不搬文件
   （`v_pending_read.py` 的 `_claimed_pending_rows` docstring）；
2. "已认领的 pending 行算在册"的唯一并入口是 `verifications._claimed_pending_rows`
   （`v_rowread.list_verifications` 用它，`v_vocab.py` 注明"并入口只有这一处"）；
3. 认领完成之后 `proof_review_gap` 应当报 `pending=False / claimed=True`
   （`evidencebits.kind_following_grade` 的 docstring、`register_statement.py` 的
   2026-11-11 p283 那一段逐字这么写）。

## 断在哪（改前）

`review_standing` / `proof_review_gap` 的 pending 回退只在"在册台账一行都没有 /
文件不在盘上"时发生（FIX186-D1）。于是在册台账有旧版的签、而现行正文的签只在
已认领的 pending 叠里时，两个读口都看不见它 —— 设计与实现对不上。

## 判据

| # | 造什么 | 期望 |
|---|---|---|
| a | 在册台账只有旧版行 + 现行正文的 3 票「成立」已认领 | `proof_review_gap` / `review_standing` / `statement_review_reading` 都 signed；`claimed=True`、`pending=False`、`streak=3/3` |
| b | 同上，按 `allow_pending=False` 问 `kind_following_grade` | `state=upgraded`、`kind=theorem`（17:49 那次降档的反面） |
| c | 同上，物理位置 | 顶层 `verifications/<号>.jsonl` 仍是 1 行旧版；pending 那一叠仍是 3 行 —— 接线不是搬家 |
| d | 反真空：把 `_claimed_pending_evidence` 打桩成空 | 回到 `stale`/`unsigned`（a 的绿来自那一路） |
| e | pending 盖的是旧正文 | 不许落成凭据（`ok=False`、state 是 `stale`，不是 signed） |
| f | 未认领的 pending（行上没有号） | 不算（`claimed=False`、`ok=False`）—— 认领只解除"来路"那一层，旧射程不变 |
| g | 在册台账有一行盖住现行正文且判 fault | 正本优先（`rejected`、`claimed=False`），pending 不盖过它 |
| h | 三态：现行正文的 pending 行读不出来（坏行） | `checked=False` / `state=unreadable`（不是 `unsigned`） |
| i | 三态边界：坏行 + 已认领的那一签还在 | 仍 signed（坏行只在"答案由它给"时承重） |

只在 `tmp_path` 下造工作区；真机只读复算在 `temp/promote/`。
"""
from __future__ import annotations

import pathlib
import sys

import pytest

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow import evidencebits as EB          # noqa: E402
from agentflow import verifications as VR        # noqa: E402
from agentflow import vsigns as VS               # noqa: E402

from test_the_first_sign_before_registration_still_lifts_the_kind import (  # noqa: E402
    FULL, LABEL, MANUSCRIPT_ID, PROOF, _b, _manuscript, _pending_rows, _put,
    _row, _store,
)

#: 在册台账里那一行签的是更早的一版正文（真机 a6a5b733… / c013168b… 那一档）。
OLD_PROOF = "旧版证明：取 δ=ε，逐点验证 |x-y|<δ ⇒ |f(x)-f(y)|<ε（这一版已被改写）。"
#: 判据 e 用：现行正文是 PROOF，而 pending 只盖住这一份旧正文。
STALE_PROOF = "另一版证明：取 δ=2ε，逐点验证（这一版不是现行正文）。"

CLEAN = {"checked": True, "axis": "clean", "decision": "没问题", "reason": "夹具：秘书判 clean"}
FAULT = {"checked": True, "axis": "fault", "decision": "有毛病", "reason": "夹具：秘书判有毛病"}
REL = f"manuscripts/F/f-proof-{MANUSCRIPT_ID}.md"


# ------------------------------------------------------------------ 夹具


def _three_votes(st: object, *, proof_text: str = PROOF, rel: str = REL,
                 call: str = "c1") -> list[dict]:
    """V 的一趟送审 = `SIGN_STREAK_NEED` 转「成立」（真写口，带 review_call / pass）。"""
    need = int(VR.SIGN_STREAK_NEED)
    return [VR.record_pending_sign(
        str(getattr(st, "root")), proof_text=proof_text, object_path=rel,
        object_sha256="a" * 64,
        verdict={"verdict": "成立", "findings": []},
        verifier="agent-V", secretary_judge=CLEAN,
        review_call=call, review_pass=i,
        at=f"2026-11-29T17:19:5{i}+08:00", manuscript="", legacy_inline=True) for i in range(1, need + 1)]


def _old_registered_row(st: object, sid: str, *, proof_text: str = OLD_PROOF,
                        judge: dict | None = CLEAN) -> dict:
    """在册那一支落的台账行（V 审的是旧版正文）—— 真机 `v-000001…4` 那一档。"""
    return VR.record_verification(
        str(getattr(st, "root")), statement_id=sid, proof_text=proof_text,
        verdict={"verdict": "有毛病" if judge is FAULT else "成立", "findings": []},
        verifier="agent-V", manuscript=REL, secretary_judge=judge)


def _register(st: object, rel: str, *, proof_text: str = PROOF) -> str:
    filed = _b(st).register_statement(
        statement_full=FULL, statement_text=LABEL, label=LABEL,
        origin="own_result", derived_from=["999999"], kind="conjecture",
        doc_id="000000", line_range={"start": 1}, quote_verified=False,
        quote_reason="own_result：我方推导，没有第二份文本可比对",
        proof_text=proof_text, proof_manuscript=rel)
    assert filed.get("ok") is True, filed
    return str(filed.get("stmt_id") or "")


def _shape(tmp_path: pathlib.Path) -> tuple[object, str, dict]:
    """真机同形：先签（未在册、3/3）→ 登记（认领）→ 在册台账只落旧版的签。"""
    st = _store(tmp_path)
    rel, text = _manuscript()
    _put(st, rel, text)
    _three_votes(st)                       # 命题还没在册时 V 审的那一签（3 转「成立」）
    sid = _register(st, rel)               # 登记成功 ⇒ 认领回写 statement_id
    assert not (pathlib.Path(st.root) / "verifications" / f"{sid}.jsonl").is_file(), (
        "夹具前提：登记本身不写在册台账（V 才写）；此刻现行正文的签只在 pending")
    _old_registered_row(st, sid)           # 在册台账里只有旧版那一行的签
    return st, sid, _row(st, sid)


def _pending_file(st: object, *, proof_text: str = PROOF) -> pathlib.Path:
    path = pathlib.Path(getattr(st, "root")) / "verifications" / "pending" / (
        f"{VR.text_sha(proof_text)}.jsonl")
    assert path.is_file(), path
    return path


def _strip_claim(st: object, *, proof_text: str = PROOF) -> None:
    """把认领撤掉（行上不再有号）：造"未认领"那一档。"""
    import json

    path = _pending_file(st, proof_text=proof_text)
    lines = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        one = json.loads(line)
        one["statement_id"] = ""
        one["stmt_id"] = ""
        one.pop("claimed_at", None)
        lines.append(json.dumps(one, ensure_ascii=False))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _corrupt(st: object, *, proof_text: str = PROOF) -> None:
    """在同一叠 pending 台账里追加一行读不出来的行（三态夹具）。"""
    _pending_file(st, proof_text=proof_text).open("a", encoding="utf-8").write('{"坏的\n')


# ------------------------------------------------------------------ a 正控


def test_a_the_claimed_pending_review_is_the_register_credential(tmp_path):
    """a：在册台账只有旧版行时，已认领的现行正文 3/3 ⇒ 凭据算在册。"""
    st, sid, row = _shape(tmp_path)
    assert str(row.get("proof_text") or "") == PROOF, row
    # 写侧那张表：bits 说 #p1 签过（登记那一刻按 pending 认的）。
    assert EB.reviewed_by_proof(row) == {1: True}, row.get("bits")

    gap = VR.proof_review_gap(st.root, row)
    assert gap["checked"] is True, gap
    assert gap["ok"] is True, gap
    assert gap["state"] == "signed", gap
    assert gap["claimed"] is True and gap["pending"] is False, gap
    assert gap["streak"] >= int(VR.SIGN_STREAK_NEED), gap
    assert gap["streak_ok"] is True, gap
    assert str(gap["verification_id"]).startswith(VR.PENDING_PREFIX), gap
    assert f"/{VR.PENDING_DIR_NAME}/" in str(gap["ledger"]), gap

    standing = VR.review_standing(st.root, statement_id=sid, proof_text=PROOF, proof_no=1)
    assert standing["state"] == "signed", standing
    assert standing["streak"] == int(VR.SIGN_STREAK_NEED), standing
    assert str(standing["verification_id"]).startswith(VR.PENDING_PREFIX), standing
    assert standing.get("review_source") == "ledger+claimed_pending", standing

    reading = VR.statement_review_reading(st.root, row)
    assert reading["reviewed"] is True, reading
    assert reading["state"] == "signed", reading


# ------------------------------------------------------------------ b 升档那一格


def test_b_allow_pending_false_sees_the_claimed_sign(tmp_path):
    """b：`allow_pending=False`（B 的登记 / 收录路）也认它 —— 17:49 那次降档的反面。"""
    st, sid, row = _shape(tmp_path)
    base = EB.kind_following_grade(row, root=st.root, allow_pending=False)
    assert base["state"] != "held", base           # 凭据这一格不再把它按住
    probe = dict(row)
    probe["kind"] = "conjecture"                   # 升档只从 conjecture 起判
    got = EB.kind_following_grade(probe, root=st.root, allow_pending=False)
    assert got["state"] == "upgraded", got
    assert got["kind"] == "theorem", got
    assert f"/{VR.PENDING_DIR_NAME}/" in str(got.get("basis") or ""), got


# ------------------------------------------------------------------ c 接线不是搬家


def test_c_the_physical_layout_is_unchanged(tmp_path):
    """c：顶层台账仍是 1 行旧版；pending 仍是 3 行；`claimed_pending` 读得出来。"""
    st, sid, row = _shape(tmp_path)
    ledger = pathlib.Path(st.root) / "verifications" / f"{sid}.jsonl"
    rows, problems = VR.JF.read_jsonl(ledger)
    assert problems == [] and len(rows) == 1, (problems, rows)
    assert str(rows[0].get("proof_sha256")) == VR.text_sha(OLD_PROOF), rows
    assert len(_pending_rows(st)) == int(VR.SIGN_STREAK_NEED), _pending_rows(st)

    merged, bad = VR.list_verifications(st.root, statement_id=sid, limit=None)
    assert bad == [], bad
    assert len(merged) == 1 + int(VR.SIGN_STREAK_NEED), merged
    assert sum(1 for r in merged
               if str(r.get("verification_id") or "").startswith(VR.PENDING_PREFIX)
               ) == int(VR.SIGN_STREAK_NEED), merged
    lr = VR.ledger_reading(st.root, store=st)
    assert int(lr.get("claimed_pending") or 0) == int(VR.SIGN_STREAK_NEED), lr


# ------------------------------------------------------------------ d 反真空


def test_d_without_the_claim_merge_the_old_reading_comes_back(tmp_path, monkeypatch):
    """d：把"已认领的 pending 算在册"这一路摘掉 ⇒ 回到改前的 stale / unsigned。"""
    st, sid, row = _shape(tmp_path)
    assert VR.proof_review_gap(st.root, row)["ok"] is True

    monkeypatch.setattr(VR, "_claimed_pending_evidence",
                        lambda *a, **k: {"rows": [], "passes": [], "ledger": "",
                                         "problems": []})
    gap = VR.proof_review_gap(st.root, row)
    assert gap["ok"] is False, gap
    assert gap["state"] in ("stale", "unsigned"), gap
    standing = VR.review_standing(st.root, statement_id=sid, proof_text=PROOF, proof_no=1)
    assert standing["state"] == "stale", standing


# ------------------------------------------------------------------ e 旧正文


def test_e_a_pending_sign_of_an_old_text_does_not_become_the_credential(tmp_path):
    """e：pending 盖的是旧正文、行上现行正文是另一份 ⇒ 不许落成凭据（stale）。"""
    st, sid, row = _shape(tmp_path)
    # 行上的正文换了一版（改稿），pending 那一叠仍盖着 PROOF / OLD_PROOF。
    newer = dict(row)
    newer["proof_text"] = STALE_PROOF
    gap = VR.proof_review_gap(st.root, newer)
    assert gap["checked"] is True, gap
    assert gap["ok"] is False, gap
    assert gap["state"] == "stale", gap
    assert gap["claimed"] is False and gap["pending"] is False, gap
    assert "待复核" in str(gap.get("why") or "") or "stale" in str(gap.get("why") or ""), gap


# ------------------------------------------------------------------ f 未认领


def test_f_an_unclaimed_pending_sign_is_not_the_register_credential(tmp_path):
    """f：行上没有号 ⇒ 不算（认领只解除"来路"那一层，旧射程不变）。"""
    st, sid, row = _shape(tmp_path)
    _strip_claim(st)
    gap = VR.proof_review_gap(st.root, row)
    assert gap["ok"] is False, gap
    assert gap["claimed"] is False, gap
    assert gap["state"] in ("stale", "unsigned"), gap


# ------------------------------------------------------------------ g 正本优先


def test_g_the_register_ledger_wins_over_pending(tmp_path):
    """g：在册台账有一行盖住现行正文且判 fault ⇒ rejected（pending 不盖过正本）。"""
    st, sid, row = _shape(tmp_path)
    _old_registered_row(st, sid, proof_text=PROOF, judge=FAULT)
    gap = VR.proof_review_gap(st.root, row)
    assert gap["ok"] is False, gap
    assert gap["state"] == "rejected", gap
    assert gap["claimed"] is False and gap["pending"] is False, gap
    standing = VR.review_standing(st.root, statement_id=sid, proof_text=PROOF, proof_no=1)
    assert standing["state"] == "rejected", standing
    assert str(standing["verification_id"]).startswith("v-"), standing


# ------------------------------------------------------------------ h 三态


def test_h_unreadable_pending_layer_is_unknown_not_unreviewed(tmp_path):
    """h：认领撤掉 ⇒ 答案由 pending 的"没有"给；而那一叠有坏行 ⇒ 没查成。"""
    st, sid, row = _shape(tmp_path)
    _strip_claim(st)
    _corrupt(st)
    gap = VR.proof_review_gap(st.root, row)
    assert gap["ok"] is False, gap
    assert gap["checked"] is False, gap
    assert gap["state"] == "unreadable", gap
    assert gap["problems"], gap
    assert "没查成" in str(gap.get("why") or "") or "读不出来" in str(gap.get("why") or ""), gap
    standing = VR.review_standing(st.root, statement_id=sid, proof_text=PROOF, proof_no=1)
    assert standing["checked"] is False, standing
    assert standing["state"] == "unreadable", standing


# ------------------------------------------------------------------ i 坏行不连坐


def test_i_corruption_does_not_poison_a_sign_that_is_already_there(tmp_path):
    """i：已认领的那一签还在 ⇒ 另一行坏行不该把整格连坐成 unknown。"""
    st, sid, row = _shape(tmp_path)
    _corrupt(st)
    gap = VR.proof_review_gap(st.root, row)
    assert gap["ok"] is True, gap
    assert gap["state"] == "signed", gap
