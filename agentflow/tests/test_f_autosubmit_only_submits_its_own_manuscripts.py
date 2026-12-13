# -*- coding: utf-8 -*-
"""判据：F 收工自动提交只记「本 task 写过的稿」（2026-12-09）。

## 现场（`temp/probe-duplicate-reviewer/REPORT.md` §4.4）

`agent_f/autosubmit.py` 扫的是全部已签候选（`_DL.submission_candidates(root)`），
不按写者过滤 ⇒ `tasks.artifacts` 的 `mss:` 记号把稿记到错的 task：
`t-001020` 那一行记着 `mss:f-proof-000014`，而写这份稿的是 `t-000989`；
`t-000131` 的行里有 `000004`（写者是 `t-000178`），`t-000178` 的行里有 `000002`
（写者是 `t-000131`）。盘上于是有两套"这份稿归谁"的读数，事后无法从一张表读出来。

## 这一组守什么

| # | 造什么 | 期望 |
|---|---|---|
| a | 已签稿的写者是另一条 task | 不提交；`still_unsubmitted` 说 `other_writer` 并点名写者 task；本行 `artifacts` 一个字节不写 |
| b | 已签稿的写者就是本 task | 提交（`mss:` 记号落进本行） |
| c | 已签稿没有写者指向（旧盘 / 手写稿） | 照旧提交（不误伤） |
| d | 反真空：把写者读数摘成"没有写者" | a 的正控必红（过滤是这一格承重的） |
"""
from __future__ import annotations

import pathlib

import pytest

from agentflow import conductor as CND
from agentflow import depsection as DS
from agentflow import manuscriptids as MID
from agentflow import manuscriptown as MO
from agentflow import proofregistry as PR
from agentflow import schema as S
from agentflow import verifications as VR
from agentflow import vsigns as VS
from agentflow.agent_f import autosubmit as AS
from agentflow.store import Store

FULL = "设 f 在 [0,1] 上连续；则 f 在该区间上一致连续。"
BODY = ("1. 取 δ=ε：对任意 x,y∈[0,1]，|x-y|<δ ⇒ |f(x)-f(y)|<ε。\n"
        "2. 第 1 步的 δ 只依赖 ε、不依赖点 ⇒ 按定义即一致连续。")
ME = "t-000001"
WRITER = "t-000178"


def _ws(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    return st


def _task(st: Store, *, task_id: str = ME) -> None:
    row = S.Task(task_id=task_id, role="F", action="step", called_by="M",
                 depth=1, status="running", started_at=S.now_iso(),
                 input_key="autosubmit-writer-fixture")
    row.validate()
    with st.tx("tasks", actor="fixture") as tx:
        tx.upsert("tasks", row.to_dict())


def _signed_manuscript(st: Store, mid: str = "000000") -> str:
    """落一份已签的 F 稿（三行 pending 台账 + 一份签文件；零模型）。"""
    body = BODY + f"\n3. 稿 {mid} 的收尾标记。"
    rel = f"manuscripts/F/f-proof-{mid}.md"
    path = pathlib.Path(st.root) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    text = ("# F 的证明手稿：一致连续\n\n"
            "- 依赖面洗稿：已洗=true；执行者=secretary:F\n\n"
            f"## 命题\n\n{FULL}\n\n## 证明\n\n{body}\n\n"
            + DS.render_dependency_section([]))
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    rows = [VR.record_pending_sign(
        st.root, proof_text=body, verdict={"verdict": "成立", "findings": []},
        verifier="agent-V", object_path=rel,
        secretary_judge={"checked": True, "axis": "clean", "decision": "没问题",
                         "reason": "夹具：clean"}, manuscript="", legacy_inline=True) for _ in range(3)]
    key = str(rows[0].get("object_sha256") or rows[0].get("proof_sha256") or "")
    passes = [{"verification_id": r["verification_id"], "at": r["at"],
               "proof_sha256": r["proof_sha256"]} for r in rows]
    wrote = VS.issue(st.root, artifact_sha=PR.proof_sha(text), streak=3, need=3,
                     artifact_path=rel,
                     ledger=(f"verifications/pending/{key}.jsonl"
                             f"#{rows[-1]['verification_id']}"),
                     statement_id="", passes=passes, by="secretary:F")
    assert wrote.get("written") is True, wrote
    return rel


def _close(st: Store, *, task_id: str = ME) -> dict:
    with CND.calling_as(task_id, "F", parent_task_id="t-000000", parent_role="M"):
        return AS.auto_submit_signed(store=st, root=st.root, plan_id="0000",
                                     stamp=S.now_iso())


def _artifacts(st: Store, task_id: str = ME) -> list[str]:
    row = next(dict(r) for r in st.rows("tasks")
               if str(r.get("task_id")) == task_id)
    return [str(x) for x in (row.get("artifacts") or ())]


def _still(out: dict) -> dict[str, dict]:
    return {str(x.get("manuscript_id")): dict(x)
            for x in (out.get("still_unsubmitted") or [])}


# ============================================================ a：写者是另一条 task
def test_a_a_manuscript_written_by_another_task_is_not_submitted(
        tmp_path: pathlib.Path) -> None:
    """正控：稿归 t-000178，本趟是 t-000001 ⇒ 不记进本行。"""
    st = _ws(tmp_path)
    _task(st)
    rel = _signed_manuscript(st)
    claimed = MID.claim_for_write(st.root, rel, owner="agent-F-F2", task_id=WRITER,
                        instance_code=WRITER)
    assert claimed["state"] == "free", claimed

    out = _close(st)

    assert out.get("checked") is True, out
    assert out.get("auto_submitted") == [], out
    assert out.get("auto_submitted_count") == 0, out
    still = _still(out)
    assert still["000000"]["state"] == "other_writer", still
    assert still["000000"]["writer_instance_code"] == WRITER, still
    assert still["000000"]["writer_task_id"] == WRITER, still
    assert WRITER in str(still["000000"]["why"]), still["000000"]["why"]
    assert _artifacts(st) == [], "别人的稿被记进了本行的 artifacts"


# ============================================================ b：写者就是本 task
def test_b_the_task_that_wrote_it_submits_it(tmp_path: pathlib.Path) -> None:
    st = _ws(tmp_path)
    _task(st)
    rel = _signed_manuscript(st)
    MID.claim_for_write(st.root, rel, owner="agent-F-F2", task_id=ME,
                        instance_code=ME)

    out = _close(st)

    assert out.get("auto_submitted_count") == 1, out
    assert [x.get("manuscript_id") for x in out["auto_submitted"]] == ["000000"], out
    assert any(str(x).startswith("mss:f-proof-000000") for x in _artifacts(st)), _artifacts(st)


# ============================================================ c：没有写者指向
def test_c_a_manuscript_without_a_writer_record_is_still_submitted(
        tmp_path: pathlib.Path) -> None:
    """旧盘 / 手写稿（没有写者登记）照旧提交 —— 不把"查不出"折成"不是我的"。"""
    st = _ws(tmp_path)
    _task(st)
    _signed_manuscript(st)

    out = _close(st)

    assert out.get("auto_submitted_count") == 1, out
    assert _artifacts(st), "没有写者指向的已签稿被当成别人的稿挡住了"


# ============================================================ d：反真空
def test_d_anti_vacuum_without_the_writer_reading_the_other_task_gets_it(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """反真空：摘掉写者读数 ⇒ a 的正控必红（本行记上了别人的稿）。"""
    st = _ws(tmp_path)
    _task(st)
    rel = _signed_manuscript(st)
    MID.claim_for_write(st.root, rel, owner="agent-F-F2", task_id=WRITER,
                        instance_code=WRITER)

    monkeypatch.setattr(MO, "writer_task_reading",
                        lambda root, rel: {"checked": True, "rel": str(rel),
                                           "task_id": "", "owner": "", "instance": "",
                                           "source": "", "identity_conflict": "",
                                           "why": "打桩：没有写者指向"})
    out = _close(st)
    assert out.get("auto_submitted_count") == 1, ("摘掉写者读数之后仍然没提交 —— 反真空不成立", out)
    assert _artifacts(st), "摘掉写者读数之后 artifacts 仍为空"
