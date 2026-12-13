# -*- coding: utf-8 -*-
"""判据：V 的两条签路（散文 / 穷举）走同一个写口，而那个写口的载体格是必填的。

## 病根（2026-12-13，真机 `projects/my-research-4`，只读取证）

`agent_v/core.py` 的散文签那一支（未在册、逐转判词）写 `verifications/pending/<正文
sha>.jsonl` 时没有传 `manuscript=rel`；同文件穷举那一支（`_finish_unregistered_
exhaustion`）2026-12-09 起就传了。写口对这一格没有要求（缺省空串）⇒ 盘上落了一行
`verdict=成立 ∧ manuscript=""`。下游 B 的 intake 闸
（`secretary_evidence.proof_text_manuscript_sign_gate`）只把 `manuscript` 非空的行
收进 `covers` ⇒ 同一份签，认签那一侧算数、intake 那一侧不算数，B 收到
`proof_text_needs_a_manuscript_sign`。盘上读数：`manuscript_kind=proof` 且
`verdict=成立` 的空载体行 27 行，另 32 行缺 `manuscript_kind` 的旧行，合计 59 行；
那 12 条「签了没收」里有 10 条出自这里。

## 判据（每条两向）

| # | 造什么 | 期望 |
|---|---|---|
| a | V 未在册散文签（真入口 `verify_proof(proof_manuscript=REL)`，三转） | 三行 pending，每行 `manuscript == REL` |
| a2 | a 的签被 B 认领给一条在册命题之后，B 的 intake 闸 | `ok=True`、`refused=""`、`covering` 指向那三行 —— 「签了能收」 |
| b | 写口本身：不传 `manuscript` | 受控拒（`VerificationError` 带 `manuscript_carrier_required`），盘上零行 |
| b2 | 「成立」+ `manuscript=""` 且没有 `legacy_inline` | 同样受控拒（不许显式留空冒充"载体就是没有"） |
| b3 | 同上但显式 `legacy_inline=True`（历史形态） | 照旧落一行、`manuscript=""` —— 存量夹具仍造得出来，但必须说出来 |
| c | AST：`_finish_unregistered`（散文）与 `_finish_unregistered_exhaustion`（穷举）里的每一处 `record_pending_sign` | 都传 `manuscript=`；两处走的是同一个函数名 |
| c2 | 反真空：把同一段扫描器喂给"没传 manuscript"的样例源码 | 判红（扫描器不是恒真） |
| d | 反真空：把散文支的 `manuscript` 摘掉（模拟改前的调用） | a 红：签照旧落三行，而 `manuscript` 是空串、B 的 intake 闸拒收 |

零模型调用（三转用预置回复的缝）；不读写 `projects/`。
"""
from __future__ import annotations

import ast
import json
import pathlib

import pytest

from agentflow import conductor as CND
from agentflow import secretary as SEC
from agentflow import secretary_evidence as SE
from agentflow import verifications as VR
from agentflow import vsigns as VS
from agentflow.agent_v import AgentV
from agentflow.store import Store

from conftest import seed_statement_row
from test_unregistered_sign_is_the_main_path import (
    CLEAN_REPLY, FULL, MANUSCRIPT, PROOF, REL, _ReviewSeam, _clean_secretary, _pending_ref,
    _put, _ws)

CORE_SRC = (pathlib.Path(__file__).resolve().parents[1]
            / "src" / "agentflow" / "agent_v" / "core.py")


def _pending_rows(st: Store) -> list[dict]:
    base = pathlib.Path(st.root) / "verifications" / "pending"
    if not base.is_dir():
        return []
    return [json.loads(ln) for p in sorted(base.glob("*.jsonl"))
            for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()]


def _prose_sign(st: Store) -> dict:
    """V 的未在册散文签（真入口：没有 `statements` 行 ⇒ 走散文那一支）。"""
    v = AgentV(st, workspace_root=st.root, llm=_ReviewSeam([CLEAN_REPLY]),
               secretary=_clean_secretary(st))
    with CND.calling_as("t-v-000001", "V", parent_task_id="t-f-000001", parent_role="F"):
        return v.verify_proof(proof_manuscript=REL)


def _claim_and_gate(st: Store, rows: list[dict], sid: str) -> dict:
    """B 收录那一步的两半：把 pending 签认领给这一行，再问 intake 闸收不收。"""
    claim = {"ledger": _pending_ref(rows[-1]),
             "verification_id": rows[-1]["verification_id"],
             "proof_sha256": rows[-1]["proof_sha256"]}
    bound = VS.bind_pending_claim(st.root, claim=claim, statement_id=sid)
    assert bound.get("bound") is True, bound
    return SE.proof_text_manuscript_sign_gate(
        st, proof_text=PROOF, statement_id=sid, proof_no=1, manuscript_path=REL)


# ============================================================ a / a2 正控
def test_a_the_prose_sign_lands_a_carrier_on_every_row(tmp_path):
    """a：散文签的三行都带 `manuscript`；认领之后 B 的 intake 闸收得下这一签。

    ## 这条量的是什么

    改前：散文支不传 `manuscript` ⇒ 三行 `manuscript=""` ⇒ a 的断言在第一行就红。
    改后：三行都是 `manuscripts/F/f-proof-000000.md`。

    ## 为什么正控要一直走到 B 的 intake 闸

    「载体格非空」本身只是个字符串；要证明它有用，得让下游那个只认这一格的读者
    真的收下这一签。闸拒的那一端（反真空 d）用同一段夹具，只把写口收到的载体摘掉。
    """
    st = _ws(tmp_path)
    _put(st, REL, MANUSCRIPT)
    got = _prose_sign(st)
    assert got.get("kind") == "proof_unregistered_signed", got
    rows = _pending_rows(st)
    assert len(rows) == int(VR.SIGN_STREAK_NEED), rows
    for row in rows:
        assert row.get("manuscript") == REL, row

    # a2：B 收录那一步 —— 认领 + intake 闸。命题行先铺一条没有正文的（收录前那一态）。
    sid = str(seed_statement_row(st, proof_text="", statement_full=FULL,
                                 statement_text=FULL, kind="theorem",
                                 label="uniform-continuity", origin="own_result",
                                 evidence_kind="heuristic", bits={})["stmt_id"])
    gate = _claim_and_gate(st, rows, sid)
    assert gate.get("ok") is True, gate
    assert str(gate.get("refused") or "") == "", gate
    assert [c["manuscript"] for c in gate.get("covering") or []] == [REL] * len(rows), gate
    assert str(gate.get("sha256") or "") == str(rows[0]["proof_sha256"]), gate


# ============================================================ b 写口必填
def _one_row(st: Store, **kw) -> dict:
    return VR.record_pending_sign(
        st.root, proof_text=PROOF, verdict={"verdict": "成立", "findings": []},
        object_path=REL,
        secretary_judge={"checked": True, "axis": "clean", "decision": "没问题",
                         "reason": "夹具：秘书判 clean"}, **kw)


def test_b_the_write_port_refuses_a_missing_carrier(tmp_path):
    """b：不传 `manuscript` ⇒ 受控拒（带 `manuscript_carrier_required`），盘上零行。"""
    st = _ws(tmp_path)
    with pytest.raises(VR.VerificationError) as excinfo:
        _one_row(st)
    assert "manuscript_carrier_required" in str(excinfo.value), excinfo.value
    assert "legacy_inline" in str(excinfo.value), excinfo.value
    assert _pending_rows(st) == [], "受控拒之后盘上仍有 pending 行"


def test_b2_an_explicitly_empty_carrier_on_a_sign_is_refused(tmp_path):
    """b2：`verdict=成立` + `manuscript=""`（不是漏参数，是显式留空）⇒ 同样受控拒。"""
    st = _ws(tmp_path)
    with pytest.raises(VR.VerificationError) as excinfo:
        _one_row(st, manuscript="")
    assert "manuscript_carrier_required" in str(excinfo.value), excinfo.value
    assert _pending_rows(st) == [], "受控拒之后盘上仍有 pending 行"


def test_b3_the_legacy_inline_shape_is_explicit_and_still_writable(tmp_path):
    """b3 反真空：显式 `legacy_inline=True` ⇒ 历史形态仍造得出来（不是把写口关死）。

    存量里那些没有载体的旧行必须还能被夹具/迁移工具重放，否则"读历史行"的判据
    就没法造现场。这一格钉的是：默认拒、显式许 —— 二态分得开。
    """
    st = _ws(tmp_path)
    row = _one_row(st, manuscript="", legacy_inline=True)
    assert str(row.get("manuscript") or "") == "", row
    assert len(_pending_rows(st)) == 1, _pending_rows(st)


# ============================================================ c 同一个写口
def _record_calls(node: ast.AST) -> list[ast.Call]:
    out = []
    for one in ast.walk(node):
        if not isinstance(one, ast.Call):
            continue
        f = one.func
        if (getattr(f, "attr", None) or getattr(f, "id", None)) == "record_pending_sign":
            out.append(one)
    return out


def _carrier_holes(src: str) -> list[str]:
    """这份源码里没传 `manuscript=` 的 `record_pending_sign` 调用点（空列表 = 干净）。

    扫整份 `agent_v/core.py`：签的写口在文件里就这四处的调用（散文支的正判 / 负判、
    穷举支的正判 / 负判），按函数名点名会漏掉搬家之后的那一处（改前我这一个扫描器
    只点了 `_finish_unregistered*`，而散文签那一支住在 `_review_unregistered_prose` 里）。
    """
    tree = ast.parse(src)
    holes: list[str] = []
    for call in _record_calls(tree):
        if "manuscript" not in {k.arg for k in call.keywords if k.arg}:
            holes.append(f"line {call.lineno}")
    return holes


def test_c_both_sign_paths_pass_the_carrier_and_share_one_port():
    """c：`agent_v/core.py` 里每一处写口都传载体，且写的是同一个函数名。"""
    src = CORE_SRC.read_text(encoding="utf-8")
    assert _carrier_holes(src) == [], _carrier_holes(src)
    calls = _record_calls(ast.parse(src))
    assert len(calls) >= 4, [c.lineno for c in calls]
    names = {(getattr(c.func, "attr", None) or getattr(c.func, "id", None))
             for c in calls}
    assert names == {"record_pending_sign"}, names


def test_c2_the_carrier_scan_is_not_vacuous():
    """c2 反真空：喂一段"没传 manuscript"的样例 ⇒ 扫描器判红。"""
    sample = (
        "def _review_unregistered_prose(x):\n"
        "    return VR.record_pending_sign(x, proof_text='p', verdict={})\n"
        "def _finish_unregistered_exhaustion(x):\n"
        "    return VR.record_pending_sign(x, proof_text='p', verdict={}, manuscript='m')\n")
    assert _carrier_holes(sample) == ["line 2"], _carrier_holes(sample)


# ============================================================ d 反真空
def test_d_without_the_carrier_kwarg_the_positive_control_goes_red(tmp_path, monkeypatch):
    """d 反真空：把写口收到的 `manuscript` 摘掉（= 改前散文支的调用形态）⇒ a 红。

    摘法不是"打桩判据"，而是把写口收到的实参按改前的形状重放：丢掉 `manuscript`、
    显式声明 `legacy_inline`（否则写口会受控拒、签根本落不下来 —— 那是另一档红）。
    这样落下来的三行与改前盘上的 59 行同形：`manuscript=""`。
    """
    st = _ws(tmp_path)
    _put(st, REL, MANUSCRIPT)
    original = VR.record_pending_sign

    def _as_before(root, **kw):
        #: 改前那一支的净效果：载体格落成空串（不是"漏传"）—— 写口现在两种都拒，
        #: 所以这里按最接近盘上那 59 行的形态重放：显式空串 + 显式声明历史形态。
        kw.pop("manuscript", None)
        kw["manuscript"] = ""
        kw["legacy_inline"] = True
        return original(root, **kw)

    monkeypatch.setattr(VR, "record_pending_sign", _as_before)
    got = _prose_sign(st)
    assert got.get("kind") == "proof_unregistered_signed", got
    rows = _pending_rows(st)
    assert len(rows) == int(VR.SIGN_STREAK_NEED), rows
    assert [r.get("manuscript") for r in rows] == [""] * len(rows), rows

    # a2 那一端同时红：B 的 intake 闸拒收这一签（原话点名"内联签没有载体"）。
    sid = str(seed_statement_row(st, proof_text="", statement_full=FULL,
                                 statement_text=FULL, kind="theorem",
                                 label="uniform-continuity", origin="own_result",
                                 evidence_kind="heuristic", bits={})["stmt_id"])
    gate = _claim_and_gate(st, rows, sid)
    assert gate.get("ok") is False, gate
    assert gate.get("refused") == SE.PROOF_TEXT_NEEDS_MANUSCRIPT_SIGN, gate


pytestmark = pytest.mark.usefixtures("manuscript_path_form")
