# -*- coding: utf-8 -*-
"""判据：载体格只从「行上记着的载体 + 正文 sha 一致」补（存量 / 清扫 / 受控写口）。

## 病根（2026-12-14，真机 `projects/my-research-4`，只读复算）

`verifications/pending/*.jsonl` 里 `verdict=成立` 而 `manuscript` 空的行，B 的收录入口
（`secretary_evidence.proof_text_manuscript_sign_gate`）收不进去：那一道闸只把
`manuscript` 非空的行收进 `covers`，于是报 `proof_text_needs_a_manuscript_sign`。
这一格的唯一写者是 V 的收方秘书（`v_pending_write.record_pending_sign`），而存量行在
角色面上没有写口：D 到不了 V；V 的工具面按结构剥掉一切写工具（`READ_ONLY_ROLES`，
`fs.write` ⇒ `role_denied`）；E 到得了 V，但 V 那一侧仍然没有这一格的写口。

所以由框架侧补，判据只有一条：行上记着的那一份稿，其正文 sha 就是这一行的
`proof_sha256`。那不是替人挑，是把行上已有的事实读回来；没有记录载体（只有正文
sha）那一档是推导，清扫不自动写。

## 判据（每条两向）

| # | 造什么 | 期望 |
|---|---|---|
| a | 三行「成立」签（旧形态：`manuscript` 空）、行上 `object_path` 是 `manuscripts/` 下那份稿、正文 sha 一致 | 补写前：收录闸受控拒 `proof_text_needs_a_manuscript_sign`，拒信点行号与可补的那一份；补写后：闸 `ok=True`、`covering` 三行都带载体 |
| a2 | 补写那一笔的盘上形状 | 只改 `manuscript` 一格；快照与修复账落盘；再跑一次不再补 |
| b | 同一份正文落在两份稿上、而这一行没记载体 | 不写；列 `unrepairable`，理由说「多份」 |
| c | 受控写口点名一份「正文不一致」的稿 | 受控拒 `carrier_fill_body_mismatch`，点名两个 sha，盘上一个字节不动 |
| c2 | 受控写口点名的那一份不是行上记着的载体 | 受控拒 `carrier_fill_recorded_disagrees`（记录说 A、要写 B ⇒ 不裁决） |
| d | 反真空：把「正文 sha 相同」这一条摘掉（`proof_sha` 打桩成这一行的 sha） | c 的受控拒消失 ⇒ c 的绿来自这条判定，不是别处恰好也不通 |
| e | 清扫自动档（`scope="recorded"`）：记录载体那一档 + 候选唯一那一档各一行 | 只写记录载体那行；候选唯一那行进 `deferred`，盘上不动 |

零模型调用；`tmp_path` 工作区；不读写 `projects/`。
"""
from __future__ import annotations

import hashlib
import json
import pathlib

import pytest

from agentflow import evidencebits as EB
from agentflow import proofregistry as PR
from agentflow import signcarrierrepair as SCR
from agentflow import verifications as VR
from agentflow import vsigns as VS
from agentflow.secretary_evidence import proof_text_manuscript_sign_gate as GATE
from agentflow.store import Store

FULL = "设 f 在 [0,1] 上连续，则 f 一致连续。"
PROOF = ("1. 取 δ=ε：对任意 x,y∈[0,1]，|x-y|<δ ⇒ |f(x)-f(y)|<ε。\n"
         "2. 第 1 步的 δ 只依赖 ε ⇒ 按定义即一致连续。")
OTHER = ("1. 另一条证法：按紧性，连续函数在紧集上一致连续。")
SID = "000001"
REL = "manuscripts/F/f-proof-000001.md"
BREL = "manuscripts/B/b-proof-000001.md"
OUTSIDE = "out/experiments/000034/exhaustion.md"


def _ws(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    root = pathlib.Path(st.root)
    (root / "manuscripts" / "F").mkdir(parents=True, exist_ok=True)
    (root / "manuscripts" / "B").mkdir(parents=True, exist_ok=True)
    return st


def _manuscript(root: pathlib.Path, rel: str, proof: str = PROOF) -> str:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("# 证明手稿（夹具）\n\n## 命题\n\n" + FULL + "\n\n## 证明\n\n"
                    + proof + "\n", encoding="utf-8", newline="\n")
    return PR.proof_sha(path.read_text(encoding="utf-8"))


def _statement_row(st: Store) -> None:
    row = {"stmt_id": SID, "origin": "own_result", "kind": "theorem",
           "label": "一致连续", "statement_full": FULL, "statement_text": FULL,
           "proof_text": "", "evidence_kind": "heuristic", "status": "active",
           "quote_verified": None, "quote_reason": "夹具：自产命题",
           "line_range": {"start": 1, "end": 1},
           "created_at": "2026-12-14T00:00:00+08:00", "created_by": "secretary-B",
           "bits": EB.bits_of(proof=False, kind="theorem")}
    with st.tx("statements") as tx:
        tx.upsert("statements", row, note="fixture:carrier")


def _signed_pending(root: pathlib.Path, *, rel: str = REL,
                    statement_id: str = SID) -> str:
    """三行「成立」签（旧形态：载体格空）+ 一份可复算的签文件；行认给这条命题。"""
    raw = (root / rel).read_text(encoding="utf-8")
    obj = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    made = []
    for index in range(int(VR.SIGN_STREAK_NEED)):
        made.append(VR.record_pending_sign(
            str(root), proof_text=PROOF,
            verdict={"verdict": "成立", "findings": [], "why": "夹具"},
            verifier="agent-V", object_sha256=obj, object_path=rel,
            manuscript="", legacy_inline=True,
            secretary_judge={"checked": True, "axis": "clean", "decision": "没问题",
                             "reason": "夹具：秘书判 clean"},
            review_call="call-1", review_pass=index + 1,
            at=f"2026-12-14T00:0{index + 1}:00+08:00"))
    sha = PR.proof_sha(PROOF)
    passes = [{"verification_id": str(one.get("verification_id")),
               "at": str(one.get("at") or ""), "proof_sha256": sha,
               "verdict": "成立", "axis": "clean", "review_call": "call-1",
               "review_pass": index + 1}
              for index, one in enumerate(made)]
    issued = VS.issue(str(root), artifact_sha=sha, streak=int(VR.SIGN_STREAK_NEED),
                      need=int(VR.SIGN_STREAK_NEED), artifact_path=rel,
                      ledger=(f"verifications/pending/{sha}.jsonl#"
                              f"{made[-1]['verification_id']}"),
                      statement_id="", proof_no=1, passes=passes, by="")
    assert issued.get("written") is True or issued.get("idempotent") is True, (
        issued.get("code"), issued.get("reason"), issued.get("refused_below_need"))
    path = root / "verifications" / "pending" / f"{sha}.jsonl"
    rows = _pending_rows(root)
    for row in rows:
        row["statement_id"] = statement_id
        row["stmt_id"] = statement_id
        row["claimed_at"] = "2026-12-14T00:10:00+08:00"
    _write_rows(path, rows)
    return sha


def _pending(root: pathlib.Path, sha: str, *, vid: str = "u-000101",
             manuscript: str = "", verdict: str = "成立",
             object_path: str = "") -> None:
    path = root / "verifications" / "pending" / f"{sha or 'nosha'}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    row = {"verification_id": vid, "statement_id": "", "proof_sha256": sha,
           "verdict": verdict, "object_path": object_path, "manuscript": manuscript,
           "at": "2026-12-14T00:00:00+08:00"}
    with open(path, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")


def _pending_rows(root: pathlib.Path) -> list[dict]:
    base = root / "verifications" / "pending"
    return [json.loads(line) for path in sorted(base.glob("*.jsonl"))
            for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _write_rows(path: pathlib.Path, rows: list[dict]) -> None:
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")


def _file_shas(root: pathlib.Path) -> dict[str, str]:
    base = root / "verifications" / "pending"
    return {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(base.glob("*.jsonl"))}


# ============================================================ a 正控：补写后放行
def test_a_filling_the_recorded_carrier_opens_the_intake_gate(tmp_path):
    """a：旧形态三行「成立」签 ⇒ 补写后 B 的收录入口放行（拒码消失）。"""
    st = _ws(tmp_path)
    root = pathlib.Path(st.root)
    _manuscript(root, REL)
    _statement_row(st)
    sha = _signed_pending(root)
    body = PROOF

    before = GATE(st, proof_text=body, statement_id=SID, proof_no=1,
                  origin="own_result", manuscript_path=REL)
    assert before.get("ok") is False, before
    assert before.get("refused") == "proof_text_needs_a_manuscript_sign", before
    reason = str(before.get("reason") or "")
    assert "载体格" in reason, reason
    assert "u-000001、u-000002、u-000003" in reason, reason
    assert REL in reason, reason

    done = SCR.repair_pending_carrier(root, apply=True, scope=SCR.SCOPE_RECORDED)
    assert done["applied"] is True and not done["problems"], done
    assert done["written"] == ["u-000001", "u-000002", "u-000003"], done
    rows = [row for row in _pending_rows(root)
            if str(row.get("proof_sha256") or "") == sha]
    assert [row.get("manuscript") for row in rows] == [REL, REL, REL], rows

    after = GATE(st, proof_text=body, statement_id=SID, proof_no=1,
                 origin="own_result", manuscript_path=REL)
    assert after.get("ok") is True, after
    assert after.get("refused") == "", after
    covering = list(after.get("covering") or [])
    assert [one["verification_id"] for one in covering] == [
        "u-000001", "u-000002", "u-000003"], covering
    assert all(one["manuscript"] == REL for one in covering), covering


# ============================================================ a2 只改一格
def test_a2_only_that_cell_moves_and_the_snapshot_is_kept(tmp_path):
    """a2：只改 `manuscript` 一格；快照与账落盘；再跑一次不再补（幂等）。"""
    st = _ws(tmp_path)
    root = pathlib.Path(st.root)
    _manuscript(root, REL)
    sha = _signed_pending(root)
    other_row = {"verification_id": "u-000900", "statement_id": "",
                 "proof_sha256": "ee" * 32, "verdict": "有毛病",
                 "object_path": "", "manuscript": "", "at": "2026-12-14T00:00:00+08:00"}
    path = root / "verifications" / "pending" / f"{sha}.jsonl"
    _write_rows(path, _pending_rows(root) + [other_row])
    before_rows = [dict(row) for row in _pending_rows(root)]

    done = SCR.repair_pending_carrier(root, apply=True, scope=SCR.SCOPE_RECORDED)
    assert done["applied"] is True and not done["problems"], done
    rows = _pending_rows(root)
    assert len(rows) == len(before_rows), rows
    for old, new in zip(before_rows, rows):
        if str(new.get("verification_id")) == "u-000900":
            assert new == old, "不是目标行却变了"
        else:
            assert {k: v for k, v in new.items() if k != "manuscript"} == \
                {k: v for k, v in old.items() if k != "manuscript"}, new
    assert (root / done["snapshot"]).is_dir(), done["snapshot"]
    ledger = (root / done["ledger"]).read_text(encoding="utf-8").splitlines()
    assert len(ledger) == 1, ledger
    again = SCR.repair_pending_carrier(root, apply=False, scope=SCR.SCOPE_RECORDED)
    assert again["planned"] == [], again
    assert again["empty"] == 0 and again["signed"] == 3, again   # 那条「有毛病」不算签


# ============================================================ b 负控：多份不猜
def test_b_a_body_on_two_copies_without_a_recorded_carrier_is_not_filled(tmp_path):
    """b：同一份正文落在两份稿上、而行上没记载体 ⇒ 不写、列 unrepairable。"""
    st = _ws(tmp_path)
    root = pathlib.Path(st.root)
    sha = _manuscript(root, REL)
    _manuscript(root, BREL)
    _pending(root, sha, vid="u-000201", object_path=OUTSIDE)
    out = SCR.repair_pending_carrier(root, apply=True, scope=SCR.SCOPE_ALL)
    assert out["planned"] == [], out
    assert [one["verification_id"] for one in out["unrepairable"]] == ["u-000201"], out
    why = str(out["unrepairable"][0]["why"])
    assert "多份" in why and REL in why and BREL in why, why
    assert [row.get("manuscript") for row in _pending_rows(root)] == [""], _pending_rows(root)


# ============================================================ c 负控：受控写口
def test_c_the_controlled_port_refuses_a_manuscript_with_another_body(tmp_path):
    """c：点名一份「正文不一致」的稿 ⇒ 受控拒并点名两个 sha，盘上一个字节不动。"""
    st = _ws(tmp_path)
    root = pathlib.Path(st.root)
    sha = _manuscript(root, REL)
    _manuscript(root, BREL, proof=OTHER)
    _pending(root, sha, vid="u-000301", object_path=REL)
    before = _file_shas(root)
    out = SCR.fill_carrier(root, verification_id="u-000301", manuscript=BREL, apply=True)
    assert out["checked"] is True and out["written"] is False, out
    assert out["refused"] == SCR.FILL_BODY_MISMATCH, out
    assert BREL in str(out["why"]) and sha[:12] in str(out["why"]), out["why"]
    for cell in ("action", "why", "right_path", "reading"):
        assert str(out.get(cell) or ""), cell
    assert _file_shas(root) == before, "受控拒的那一笔写了盘"
    assert [row.get("manuscript") for row in _pending_rows(root)] == [""], _pending_rows(root)


# ============================================================ c2 记录与请求矛盾
def test_c2_the_controlled_port_refuses_to_override_the_recorded_carrier(tmp_path):
    """c2：行上记着 A、这一笔要写 B ⇒ 受控拒（记录与请求矛盾不由写口裁决）。"""
    st = _ws(tmp_path)
    root = pathlib.Path(st.root)
    _manuscript(root, REL)
    sha = _manuscript(root, BREL)          # 两份稿同一段正文
    _pending(root, sha, vid="u-000302", object_path=REL)
    out = SCR.fill_carrier(root, verification_id="u-000302", manuscript=BREL, apply=False)
    assert out["written"] is False and out["refused"] == SCR.FILL_RECORDED_DISAGREES, out
    assert REL in str(out["why"]) and BREL in str(out["why"]), out["why"]
    # 写行上记着的那一份 ⇒ 放行
    ok = SCR.fill_carrier(root, verification_id="u-000302", manuscript=REL, apply=True)
    assert ok["written"] is True and not ok["problems"], ok


# ============================================================ d 反真空
def test_d_without_the_body_sha_judgement_the_refusal_disappears(tmp_path,
                                                                 monkeypatch):
    """d 反真空：把「正文 sha 相同」这条摘掉 ⇒ c 的受控拒消失。"""
    st = _ws(tmp_path)
    root = pathlib.Path(st.root)
    sha = _manuscript(root, REL)
    _manuscript(root, BREL, proof=OTHER)
    _pending(root, sha, vid="u-000401", object_path="")
    monkeypatch.setattr(SCR._PR, "proof_sha", lambda text: sha)
    out = SCR.fill_carrier(root, verification_id="u-000401", manuscript=BREL, apply=False)
    assert out.get("refused") != SCR.FILL_BODY_MISMATCH, (
        "摘掉「正文 sha 相同」这一条之后仍拒 ⇒ c 的绿不来自那条判定", out)


# ============================================================ e 清扫自动档
def test_e_the_auto_scope_writes_only_the_recorded_tier(tmp_path):
    """e：自动档只写「记录载体」那一档；候选唯一那一档进 deferred、盘上不动。"""
    st = _ws(tmp_path)
    root = pathlib.Path(st.root)
    sha_a = _manuscript(root, REL)
    sha_b = _manuscript(root, "manuscripts/F/f-proof-000002.md", proof=OTHER)
    _pending(root, sha_a, vid="u-000501", object_path=REL)
    _pending(root, sha_b, vid="u-000502", object_path=OUTSIDE)   # 候选唯一，但没记载体
    out = SCR.repair_pending_carrier(root, apply=True, scope=SCR.SCOPE_RECORDED)
    assert out["written"] == ["u-000501"], out
    assert [one["verification_id"] for one in out["deferred"]] == ["u-000502"], out
    rows = {row["verification_id"]: row for row in _pending_rows(root)}
    assert rows["u-000501"]["manuscript"] == REL, rows
    assert rows["u-000502"]["manuscript"] == "", rows
    # 显式入口（all 档）才补候选唯一那一行
    again = SCR.repair_pending_carrier(root, apply=True, scope=SCR.SCOPE_ALL)
    assert again["written"] == ["u-000502"], again
