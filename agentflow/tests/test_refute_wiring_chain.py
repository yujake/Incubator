# -*- coding: utf-8 -*-
"""修路判据：命题「判错」这一条链的声明面 / 教法 / 判据三处接线（2026-11-29 收口版）。

## 业主口径（逐字，唯一依据）

> 「refuted 类需要有证伪的证据，所以仍然需要证伪稿和证伪形态 V 签，不准封。」

"不准封"指终态行仍能挂证伪稿（那是证据；见 d 的 f 组与 `test_refute_by_sign_alignment.py`），
不是指表外入口可以留。于是本文件改前那批「`table.update` + 三选一证据 ⇒ 落 refuted」的
用例全部按裁定反过来钉：

- 表外入口（`table.update` / 任何经 `Secretary.amend_statement_meta` 的改写）一律受控拒，
  拒信点名三步正路（证伪论证稿 → 送 V 拿对那份论证的签 → `own.refute_by_sign`）；
- 唯一能落 `refuted` 的生产入口是 `refutation.refute_by_sign`（证伪通道）；
- `statementrefute.refute_statement` 收成内部实现（唯一生产调用方是证伪通道；调用图判据
  在 `tests/test_refuted_shortcut_is_closed.py` 的 d）。

| # | 它钉什么 | 反真空 |
|---|---|---|
| a | `table.update(patch={"status":"refuted"})` 受控拒 + 指路；声明面不再写"判错写 status=refuted"；行一个字节没动 | c 摘掉闸 ⇒ a 红 |
| b | 三选一三条证据路各自都推不动 `refuted`（构造 / 反例实验 / 判词），缺证据 / 多证据同样拒 | c |
| d | B 的渲染面读得到三步正路；F/D 各有指针 | 删掉锚点 ⇒ 红 |
| e | 命题层 fault 未改时，不许把另一份稿挂成同一 active 行的第二份证明 | 摘掉闸 ⇒ 第二份稿落地 |
| f | 命题退休 ⇒ 稿只读（转调既有 `retire_reading`） | — |

证据判据本体（三选一各自的受控码）仍由内部实现的单测钉着：
`tests/test_statement_retire_and_hard_to_prove.py::test_a1_* / test_a2_* / test_a3_*`。
"""
from __future__ import annotations

import json
import pathlib

import pytest

from conftest import seed_statement_row

from agentflow import conductor as CND
from agentflow import errorstate as ES
from agentflow import evidencebits as EB
from agentflow import manuscriptretire as MR
from agentflow import proofregistry as PR
from agentflow import secretary_statement as SS
from agentflow import secretary_statement_meta as SSM
from agentflow import statementrefute as SR
from agentflow.agent_b import AgentB
from agentflow.agent_prompts import system_prompt
from agentflow.llmseam import build_tool_face
from agentflow.store import Store
from agentflow.tools import ROLES, build_registry

FULL = "若 n 为正整数，则 n 是偶数。"
P1 = "第 1 步：假设命题成立。\n第 2 步：由假设推出结论。"
P2 = "第 1 步：换一条路线。\n第 2 步：推出同一个结论。"
REL = "manuscripts/B/b-proof-000001.md"

#: 拒信必须逐字读到的指路（模型读到的是 `ToolResult.error`）。
REFUSAL_ANCHORS: tuple[str, ...] = (
    "refuted",
    "证伪通道",
    "证伪论证稿",
    "证伪形态",
    "V 签",
    "own.refute_by_sign",
    "b-proof",
)

#: B 的渲染面必须逐字读到的正路（2026-11-29 对齐既有设计：证伪稿 + 证伪形态 V 签 +
#: 走证伪通道）。
B_PATH_ANCHORS: tuple[str, ...] = (
    "证伪论证稿",
    "证伪形态",
    "V 签",
    "走证伪通道",
    "own.refute_by_sign",
    "不许用",
    "跳过证伪稿与签",
    "哪一轮判词触发",
)


# ------------------------------------------------------------------ 夹具


def _ws(tmp_path: pathlib.Path, name: str = "ws") -> Store:
    ws = tmp_path / name
    ws.mkdir(parents=True)
    st = Store(ws)
    st.init()
    return st


def _registry(st: Store):
    reg = build_registry(store=st, workspace_root=st.root, roles=tuple(ROLES),
                         strict=True).registry
    reg.bound_role = "B"
    return reg


def _seed(st: Store, sid: str = "000001", *, full: str = FULL, proof: str = P1,
          **extra) -> dict:
    extra.setdefault("manuscript_id", "000001")
    extra.setdefault("manuscripts", {"1": REL})
    extra.setdefault("manuscript_family", "b-proof")
    extra.setdefault("proof_no", 1)
    return seed_statement_row(
        st, stmt_id=sid, kind="conjecture", label="探针命题",
        statement_full=full, proof_text=proof, origin="own_result",
        quote_verified=None, quote_reason="夹具：探针", **extra)


def _row(st: Store, sid: str = "000001") -> dict:
    return next(dict(r) for r in st.rows("statements")
                if str(r.get("stmt_id")) == str(sid))


def _write_verdict(st: Store, sid: str = "000001", *, vid: str = "v-000004",
                   proof: str = P1, scope: str = "statement",
                   step: int = 2) -> dict:
    path = pathlib.Path(str(st.root)) / "verifications" / f"{sid}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    row = {
        "at": "2026-01-01T00:00:00+08:00",
        "defect_step": step,
        "statement_id": sid,
        "stmt_id": sid,
        "verification_id": vid,
        "proof_no": 1,
        "proof_sha256": PR.proof_sha(proof),
        "verdict": "有毛病",
        "secretary_judge": {
            "axis": "fault", "checked": True, "decision": "",
            "defect_scope": scope, "fault_cause": "", "fault_kind": "math",
            "reason": "命题本身不成立（夹具）", "report_gap": "",
        },
    }
    path.write_text(json.dumps(row, ensure_ascii=False) + "\n", encoding="utf-8")
    return row


def _seed_experiment(st: Store, *, eid: str = "000001", label: str = "探针命题") -> dict:
    row = {
        "experiment_id": eid, "claim": FULL, "claim_key": label, "method": "numeric",
        "evidence_kind": "cross_check", "result": "refutes",
        "negation_kind": "disproved",
        "counterexample": {"kind": "counterexample", "n": 1},
        "code_path": "code/probe.py", "code_hash": "0" * 16,
        "observations": {}, "certificate": None, "search_bound": {},
        "exit_code": 0, "runtime_sec": 0.1,
        "created_at": "2026-01-01T00:00:00+08:00", "created_by": "test",
    }
    with st.tx("experiments", actor="test") as tx:
        tx.upsert("experiments", row)
    return row


def _call_update(reg, **kw):
    with CND.calling_as("t-wirefute", "B"):
        return reg.call("table.update", **kw)


def _refused(got) -> str:
    return str(got.error or "").split("：", 1)[0]


def _patch_props(spec) -> dict:
    #: 直接返回声明里那一份（不是副本）：反真空要能对它做 `delitem` 并让判据看见。
    return ((spec.params.get("properties") or {}).get("patch", {})
            .get("properties") or {})


def _declaration_gaps(spec) -> list[str]:
    """声明面与白名单的对称差（空列表 = 逐键对齐）。"""
    top = set(spec.params.get("properties") or {}) - {"table", "id", "patch"}
    declared = top | set(_patch_props(spec))
    allowed = set(SS.STATEMENT_META_PATCH_KEYS) | set(SS.STATEMENT_ABANDON_PATCH_KEYS) \
        | set(SS.STATEMENT_RETIRE_PATCH_KEYS)
    return sorted(declared ^ allowed)


def _bad_active_reuse(st: Store, sid: str = "000001") -> bool:
    """被禁的形状：这一行仍 active，却挂着第二份稿 / 第二份证明。"""
    row = _row(st, sid)
    per = row.get("manuscripts")
    proofs = row.get("proofs")
    return (str(row.get("status") or "") == "active"
            and (int(row.get("proof_no") or 0) > 1
                 or (isinstance(per, dict) and len(per) > 1)
                 or (isinstance(proofs, list) and len(proofs) > 0)))


def _prompt_gaps(text: str) -> list[str]:
    return [a for a in B_PATH_ANCHORS if a not in str(text or "")]


def _rows_untouched(st: Store, sid: str = "000001") -> None:
    """受控拒的硬要求：status / voided_by / refutation_sign 一个字节都没动。"""
    row = _row(st, sid)
    assert row["status"] == "active", row["status"]
    assert not (row["bits"].get("voided_by") or {}), row["bits"]
    assert not ((row["bits"].get("evidence") or {}).get(EB.REFUTATION_SIGN_KEY)), row["bits"]


# ------------------------------------------------------------------ a 声明面 + 短路口


def test_a_table_update_refuses_the_shortcut_and_points_at_the_channel(tmp_path):
    """a：`table.update(patch={"status":"refuted"})` ⇒ 受控拒 + 指路（行一个字节没动）。"""
    st = _ws(tmp_path)
    _seed(st)
    reg = _registry(st)
    spec = reg.get("table.update")

    # 声明面：`patch` 仍与三个白名单逐键对齐（`construction` 保留为"这一笔是在要
    # refuted"的识别格，不是被删掉），但全文不再教「判错写 status=refuted + 三选一」。
    assert _declaration_gaps(spec) == [], _declaration_gaps(spec)

    face = build_tool_face("B", reg)
    fn = next(f for f in face.functions
              if f.get("function", {}).get("name") == "table_update")
    described = json.dumps(fn["function"], ensure_ascii=False)
    advertised = fn["function"]["parameters"]["properties"]["patch"].get("properties") or {}
    assert "construction" in advertised, advertised
    assert "证伪通道" in described and "own.refute_by_sign" in described, described
    assert "判错写 status=refuted" not in described, (
        "声明面还在教「判错写 status=refuted」—— 与「refuted 只能经证伪通道」自相矛盾")
    assert "同笔要给" not in str(advertised["construction"].get("description") or ""), (
        advertised["construction"])

    got = _call_update(
        reg, table="statements", id="000001",
        patch={"status": "refuted", "construction": "取 n=1：1 不是偶数。"},
        abandon_basis="命题是假的：n=1 时结论不成立。")
    assert got.ok is False, got.error
    assert _refused(got) == SSM.REFUTE_SHORTCUT_REFUSED, got.error
    for anchor in REFUSAL_ANCHORS:
        assert anchor in str(got.error or ""), (anchor, got.error)
    # 拒信里不许出现"用 table.update 直接改"这种自相矛盾的指路。
    assert "table.update 直接改" not in str(got.error or ""), got.error
    assert "table.update" in str(got.error or "") and "不是它的入口" in str(got.error or "")
    _rows_untouched(st)


# ------------------------------------------------------------------ b 三选一都推不动


def test_b1_defect_ref_can_no_longer_refute_through_the_table(tmp_path):
    """b①：`defect_ref` 那一档（判词「有毛病」）也推不动 —— 证伪稿与 V 签不能少。"""
    st = _ws(tmp_path)
    _seed(st)
    _write_verdict(st, proof=P1, step=2)
    reg = _registry(st)

    got = _call_update(
        reg, table="statements", id="000001", patch={"status": "refuted"},
        defect_ref="verifications/000001.jsonl#v-000004",
        abandon_basis="第 2 步：命题的假设不够，n=1 是反例。")
    assert got.ok is False, got.error
    assert _refused(got) == SSM.REFUTE_SHORTCUT_REFUSED, got.error
    _rows_untouched(st)


def test_b2_experiment_id_can_no_longer_refute_through_the_table(tmp_path):
    """b②：`experiment_id` 那一档（E 的反例实验 + D 的成立结论）也推不动。

    为什么不保留这一档：业主 2026-11-13 同一段裁定写着「如果是 E 反例，让 F 拿着这个
    反例写理论论证」—— 反例是写论证的输入，不是证伪论证与 V 签的替代品。
    """
    st = _ws(tmp_path)
    _seed(st)
    _seed_experiment(st)
    reg = _registry(st)

    got = _call_update(
        reg, table="statements", id="000001",
        patch={"status": "refuted", "counterexample_valid": True},
        experiment_id="000001",
        abandon_basis="n=1 那一组反例让它为假。")
    assert got.ok is False, got.error
    assert _refused(got) == SSM.REFUTE_SHORTCUT_REFUSED, got.error
    _rows_untouched(st)


def test_b3_construction_can_no_longer_refute_through_the_table(tmp_path):
    """b③：`construction` 那一档（一句"它为什么假"的正文）也推不动。"""
    st = _ws(tmp_path)
    _seed(st)
    reg = _registry(st)

    got = _call_update(
        reg, table="statements", id="000001",
        patch={"status": "refuted", "construction": "取 n=1：1 不是偶数。"},
        abandon_basis="命题是假的。")
    assert got.ok is False, got.error
    assert _refused(got) == SSM.REFUTE_SHORTCUT_REFUSED, got.error
    _rows_untouched(st)


def test_b4_missing_or_ambiguous_evidence_is_refused_by_the_same_gate(tmp_path):
    """b④：缺证据 / 多证据 / 陈旧 `defect_ref` —— 全部先撞同一道闸，行都不动。"""
    st = _ws(tmp_path)
    _seed(st)
    _write_verdict(st, proof=P1, step=2)
    reg = _registry(st)

    missing = _call_update(reg, table="statements", id="000001",
                           patch={"status": "refuted"},
                           abandon_basis="只说了一句「错了」。")
    ambiguous = _call_update(
        reg, table="statements", id="000001",
        patch={"status": "refuted", "construction": "取 n=1。"},
        defect_ref="verifications/000001.jsonl#v-000004",
        abandon_basis="两个证据一起给。")
    stale = _call_update(
        reg, table="statements", id="000001", patch={"status": "refuted"},
        defect_ref="verifications/000001.jsonl#v-000404",
        abandon_basis="指一条不存在的判词。")
    for got in (missing, ambiguous, stale):
        assert got.ok is False, got.error
        assert _refused(got) == SSM.REFUTE_SHORTCUT_REFUSED, got.error
    _rows_untouched(st)


# ------------------------------------------------------------------ c 反真空


def test_c_anti_vacuum_without_the_gate_a_turns_red(tmp_path,
                                                    monkeypatch: pytest.MonkeyPatch):
    """c：把①的闸摘掉 ⇒ a 的断言必红（不是「永远一样地拒」）。

    摘掉之后 `_retire_statement` 落到"没说要做哪一件"那一档（`retire_terminal_unspecified`）：
    拒还在，但码与指路都不是 a 量的那一套 —— 于是 a 的两条断言（受控码 + 三个锚点）
    当场红。这正是"闸"提供的东西。
    """
    st = _ws(tmp_path)
    _seed(st)
    reg = _registry(st)
    spec = reg.get("table.update")
    monkeypatch.setattr(SSM, "refute_shortcut_refusal", lambda wanted, given: None)

    got = _call_update(
        reg, table="statements", id="000001",
        patch={"status": "refuted", "construction": "取 n=1：1 不是偶数。"},
        abandon_basis="命题是假的。")
    assert got.ok is False, got.error
    # a 量的两条行为断言（受控码 + "这里不是它的入口"那句指路）在这里各红一次。
    problems: list[str] = []
    if _refused(got) != SSM.REFUTE_SHORTCUT_REFUSED:
        problems.append("refused_code")
    if "不是它的入口" not in str(got.error or ""):
        problems.append("guidance")
    assert problems == ["refused_code", "guidance"], (
        "闸被摘掉之后 a 的断言仍然全绿 ⇒ a 量的不是这道闸", got.error)
    # 声明面的那一半不依赖这道闸（它钉的是源码文本，摘闸不会让它红）——
    # 这里只证明 a 的行为断言真的挂在这道闸上。
    assert _declaration_gaps(spec) == [], _declaration_gaps(spec)


# ------------------------------------------------------------------ d 教法


def test_d_b_prompt_teaches_the_refutation_channel_and_the_second_proof_ban(tmp_path):
    """d：B 的渲染面逐字读到「证伪稿 + 证伪形态 V 签 + 走证伪通道」与禁令；删锚点 ⇒ 红。"""
    st = _ws(tmp_path)
    reg = _registry(st)
    text = system_prompt("B", registry=reg)
    assert _prompt_gaps(text) == [], _prompt_gaps(text)

    doctored = text.replace("走证伪通道", "")
    assert doctored != text, "B 的提示词里没有「走证伪通道」⇒ 这一档本来就没被教"
    assert _prompt_gaps(doctored), "删掉锚点之后判据仍然说「齐」⇒ 没在量它"


def test_d2_f_and_d_prompts_point_at_the_refutation_channel(tmp_path):
    """d²（顺带）：F / D 都把判错指到「证伪论证稿 → 证伪形态 V 签 → 证伪通道」。"""
    st = _ws(tmp_path)
    reg = _registry(st)
    f = system_prompt("F", registry=reg)
    assert ("证伪论证稿" in f and "证伪形态 V 签" in f
            and "own.refute_by_sign" in f), f[-2000:]
    d = system_prompt("D", registry=reg)
    assert ("证伪论证稿" in d and "证伪形态 V 签" in d
            and "own.refute_by_sign" in d), d[-2000:]


# ------------------------------------------------------------------ e 判据本体


def test_e_statement_scope_fault_blocks_a_second_manuscript(tmp_path):
    """e：命题层 fault 未改 ⇒ 「再挂一份稿」受控拒；正控走内部实现 ⇒ 坏形状消失。"""
    st = _ws(tmp_path)
    _seed(st)
    _write_verdict(st, proof=P1, scope="statement", step=2)
    b = AgentB(st, extractor=None, extract_text=None)

    got = b._attach_proofs("000001", [{"proof_no": 2, "text": P2}], canonical="")
    assert got.get("written") is not True, got
    assert got.get("refused") == "statement_scope_fault_unamended", got
    assert _bad_active_reuse(st) is False
    assert _row(st)["proof_no"] == 1

    # 正控：命题退休之后这一行不再 active，稿也只读（坏形状不成立）。
    # 写终态走的是内部实现（`refute_statement` 的唯一生产调用方是证伪通道，见 a/b）。
    out = SR.refute_statement(st, statement_id="000001",
                              reason="第 2 步：n=1 时命题为假。",
                              construction="取 n=1：1 不是偶数。")
    assert out.get("checked") is True and out.get("amended") is True, out
    assert _row(st)["status"] == ES.ERROR_WORD
    assert _bad_active_reuse(st) is False
    assert MR.retire_reading(st, REL)["retired"] is True


def test_e2_anti_vacuum_without_the_scope_gate_the_second_manuscript_lands(
        tmp_path, monkeypatch: pytest.MonkeyPatch):
    """e 反真空：把命题层闸打桩成不挡 ⇒ 第二份稿真的挂上（同一判据变红）。"""
    st = _ws(tmp_path)
    _seed(st)
    _write_verdict(st, proof=P1, scope="statement", step=2)
    # 打桩点必须是门面（`verifications.statement_scope_gate`），不是实现模块：
    # `register_statement` 的读点经 `_VR`（门面）取（2026-11-29 改；
    # `tests/test_v_facade_patch_reaches_every_read_point.py` 钉着"裸名读点 0 处"）。
    # 打在 `v_defect.statement_scope_gate` 上到不了那个读点 —— 这条反真空会因此
    # 读成"闸没被摘掉"，而实际上摘的是另一份名字。
    monkeypatch.setattr(
        "agentflow.verifications.statement_scope_gate",
        lambda *a, **k: {"checked": True, "blocked": False, "refused": "",
                         "trigger": {}, "why": "反真空：闸被摘掉"})
    b = AgentB(st, extractor=None, extract_text=None)
    got = b._attach_proofs("000001", [{"proof_no": 2, "text": P2}], canonical="")
    assert got.get("written") is True, got
    assert _bad_active_reuse(st) is True, _row(st)


# ------------------------------------------------------------------ f 退休读侧


def test_f_a_retired_statement_makes_its_manuscript_read_only(tmp_path):
    """f：命题退休 ⇒ 稿只读；判据转调既有 `retire_reading`，不另写一份。"""
    st = _ws(tmp_path)
    _seed(st)

    before = MR.retire_reading(st, REL)
    assert before["checked"] is True and before["retired"] is False, before

    out = SR.refute_statement(st, statement_id="000001",
                              reason="第 2 步：n=1 时命题为假。",
                              construction="取 n=1：1 不是偶数。")
    assert out.get("checked") is True, out

    after = MR.retire_reading(st, REL)
    assert after["checked"] is True and after["retired"] is True, after
    assert after["status"] == ES.ERROR_WORD, after
    assert "一并作废" in after["message"], after["message"]
