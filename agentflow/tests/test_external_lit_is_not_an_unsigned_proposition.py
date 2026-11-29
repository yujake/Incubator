# -*- coding: utf-8 -*-
"""VREADFIX：文献引来的定理不是「我方待签命题」（真机 `lp-ball-15` 的 C6）。

## 现场（只读取证，2026-11-22）

`projects/lp-ball-15/data/attack_plans.json` 有两条 `history` 带 `statement_id`：
plan 000000 第 6 轮 ⇒ `000125`、plan 000001 第 8 轮 ⇒ `000127`（后者 16:47:10 才写进
计划，晚于 16:44:02 那次收工读数 ⇒ 那一次的 `total=1`）。这两条在
`data/statements.json` 里都是：

| 字段 | 值 |
|---|---|
| `origin` | `external_lit` |
| `kind` | `theorem` |
| `source_lit_id` | `000005` |
| `quote_verified` / `quote_mode` / `quote_span` | `true` / `verbatim` / `p2:norm[…]` |
| `bits.reviewed` / `bits.evidence.reviewed_by` | `false` / `{"evidence": "lit:000005"}` |
| `bits.grade` | `conjecture`（引文行按设计最多到猜想，见 `evidencebits.bits_of`） |

改前 `verifications.unverified_statement_refs` 只按号查签、不分来源 ⇒ 两条都被
算成"F 交了论证、没人签" ⇒ 收工读数 C6 = `plan_progress_rows`、`got=3`、
`state=unknown`、`missing=["000125"]`（逐字见
`sessions/2026-11-21b.jsonl:2829` 那一笔的 `verifications_backlog`）。

## 判据

| # | 造什么 | 期望 |
|---|---|---|
| a | `external_lit` 定理进 `history`、盘上没有任何签 | 不进 `missing` / `needs_signature_total=0`；三格读数指向引文凭据（改前红） |
| b | 真未签的 `own_result` 命题进 `history` | 仍在 `missing`（正控：分流没把该抓的漏掉） |
| c | 反真空：把 `_needs_signature` 打桩成恒 `True`（= 改前口径） | a 当场红；恒 `False` ⇒ b 当场红 |
| d | 收工门那一格（`plan_progress_rows`） | 文献定理不让它 `unknown`；换成未签 `own_result` ⇒ `unknown` |

零模型调用；夹具行走 `conftest.seed_statement_row`（与真机历史行同形：`bits={}`）。
"""
from __future__ import annotations

import pathlib
import sys

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

import conftest  # noqa: E402
from agentflow import v_unverified as VU  # noqa: E402
from agentflow import verifications as VR  # noqa: E402

#: 文献那一行的命题正文（只作形状；判据不读数学）。
FULL = "设 Q_n 是标准立方体，则 n=2,3 时临界中心截面恰为对角截面。"
#: 文献原句（真机 lp-ball-15 的 `000125.proof_text` 形状）。
PROOF = "Theorem 2. For n = 2, 3, critical central hyperplane sections of Qn are diagonal."
#: 我方命题的逐步论证。
OWN_PROOF = "1. 取对角方向（前提）。\n2. 由对称性得截面为正方形。\n3. 故面积最大。"
#: 引文命中区间（`quote_state` 要它才落在"逐字"那一档）。
SPAN = "p2:norm[3188:3290]"


def _external_lit(store, *, stmt_id: str = "") -> dict:
    """一条文献引来的定理（真机 `000125` 的形状：`bits={}` + 逐字引文 + 文献代号）。"""
    return conftest.seed_statement_row(
        store, statement_full=FULL, kind="theorem", origin="external_lit",
        proof_text=PROOF, stmt_id=stmt_id, source_lit_id="000005",
        quote_verified=True, quote_mode="verbatim", quote_span=SPAN,
        quote_reason=f"逐字引文；命中区间 {SPAN}")


def _own_result(store, *, stmt_id: str = "") -> dict:
    """一条我方提出的命题（`bits={}`、没有台账 ⇒ 真未签）。"""
    return conftest.seed_statement_row(
        store, statement_full=FULL, kind="theorem", origin="own_result",
        proof_text=OWN_PROOF, stmt_id=stmt_id)


def _plans(*statement_ids: str) -> list[dict]:
    """把命题号写进一份计划第 6 轮的 `history`（真机形态：F 交了论证）。"""
    return [{"plan_id": "000000",
             "history": [{"round": 6, "statement_id": sid} for sid in statement_ids]}]


def _read(store, *statement_ids: str) -> dict:
    got = VR.unverified_statement_refs(store.root, _plans(*statement_ids))
    assert got.get("checked") is True, got.get("problems")
    return got


# ============================================================ a 文献定理不进未签计数


def test_a_a_literature_theorem_is_not_an_unsigned_proposition(store) -> None:
    """a（改前红）：`external_lit` + 盘上没有任何签 ⇒ 不算未签、不进 `missing`。"""
    sid = str(_external_lit(store)["stmt_id"])
    got = _read(store, sid)

    assert got["total"] == 1, got["refs"]
    assert got["needs_signature_total"] == 0, got["refs"]
    assert got["missing"] == [], (
        "文献引来的定理被算成『我方待签命题』⇒ 收工门「攻」那一格会掉 unknown："
        f"{got['refs']}")
    one = got["refs"][0]
    assert one["needs_sign"] is False and one["origin"] == "external_lit", one
    # 三格读数必须指回盘上的凭据，而不是只说一句"不用签"。
    scope = dict(one["scope"])
    assert scope["credential"] == "citation", scope
    assert scope["reviewed_source"] == "citation", scope
    assert scope["source_lit_id"] == "000005", scope
    assert scope["quote_state"] == "verbatim", scope
    # 引文行按设计最多读到「猜想」：这是口径读数，不是"缺签"的理由。
    assert scope["grade"] == "conjecture", scope
    assert "不是「我方待签命题」" in one["why"], one["why"]
    assert [e["statement_id"] for e in got["excluded"]] == [sid], got["excluded"]
    assert got["statements"]["checked"] is True, got["statements"]


# ============================================================ b 正控：真未签仍被抓


def test_b_a_real_unsigned_own_result_is_still_caught(store) -> None:
    """b（正控）：`own_result` + 没有签 ⇒ 仍在 `missing`（分流不许把该抓的漏掉）。"""
    own = str(_own_result(store)["stmt_id"])
    lit = str(_external_lit(store)["stmt_id"])
    got = _read(store, own, lit)

    assert got["total"] == 2 and got["needs_signature_total"] == 1, got["refs"]
    assert [m["statement_id"] for m in got["missing"]] == [own], got["missing"]
    by_id = {r["statement_id"]: r for r in got["refs"]}
    assert by_id[own]["needs_sign"] is True and by_id[own]["origin"] == "own_result", by_id[own]
    assert by_id[lit]["needs_sign"] is False, by_id[lit]
    assert [e["statement_id"] for e in got["excluded"]] == [lit], got["excluded"]


# ============================================================ c 反真空：打桩判据必红


def test_c_stubbing_the_origin_criterion_reopens_the_false_positive(store, monkeypatch) -> None:
    """c（反真空）：`_needs_signature` 恒 `True`（= 改前"只按号查签"）⇒ a 的结论回红。

    这条钉的是"绿的是 origin 那条判据"：把它拿掉，同一个工作区必须变回"文献定理
    被算成未签"。反向打桩（恒 `False`）钉另一半：b 的正控也会失效 —— 判据不是恒绿。
    """
    sid = str(_external_lit(store)["stmt_id"])

    monkeypatch.setattr(VU, "_needs_signature", lambda row: True)
    red = _read(store, sid)
    assert [m["statement_id"] for m in red["missing"]] == [sid], red["refs"]
    assert red["needs_signature_total"] == 1, red["refs"]

    own = str(_own_result(store)["stmt_id"])
    monkeypatch.setattr(VU, "_needs_signature", lambda row: False)
    silent = _read(store, own)
    assert silent["missing"] == [] and silent["needs_signature_total"] == 0, silent["refs"]


# ============================================================ e 三态：判不了仍是 unknown


def test_e_an_unreadable_origin_stays_unknown(store) -> None:
    """e（三态纪律）：来源判不了 ⇒ 按我方命题处理（仍是 missing），绝不折成 pass。

    两档都要红：
    - `statements` 表读不出来（坏 JSON）⇒ `origin_checked=False`、这一号仍 missing；
    - 表读得出、但这一号不在表里 ⇒ 同样按我方命题处理（这一号查不到，不是"不欠签"）。
    """
    sid = str(_external_lit(store)["stmt_id"])
    path = store.root / "data" / "statements.json"
    good = path.read_text(encoding="utf-8")
    path.write_text("{ 坏掉的 JSON", encoding="utf-8")
    try:
        got = _read(store, sid)
        assert got["statements"]["checked"] is False, got["statements"]
        assert [m["statement_id"] for m in got["missing"]] == [sid], got["refs"]
        one = got["refs"][0]
        assert one["needs_sign"] is True and one["origin"] == "", one
        assert one["origin_checked"] is False, one
    finally:
        path.write_text(good, encoding="utf-8")

    # 表可读、这一号不在表里：同样 fail-closed。
    unknown_id = "000999"          # 合法编号形态、`statements` 里没有这一号
    missing_row = _read(store, unknown_id)
    assert missing_row["statements"]["checked"] is True, missing_row["statements"]
    assert [m["statement_id"] for m in missing_row["missing"]] == [unknown_id], \
        missing_row["refs"]
    assert missing_row["refs"][0]["scope"]["why"], missing_row["refs"][0]
    # 反真空：`excluded` 不许把"判不了"收进去（它只收读到的 external_lit）。
    assert missing_row["excluded"] == [], missing_row["excluded"]


# ============================================================ d 收工门那一格

def test_d_the_attack_cell_is_not_unknown_because_of_a_literature_theorem(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """d：真收工门的 C6/R6（`plan_progress_rows`）——文献定理不让它 `unknown`。

    复用 `test_closing_gate._research_ready` 的"八环节本来就全过"底座（那里已有一条
    我方命题 `0000`），只改计划的 `statement_id` 这一个字段：
    - 指向文献定理 ⇒ `computed`、`ok=True`、`verifications_backlog.missing=[]`；
    - 指向真未签的 `own_result` ⇒ `unknown`、`missing=["0000"]`（正控）；
    - 把 `_needs_signature` 打桩成恒 `True` ⇒ 文献定理那一侧又掉 `unknown`（反真空）。
    """
    from test_closing_gate import _acc_row, _gate, _research_ready, _seal

    st, report, ws = _research_ready(tmp_path)
    lit = str(_external_lit(st)["stmt_id"])

    def _name(sid: str) -> None:
        plan = dict(st.rows("attack_plans")[0])
        plan["history"] = [dict(h) for h in plan["history"]]
        plan["history"][0]["statement_id"] = sid
        with st.tx("attack_plans", actor="test", note="vreadfix:statement_id") as tx:
            tx.upsert("attack_plans", plan)
        _seal(ws, st)

    _name(lit)
    green = _gate(st, report)
    row = _acc_row(green, "R6")
    assert row["state"] == "computed" and row["ok"] is True, row
    assert row["detail"]["verifications_backlog"]["missing"] == [], row["detail"]
    assert row["detail"]["verifications_backlog"]["total"] == 1, row["detail"]

    # ---- 正控：换成一条真未签的我方命题 ⇒ 同一格必须回 unknown（分流没放宽）
    _name("0000")
    red = _gate(st, report)
    r6 = _acc_row(red, "R6")
    assert r6["state"] == "unknown" and r6["ok"] is False, r6
    assert r6["detail"]["verifications_backlog"]["missing"] == ["0000"], r6["detail"]

    # ---- 反真空：把 origin 判据打桩掉 ⇒ 文献定理那一侧也回 unknown
    _name(lit)
    monkeypatch.setattr(VU, "_needs_signature", lambda row: True)
    off = _gate(st, report)
    r6_off = _acc_row(off, "R6")
    assert r6_off["state"] == "unknown", r6_off
    assert r6_off["detail"]["verifications_backlog"]["missing"] == [lit], r6_off["detail"]


if __name__ == "__main__":          # pragma: no cover - 手工跑这一份时用
    raise SystemExit(__import__("pytest").main([__file__, "-q"]))
