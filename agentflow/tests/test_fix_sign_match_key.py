# -*- coding: utf-8 -*-
"""判据：V 签对稿文件的匹配（2026-11-28 业主裁定）。

业主逐字：

> 「不加签失效通道，严格钉死 V 签对稿文件的匹配，不要只凭稿号，更不能混淆不同角色的稿号」

所以这一份量的是匹配，不是"失效"。判据表（a–i；g/h 是反真空）：

| # | 造什么 | 期望 |
|---|---|---|
| a | 签的 `artifact_path` + `artifact_sha` 与目标稿逐字相同 | `sign_reading.state == "signed"`（正控） |
| b | 签的 `statement_id` 对，但 `artifact_path` / sha 指另一份稿 | 不算已签；`sign_manuscript_mismatch=True` |
| c | `b-proof-000002` 与 `f-proof-000002` 并存，只签 f | b 那份绝不算已签（`closing` 也不数它） |
| d | `verify_proof` 传一个没有稿的 `statement_id`（concept 行） | 受控拒 `statement_manuscript_mismatch`、零写、不发签 |
| e | `verify_proof` 传的 `statement_id` 与稿路径不匹配 | 受控拒（同一码）、零写 |
| f | `statement_id` 与稿路径匹配 | 三连发签照旧（不许误伤） |
| g | 反真空：把「path+sha 匹配」退回「按 statement_id 认」 | b/c 变红（那时会被读成已签） |
| h | 反真空：把 d/e 的闸摘掉 | d/e 的受控码消失（落到别的分支 / 真的去审） |
| i | 没有新增失效通道 | `vsigns` / `v_standing` 无 revoke/invalidate/expire 字段或函数 |

全部 tmp 工作区、零真模型调用；不读写 `projects/`。
"""
from __future__ import annotations

import json
import pathlib
import sys
from typing import Any, Mapping

import pytest

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow import closing as CL  # noqa: E402
from agentflow import evidencebits as EB  # noqa: E402
from agentflow import secretary as SEC  # noqa: E402
from agentflow import v_standing as VST  # noqa: E402
from agentflow import vsigns as VS  # noqa: E402
from agentflow.agent_v import AgentV  # noqa: E402
from agentflow.store import Store  # noqa: E402

TS = "2026-11-28T14:00:00+08:00"
CALL = "call-signmatch"
#: 两份同号不同族的稿写同一段正文：这样"只按 sha 认"会把 f 的签算到 b 头上，
#: 路径是唯一能分开它们的东西。
BODY = "1. 由定义直接得到。\n2. 由第 1 步得结论。"
F_PATH = "manuscripts/F/f-proof-000002.md"
B_PATH = "manuscripts/B/b-proof-000002.md"
F_SID = "000070"
B_SID = "000071"


# ---------------------------------------------------------------- 夹具

def _ms_text(body: str = BODY) -> str:
    return ("# 证明手稿（夹具）\n\n"
            "## 命题\n\n夹具命题。\n\n"
            f"## 证明\n\n{body}\n\n"
            "## 依赖\n\n| 引用（F 的原话） | 命题号（stmt:NNNNNN） | 用在哪一步 |\n"
            "|---|---|---|\n")


def _write_ms(root: pathlib.Path, rel: str, body: str = BODY) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_ms_text(body), encoding="utf-8")


def _statement(sid: str, *, kind: str = "theorem", proof_text: str = BODY,
               manuscripts: Mapping[str, str] | None = None,
               family: str = "", mid: str = "") -> dict[str, Any]:
    row: dict[str, Any] = {
        "stmt_id": sid, "origin": "own_result", "kind": kind,
        "label": f"夹具 {sid}", "statement_full": "夹具命题。",
        "statement_text": "夹具命题。", "proof_text": proof_text,
        "evidence_kind": "heuristic", "status": "active",
        "quote_verified": None, "quote_reason": "夹具：自产命题",
        "created_at": TS, "created_by": "test",
        "bits": EB.bits_of(proof=bool(proof_text), proof_process=proof_text,
                           kind=kind),
    }
    if manuscripts:
        row["manuscripts"] = dict(manuscripts)
    if family:
        row["manuscript_family"] = family
    if mid:
        row["manuscript_id"] = mid
    return row


def _seed(root: pathlib.Path, rows: list[dict[str, Any]]) -> Store:
    st = Store(root / "ws")
    st.init()
    with st.tx("statements", actor="test") as tx:
        for row in rows:
            tx.upsert("statements", row)
    return st


def _ledger(root: pathlib.Path, sid: str, *, sha: str, manuscript: str) -> None:
    path = root / "verifications" / f"{sid}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    out = []
    for n in (1, 2, 3):
        out.append({"verification_id": f"v-{n:06d}", "statement_id": sid,
                    "stmt_id": sid, "proof_no": 1, "proof_sha256": sha,
                    "verdict": "成立", "secretary_judge": {"checked": True,
                                                          "axis": "clean"},
                    "findings": [], "defect_step": None, "unresolved_errors": 0,
                    "at": TS, "review_call": CALL, "review_pass": n,
                    "manuscript": manuscript})
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in out),
                    encoding="utf-8")


def _issue(root: pathlib.Path, sid: str, *, sha: str, manuscript: str,
           statement_id: str = "") -> dict[str, Any]:
    _ledger(root, sid, sha=sha, manuscript=manuscript)
    passes = [{"verification_id": f"v-{n:06d}", "at": TS,
               "proof_sha256": sha, "review_call": CALL, "review_pass": n}
              for n in (1, 2, 3)]
    got = VS.issue(root, artifact_sha=sha, streak=3, need=3,
                   ledger=f"verifications/{sid}.jsonl#v-000003",
                   statement_id=statement_id or sid, proof_no=1,
                   passes=passes, at=TS, artifact_path=manuscript,
                   by="secretary:B")
    assert got.get("written") is True, got
    return got


def _sha() -> str:
    return VS._sign_sha(BODY)


# ---------------------------------------------------------------- a 正控

def test_a_a_sign_with_matching_path_and_sha_counts(tmp_path: pathlib.Path) -> None:
    """a：签的 path + sha 与目标稿一致 ⇒ 算已签（正控）。"""
    st = _seed(tmp_path, [_statement(F_SID, manuscripts={"1": F_PATH},
                                     family="f-proof", mid="000002")])
    _write_ms(st.root, F_PATH)
    _issue(st.root, F_SID, sha=_sha(), manuscript=F_PATH)
    got = VS.sign_reading(st.root, statement_id=F_SID, manuscript_path=F_PATH,
                          store=st)
    assert got["state"] == "signed", got
    assert got["credential"]["manuscript"]["matched"] is True, got["credential"]
    assert got["sign_manuscript_mismatch"] is False, got


# ---------------------------------------------------------------- b 号对、稿不对

def test_b_a_sign_whose_path_points_at_another_manuscript_is_not_signed(
        tmp_path: pathlib.Path) -> None:
    """b：签的 statement_id 对，但 artifact_path 指另一份稿 ⇒ 不算已签 + 读数。

    2026-12-06：这一档的状态名从 `borrowed` 改成 `signed_other_copy`（同一段正文的
    另一份稿，不是别条命题的签）。判据要的"不算已签 + 读数可查"一个字没变。
    """
    st = _seed(tmp_path, [_statement(F_SID, manuscripts={"1": F_PATH},
                                     family="f-proof", mid="000002")])
    _write_ms(st.root, F_PATH)
    _write_ms(st.root, B_PATH)
    # 签自己的号 = F_SID，但它盖的是 B_PATH（同一段正文，sha 相同）。
    _issue(st.root, F_SID, sha=_sha(), manuscript=B_PATH, statement_id=F_SID)
    got = VS.sign_reading(st.root, statement_id=F_SID, manuscript_path=F_PATH,
                          store=st)
    assert got["state"] != "signed", got
    assert got["state"] == VS.SIGNED_OTHER_COPY, got
    assert got["sign_manuscript_mismatch"] is True, got
    assert (got["credential"]["manuscript"]["code"]
            == VS.SIGN_MANUSCRIPT_MISMATCH), got["credential"]


# ---------------------------------------------------------------- c 同号不同族

def test_c_same_number_other_family_is_never_signed(tmp_path: pathlib.Path) -> None:
    """c：b-proof-000002 与 f-proof-000002 并存，只签 f ⇒ b 绝不读成已签。"""
    st = _seed(tmp_path, [
        _statement(F_SID, manuscripts={"1": F_PATH},
                   family="f-proof", mid="000002"),
        _statement(B_SID, manuscripts={"1": B_PATH},
                   family="b-proof", mid="000002"),
    ])
    _write_ms(st.root, F_PATH)
    _write_ms(st.root, B_PATH)
    _issue(st.root, F_SID, sha=_sha(), manuscript=F_PATH)
    f = VS.sign_reading(st.root, statement_id=F_SID, manuscript_path=F_PATH,
                        store=st)
    b = VS.sign_reading(st.root, statement_id=B_SID, manuscript_path=B_PATH,
                        store=st)
    assert f["state"] == "signed", f
    assert b["state"] != "signed", b
    assert b["sign_manuscript_mismatch"] is True, b
    # closing 那一侧同样按路径认：b 那份不算「造」，f 那份算。
    f_one = CL._one_manuscript_sign(st.root, F_PATH, by_mid={}, by_sha={},
                                    counted_ids=set())
    b_one = CL._one_manuscript_sign(st.root, B_PATH, by_mid={}, by_sha={},
                                    counted_ids=set())
    assert f_one["bucket"] == "counted", f_one
    assert b_one["bucket"] == "unbacked", b_one


# ---------------------------------------------------------------- d/e 闸

def _ledger_files(root: pathlib.Path) -> list[str]:
    d = root / "verifications"
    return sorted(p.name for p in d.glob("*")) if d.is_dir() else []


def _sign_files(root: pathlib.Path) -> list[str]:
    d = root / "out" / "vsigns"
    return sorted(p.name for p in d.glob("*.json")) if d.is_dir() else []


def test_d_verify_proof_refuses_a_statement_row_without_a_manuscript(
        tmp_path: pathlib.Path) -> None:
    """d：concept 行（无稿）+ f-proof 稿 ⇒ 受控拒、零写、不发签。"""
    st = _seed(tmp_path, [_statement("000002", kind="concept", proof_text="")])
    _write_ms(st.root, F_PATH)
    v = AgentV(st)
    got = v.verify_proof("000002", BODY, proof_manuscript=F_PATH)
    got = got if isinstance(got, dict) else got.to_dict()
    assert got.get("checked") is False, got
    assert got.get("kind") == "statement_manuscript_mismatch", got
    assert got.get("reason") == "statement_manuscript_mismatch", got
    assert _ledger_files(st.root) == [], "受控拒却落了台账"
    assert _sign_files(st.root) == [], "受控拒却发了签"


def test_e_verify_proof_refuses_a_statement_manuscript_mismatch(
        tmp_path: pathlib.Path) -> None:
    """e：statement_id 那一行记的稿 ≠ 传入的稿路径 ⇒ 受控拒（同一码）。"""
    other = "manuscripts/F/f-proof-000003.md"
    st = _seed(tmp_path, [_statement("000003", manuscripts={"1": F_PATH},
                                     family="f-proof", mid="000002")])
    _write_ms(st.root, F_PATH)
    _write_ms(st.root, other)
    v = AgentV(st)
    got = v.verify_proof("000003", BODY, proof_manuscript=other)
    got = got if isinstance(got, dict) else got.to_dict()
    assert got.get("checked") is False, got
    assert got.get("kind") == "statement_manuscript_mismatch", got
    assert got.get("reason") == "statement_manuscript_mismatch", got
    assert _ledger_files(st.root) == [], "受控拒却落了台账"
    assert _sign_files(st.root) == [], "受控拒却发了签"


# ---------------------------------------------------------------- f 不许误伤

class _Call:
    ok = True
    problem = ""
    detail = ""
    text = ""
    model = "fake"
    prompt_version = "t"
    prompt_sha256 = "0" * 64


class _ReviewSeam:
    """V 自己那条缝：每次审阅都回「成立」。"""

    def __init__(self) -> None:
        self.prompts: list[str] = []

    def ask(self, prompt: str = "", **_kw) -> _Call:
        self.prompts.append(prompt)
        call = _Call()
        call.text = json.dumps({"verdict": "成立", "findings": []},
                               ensure_ascii=False)
        return call


class _SecretarySeam:
    """秘书的缝：sign_issuance 回「签发」、v_reply_defect 回「没问题」。"""

    wired = True

    def ask_json(self, prompt: str, *, system: str = "", task_id: str = "",
                 note: str = "") -> tuple[dict, _Call]:
        kind = note.split(":", 1)[-1]
        if kind == "sign_issuance":
            return {"checked": True, "decision": SEC.SIGN_ISSUE,
                    "reason": "夹具：签发", "basis": ["夹具"]}, _Call()
        return {"checked": True, "decision": SEC.V_REPLY_CLEAN,
                "reason": "夹具：没问题", "basis": ["夹具"]}, _Call()


def test_f_a_matching_statement_and_manuscript_still_issues_three_passes(
        tmp_path: pathlib.Path) -> None:
    """f：正常匹配 ⇒ 三连发签照旧（不许因为加闸误伤正路）。"""
    st = _seed(tmp_path, [_statement("000003", manuscripts={"1": F_PATH},
                                     family="f-proof", mid="000002")])
    _write_ms(st.root, F_PATH)
    sec = SEC.Secretary("V", root=st.root, store=st, seam=_SecretarySeam(),
                        enable_model=True)
    v = AgentV(st, workspace_root=st.root, llm=_ReviewSeam(), secretary=sec)
    got = v.verify_proof("000003", BODY, proof_manuscript=F_PATH)
    got = got if isinstance(got, dict) else got.to_dict()
    assert got.get("checked") is True, got
    passes = list(got.get("review_passes") or [])
    assert [p.get("pass") for p in passes] == [1, 2, 3], passes
    assert got["sign_issuance"]["issued"] is True, got["sign_issuance"]
    assert _sign_files(st.root), "三连成立却没有签文件"
    doc = json.loads((st.root / "out" / "vsigns" / f"{_sha()}.json")
                     .read_text(encoding="utf-8"))
    assert doc["artifact_path"] == F_PATH, doc


# ---------------------------------------------------------------- g 反真空

def test_g_falling_back_to_statement_id_turns_b_and_c_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """g：把「path+sha 匹配」退回「按 statement_id 认」⇒ b/c 会被读成已签。"""
    real = VS.sign_manuscript_matches

    def _legacy(sign: Mapping[str, Any], *, target_path: Any, target_sha: Any,
                ledger_path: Any = "") -> dict[str, Any]:
        # 旧口径：签的号等于问的号就算；不比稿路径。
        return {"checked": True, "matched": True, "path_matched": True,
                "sha_matched": True, "sign_path": "", "effective_path": "",
                "ledger_path": "", "target_path": "", "target_sha": "",
                "code": "", "why": "反真空桩：按 statement_id 认"}

    st = _seed(tmp_path, [
        _statement(F_SID, manuscripts={"1": F_PATH},
                   family="f-proof", mid="000002"),
        _statement(B_SID, manuscripts={"1": B_PATH},
                   family="b-proof", mid="000002"),
    ])
    _write_ms(st.root, F_PATH)
    _write_ms(st.root, B_PATH)
    _issue(st.root, F_SID, sha=_sha(), manuscript=B_PATH, statement_id=F_SID)
    monkeypatch.setattr(VS, "sign_manuscript_matches", _legacy)
    b = VS.sign_reading(st.root, statement_id=F_SID, manuscript_path=F_PATH,
                        store=st)
    # 这就是"退回旧口径"之后的错误结论：号对、稿不对，却被读成 signed。
    assert b["state"] == "signed", b
    assert b["sign_manuscript_mismatch"] is False, b
    monkeypatch.setattr(VS, "sign_manuscript_matches", real)


# ---------------------------------------------------------------- h 反真空

def test_h_removing_the_gate_makes_d_and_e_lose_their_controlled_code(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """h：把 d/e 的闸摘掉 ⇒ 受控码消失（d 落到 judge_not_wired / e 落到旧载体码）。"""
    other = "manuscripts/F/f-proof-000003.md"
    st = _seed(tmp_path, [
        _statement("000002", kind="concept", proof_text=""),
        _statement("000003", manuscripts={"1": F_PATH},
                   family="f-proof", mid="000002"),
    ])
    _write_ms(st.root, F_PATH)
    _write_ms(st.root, other)
    d = AgentV(st).verify_proof("000002", BODY, proof_manuscript=F_PATH)
    d = d if isinstance(d, dict) else d.to_dict()
    e = AgentV(st).verify_proof("000003", BODY, proof_manuscript=other)
    e = e if isinstance(e, dict) else e.to_dict()
    assert d.get("kind") == "statement_manuscript_mismatch", d
    assert e.get("kind") == "statement_manuscript_mismatch", e
    monkeypatch.setattr(AgentV, "_statement_manuscript_gate",
                        lambda self, **kw: None)
    d2 = AgentV(st).verify_proof("000002", BODY, proof_manuscript=F_PATH)
    d2 = d2 if isinstance(d2, dict) else d2.to_dict()
    e2 = AgentV(st).verify_proof("000003", BODY, proof_manuscript=other)
    e2 = e2 if isinstance(e2, dict) else e2.to_dict()
    assert d2.get("kind") != "statement_manuscript_mismatch", d2
    assert e2.get("kind") != "statement_manuscript_mismatch", e2
    # 摘掉之后 d 真的往下走（裸装配 ⇒ 没判成），说明那道闸是承重的。
    assert d2.get("reason") == "judge_not_wired", d2


# ---------------------------------------------------------------- i 没有失效通道

def test_i_no_invalidation_channel_was_added() -> None:
    """i：`vsigns` / `v_standing` 里没有 revoke / invalidate / expire 的字段或函数。"""
    banned = ("revoke", "revoked", "invalidat", "expire", "expired")
    for module in (VS, VST):
        for name in dir(module):
            low = name.lower()
            assert not any(word in low for word in banned), (
                f"{module.__name__} 出现了 {name!r} ⇒ 像在新增失效通道")
    # `sign_manuscript_mismatch` 是读数码，不是一个新的签状态。
    assert VS.SIGN_MANUSCRIPT_MISMATCH not in VS.SIGN_READING_WORDS, (
        "把 mismatch 塞进了签状态词表 ⇒ 那就是一条失效通道")
    # 签的 return shape 里那一格是布尔读数，不是状态词。
    out = VS.sign_reading(pathlib.Path("."), statement_id="", proof_text="")
    assert isinstance(out.get("sign_manuscript_mismatch"), bool)
