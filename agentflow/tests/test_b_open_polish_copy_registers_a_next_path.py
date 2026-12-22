# -*- coding: utf-8 -*-
"""判据：优化副本要登记成这条命题的「下一条证明路径」（2026-12-10）。

## 缺陷（真机 114 的身份闸，逐条复算）

`open_polish_copy` 改前只把"谁复制了谁"写进 `tasks.artifacts`（`kind=polish`），
没有把新副本登记成 `statements.manuscripts[证明号]`：

1. V 的发签前闸（`agent_v/core.py::_statement_manuscript_gate`）只认"这一行记着的
   那一份稿" ⇒ 副本一送审就 `statement_manuscript_mismatch`，根本不审；
2. B 的认签按（稿路径, 正文 sha）判 ⇒ 签钉在源稿路径上，不覆盖副本；
3. 而副本要能被收录，又必须先有自己的签 ⇒ 死循环。

产品文档写的正路（"B 改正文 ⇒ 新签盖新 sha"）在真机 114 走不到：那一处的修复是删
`## 依赖` 里的重复段，`## 证明` 正文 sha 不可能变。

## 修法

`open_polish_copy` 复制完就把副本登记成 `statements.manuscripts[下一条路径号]`（写口仍是
秘书 `land_statement(op="attach_proofs")`，与收录那一笔同一条）。于是：

- `manuscriptpaths.path_reading` 多出一条路径（这条命题已有正文 ⇒ 多记的一格就是新开的
  一条路径；首次落稿那一档的 P2 口径不变）；
- V 按 `proof_no=<新号>` 真审这一份稿 —— 签钉「这一份稿的路径」；正文 sha 与源稿相同也
  照样签发（签的载体从源稿换到副本，旧载体进 `superseded_carriers`，历史不抹）；
- B 按 `path_group=<新号>` 收录；正文相同时那一笔仍要把 canonical 指针（`proof_no` /
  `manuscript_id` / `manuscripts[证明号]`）切到这一份。

## 判据

| # | 造什么 | 期望 |
|---|---|---|
| a | 1 条路径的命题先签住 → `open_polish_copy` → V 对副本按 `proof_no=2` 送审 | `manuscripts` 多一格、`path_reading.count` 1→2；V 不报 `statement_manuscript_mismatch`、3/3 签发、块盖在副本上、签文件的载体是副本（旧载体进 `superseded_carriers`）；源稿一个字节没动 |
| b | a 之后 B 按 `path_group=2` 收录 | `ok`；`proof_no`=2、`manuscript_id`=副本、`manuscripts["2"]`=副本、`bits.reviewed_by_proof[2]` 真；`two_pointer` 同版 |
| c | 反真空：把"登记新路径"摘掉（桩成"写成了"但不写） | 副本照落，而 `manuscripts` 不多那一格 ⇒ 同一笔送审回到 `statement_manuscript_mismatch`（红） |
| d | 老工作区：只有 1 条路径、没开过副本 | 路径数仍是 1、`manuscripts` 仍是 `{"1": …}`；第 1 条路径照旧能审能签 |
| e | 同一条命题连开两份副本 | 第二份拿第 3 条路径号（号只由"已占的路径"回答，不重复） |

零模型钱：V 的审阅缝是预置 clean，不联网；B 的收录走确定性路径。
"""
from __future__ import annotations

import json
import pathlib

import pytest

import conftest
from agentflow import manuscriptpaths as MP
from agentflow import proofregistry as PR
from agentflow import verifications as VR
from agentflow import vsigns as VS
from agentflow.agent_b import AgentB
from agentflow.agent_b.open_polish_copy import _OpenPolishCopy
from agentflow.agent_v import AgentV
from agentflow.papermapping import two_pointer_reading
from agentflow.secretary import Secretary
from agentflow.store import Store

from test_agent_v_exhaustion_review import _v_secretary
from test_the_first_path_is_still_auditable_after_the_second_one_lands import (  # noqa: F401
    _CleanSeam, _manuscript, _row, _signed, _submitted_by_f, _write,
)

PROPOSITION = "对任意有限群 G，若 p 整除 |G|，则 G 有 p 阶元。"
P1 = "1. 取 G 的一个 Sylow p-子群 P，由拉格朗日定理得到 p 阶元。"
REL1 = "manuscripts/F/f-proof-000007.md"


@pytest.fixture(autouse=True)
def _proof_kind_different(monkeypatch):
    """B 收录第 2 条路径时「同种 / 不同种」那一问：different（本判据不量语义判别）。"""
    real = Secretary.judge

    def _judge(self, kind, context, **kw):
        if kind == "proof_kind":
            return {"checked": True, "decision": "different", "same_path": 0,
                    "reason": "夹具：不同种（本判据不量语义判别）",
                    "basis": [], "cost": {}}
        return real(self, kind, context, **kw)

    monkeypatch.setattr(Secretary, "judge", _judge)


def _scene(tmp_path: pathlib.Path) -> tuple[Store, AgentB, str]:
    """一条 1 路径的命题（收录完成），返回 `(store, B, sid)`。"""
    st = Store(tmp_path / "ws")
    st.init()
    b = conftest.b_form_gate_ok(AgentB(st, extractor=None, extract_text=None, config={}))
    _write(st, REL1, _manuscript("", P1))
    conftest.sign_before_registration(st.root, proof_text=P1, object_path=REL1)
    got = b.ingest_manuscript(manuscript=REL1, mode="register")
    assert got.get("ok") is True, got
    sid = str((got.get("target") or {}).get("stmt_id") or "")
    assert sid, got
    return st, b, sid


def _review(st: Store, sid: str, rel: str, *, tag: str) -> dict:
    """V 审稿不接收 proof_no；稿路径才是载体（台账槽号由 V 按 manuscripts 反查）。"""
    v = AgentV(st, workspace_root=st.root, llm=_CleanSeam(), secretary=_v_secretary(st))
    with _submitted_by_f(tag):
        return v.verify_proof(sid, proof_manuscript=rel)


def _sign_doc(st: Store, proof: str) -> dict:
    path = VS.sign_path(st.root, VR.text_sha(proof))
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


# ====================================================================== a 正控
def test_a_the_copy_is_registered_as_the_next_path_and_v_can_sign_it(
        tmp_path: pathlib.Path) -> None:
    """① 开副本 ⇒ 路径数 +1；V 对"新路径"真审、真签发（签钉副本）。"""
    st, b, sid = _scene(tmp_path)
    first = _review(st, sid, REL1, tag="t-pp-a-000001")
    assert first.get("checked") is True, first
    src_before = (pathlib.Path(st.root) / REL1).read_bytes()
    body_sha = PR.proof_sha(P1)

    opened = b.open_polish_copy(statement_id=sid)
    assert opened.get("ok") is True, opened
    cp = str(opened.get("path") or "")
    assert cp and cp != REL1, opened
    reg = dict(opened.get("path_registration") or {})
    assert reg.get("written") is True, reg
    assert int(opened.get("path_group") or 0) == 2, opened

    row = _row(st, sid)
    assert row.get("manuscripts") == {"1": REL1, "2": cp}, row.get("manuscripts")
    reading = MP.path_reading(st, st.root, statement_id=sid)
    assert reading.get("checked") is True and int(reading.get("count") or 0) == 2, reading
    by_group = {int(one["path_group"]): one for one in reading.get("paths") or []}
    assert by_group[2]["manuscript"] == cp, by_group[2]
    # 源稿一个字节没动（副本不是"就地改"出来的）
    assert (pathlib.Path(st.root) / REL1).read_bytes() == src_before
    assert PR.proof_sha((pathlib.Path(st.root) / cp).read_text(encoding="utf-8")) == body_sha

    got = _review(st, sid, cp, tag="t-pp-a-000002")
    assert got.get("checked") is True, got
    assert str(got.get("kind") or "") != "statement_manuscript_mismatch", got
    assert str(got.get("reason") or "") != "already_signed", (
        "V 拿着源稿那一签的 sha 把副本挡回去了 ⇒ 副本永远拿不到自己的签：", got)
    identity = dict(got.get("manuscript_identity") or {})
    assert identity.get("path_checked") is True, identity
    block = _signed(st, cp, P1)
    assert block["signed"] is True, block["block"]
    assert block["sha"] == block["want"], block
    # 签文件的载体是副本（B 的认签按（稿路径, 正文 sha）判）；旧载体留在审计格里。
    doc = _sign_doc(st, P1)
    assert str(doc.get("artifact_path") or "") == cp, doc.get("artifact_path")
    carried = [dict(x) for x in (doc.get("superseded_carriers") or ())
               if isinstance(x, dict)]
    assert [str(x.get("artifact_path") or "") for x in carried] == [REL1], carried


# ====================================================================== b 正控
def test_b_b_ingests_the_named_path_and_the_canonical_pointer_switches(
        tmp_path: pathlib.Path) -> None:
    """② B 用新路径号收录 ⇒ canonical 指针切到副本；两个版本指针同版。"""
    st, b, sid = _scene(tmp_path)
    assert _review(st, sid, REL1, tag="t-pp-b-000001").get("checked") is True
    opened = b.open_polish_copy(statement_id=sid)
    cp = str(opened.get("path") or "")
    assert _review(st, sid, cp, tag="t-pp-b-000002").get("checked") is True

    got = b.ingest_manuscript(manuscript=cp, target_stmt_id=sid, mode="apply",
                              cells=["proof_text", "dependencies"], path_group=2)
    assert got.get("ok") is True, got
    assert str(got.get("refused") or "") == "", got
    mid = str(VS.manuscript_id_of(cp) or "")
    row = _row(st, sid)
    assert int(row.get("proof_no") or 0) == 2, row.get("proof_no")
    assert str(row.get("manuscript_id") or "") == mid, row.get("manuscript_id")
    assert dict(row.get("manuscripts") or {}).get("2") == cp, row.get("manuscripts")
    evidence = dict(row.get("bits") or {}).get("evidence") or {}
    reviewed = dict(evidence.get("reviewed_by_proof") or {})
    assert reviewed.get("2", reviewed.get(2)) is True, evidence
    tp = two_pointer_reading(row, int(row.get("proof_no") or 1), st.root,
                             statement_id=sid)
    assert tp.get("state") == "same", tp
    assert str(tp.get("manuscript_rel") or "") == cp, tp


# ====================================================================== c 反真空
def test_c_without_the_registration_the_copy_is_refused_as_a_mismatch(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """③ 反真空：把"登记新路径"摘掉（桩成"写成了"但不写）⇒ 送审回到 mismatch。"""
    st, b, sid = _scene(tmp_path)
    assert _review(st, sid, REL1, tag="t-pp-c-000001").get("checked") is True
    before = dict(_row(st, sid).get("manuscripts") or {})

    def _fake_register(self, *, sid, manuscript_id, path):
        #: 谎报"写成了"，但一个字节都不写 —— 量的是 a 的绿来自这一笔。
        return {"checked": True, "written": True, "already": False,
                "path_group": 2, "path": str(path), "refused": "", "why": ""}

    monkeypatch.setattr(_OpenPolishCopy, "_register_polish_path", _fake_register)
    opened = b.open_polish_copy(statement_id=sid)
    assert opened.get("ok") is True, opened
    cp = str(opened.get("path") or "")
    assert cp
    after = dict(_row(st, sid).get("manuscripts") or {})
    assert after == before, ("反真空前提崩了：桩没挡住登记", after)
    assert MP.path_reading(st, st.root, statement_id=sid).get("count") == 1

    got = _review(st, sid, cp, tag="t-pp-c-000002")
    assert got.get("checked") is False, (
        "没登记新路径，副本却审过了 ⇒ 这条反真空量不到登记那一笔：", got)
    assert got.get("kind") == "statement_manuscript_mismatch", got
    assert got.get("reason") == "statement_manuscript_mismatch", got
    assert _signed(st, cp, P1)["signed"] is False, "被拒之后副本上还落了签 ⇒ 这一格没在挡"


# ====================================================================== d 老工作区
def test_d_an_old_workspace_with_one_path_is_not_disturbed(
        tmp_path: pathlib.Path) -> None:
    """④ 老工作区（只有 1 条路径）不受影响：路径数仍是 1、第 1 条照旧能审能签。"""
    st, _b, sid = _scene(tmp_path)
    row = _row(st, sid)
    assert dict(row.get("manuscripts") or {}) == {"1": REL1}, row.get("manuscripts")
    assert MP.path_reading(st, st.root, statement_id=sid).get("count") == 1

    got = _review(st, sid, REL1, tag="t-pp-d-000001")
    assert got.get("checked") is True, got
    assert str(got.get("kind") or "") != "statement_manuscript_mismatch", got
    block = _signed(st, REL1, P1)
    assert block["signed"] is True, block["block"]
    doc = _sign_doc(st, P1)
    assert str(doc.get("artifact_path") or "") == REL1, doc.get("artifact_path")
    assert not doc.get("superseded_carriers"), (
        "老工作区（只有一份稿）不该出现「换载体」的审计格：", doc.get("superseded_carriers"))


# ====================================================================== e 号不重复
def test_e_a_second_copy_gets_the_next_free_number(tmp_path: pathlib.Path) -> None:
    """⑤ 同一条命题连开两份副本：第二份拿第 3 条路径号（号只由已占路径回答）。"""
    st, b, sid = _scene(tmp_path)
    one = b.open_polish_copy(statement_id=sid)
    assert one.get("ok") is True, one
    two = b.open_polish_copy(statement_id=sid)
    assert two.get("ok") is True, two
    assert int(one.get("path_group") or 0) == 2, one
    assert int(two.get("path_group") or 0) == 3, two
    row = _row(st, sid)
    assert dict(row.get("manuscripts") or {}) == {
        "1": REL1, "2": str(one.get("path")), "3": str(two.get("path"))}, row.get("manuscripts")
    assert MP.path_reading(st, st.root, statement_id=sid).get("count") == 3


# ====================================================== f 副本不能当源稿再复制
def test_f_a_prior_polish_copy_is_not_taken_as_the_source_of_a_new_copy(
        tmp_path: pathlib.Path) -> None:
    """2026-12-22 真机 000326×89 根因：守卫排除副本，开稿口却拿已开副本当源稿。"""
    from agentflow import conductor as CND
    from agentflow import schema as S

    st, b, sid = _scene(tmp_path)
    with st.tx("tasks", actor="fixture") as tx:
        tx.upsert("tasks", S.Task(
            task_id="t-000201", role="B", action="run", called_by="M",
            status="running", input_key="B.run", started_at=S.now_iso(),
            instance="B1").to_dict())
    assert _review(st, sid, REL1, tag="t-pp-f-000001").get("checked") is True
    with CND.calling_as("t-000201", "B", instance="B1"):
        one = b.open_polish_copy(statement_id=sid)
    assert one.get("ok") is True, one
    cp = str(one.get("path") or "")
    assert _review(st, sid, cp, tag="t-pp-f-000002").get("checked") is True
    ing = b.ingest_manuscript(manuscript=cp, target_stmt_id=sid, mode="apply",
                              cells=("proof_text",), path_group=2)
    assert ing.get("ok") is True, ing
    row = _row(st, sid)
    assert int(row.get("proof_no") or 0) == 2, row
    assert str((row.get("manuscripts") or {}).get("2") or "") == cp, row.get("manuscripts")
    picked = b._polish_source(st.root, sid, {})
    assert picked.get("found") is True, picked
    assert str(picked.get("path") or "") != cp, (
        "开稿口把已开的优化副本当成了源稿（会形成副本套副本）", picked)
