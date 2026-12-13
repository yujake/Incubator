# -*- coding: utf-8 -*-
"""D6 判据（成对）：b-register 义务「创建即两轴空」的四条修法。

## 缺陷（取证报告 `temp/unownedwhy/REPORT.md`，勿重查）

R1 义务正文不写收件人 / R2 `statements.created_by` 是死格（角色级，实例级 0 行）/
R3 扫盘把稿号当 `statement_id` 传（即便修好 R2 也会指错人）/ R6 扫盘不叫醒。

## 五条判据（每条都成对：绿的那一条要能指到被摘掉的那一步）

| # | 判据 | 反真空（红） |
|---|---|---|
| ① | 义务创建时带实例码 ⇒ 收件人可读（正文两格 + 板项行地址） | ③ |
| ② | 老义务（正文没有收件人两格）⇒ 显式 `unknown`，不是 `unowned` | ②b 新义务按角色地址 ⇒ 仍是 `unowned`（证明两种形态分得开） |
| ③ | 摘掉「创建时写码」（`_writer_identity_cells` 返回空码）⇒ ① 的收件人又读空 | —— |
| ④ | 稿号 ≠ 命题号时归属正确（稿 000005 归命题 000071；扫盘按命题 000071 的登记实例投递） | ⑤ |
| ⑤ | 把 `_manuscript_owner_row` 换回稿号 ⇒ ④ 红 | —— |
| ⑥ | R6：扫盘按收件实例叫醒；叫不动时逐条给"为什么没叫"（已销号 / 无 loop） | —— |

边界：全部 tmp 工作区、零真实模型调用、不碰 `projects/`。
"""
from __future__ import annotations

import pathlib

import pytest

from agentflow import obligations as OBL
from agentflow import proofregistry as PR
from agentflow import secretary as SEC
from agentflow import store as ST
from agentflow import vsigns as VS
from agentflow.conductor import Conductor
from agentflow.secretary import Secretary
from agentflow.tools.conductor_tools import conductor_for

TS = "2026-12-10T10:00:00+08:00"
PARENT = "t-root"
SID = "000071"                      # 命题号
MID = "000005"                      # 稿号（≠ 命题号，D6 / R3 的现场）
REL = f"manuscripts/F/f-proof-{MID}.md"
PROOF = ("1. 取 ε>0，按定义逐点验证（夹具）：对任意 x,y，|x-y|<δ ⇒ |f(x)-f(y)|<ε。\n"
         "2. 第 1 步只依赖 ε ⇒ 一致连续。")
SHA = PR.proof_sha(PROOF)


# ---------------------------------------------------------------- 夹具
def _ws(tmp_path: pathlib.Path) -> ST.Store:
    st = ST.Store(tmp_path / "ws")
    st.init()
    conductor_for(st)
    (pathlib.Path(st.root) / "manuscripts" / "F").mkdir(parents=True, exist_ok=True)
    return st


def _b_task(st: ST.Store, *, name: str, status: str = "running") -> str:
    """一个 B 实例：台账行 + 父名册登记（出生号 = 这一号）。返回台账号。"""
    cond = conductor_for(st)
    tid = Conductor._write_new_row(cond, {
        "task_id": "", "role": "B", "action": "", "called_by": "M",
        "parent_task_id": PARENT, "depth": 2, "input_key": f"@t:B:{name}:{status}",
        "status": status, "outcome": "ok" if status == "done" else None,
        "refusal_reason": None, "instance": name, "detail": "夹具",
        "error": None, "started_at": TS,
        "ended_at": TS if status == "done" else None,
        "tokens": 0, "usd": 0.0, "artifacts": [], "inputs": [],
    }, note="probe:d6")
    if cond.roster_sink is None and cond.secretary is None:
        cond.roster_sink = SEC.Secretary("M", root=st.root, store=st, enable_model=False)
    reg = cond._register_roster(task_id=tid, role="B", owner=PARENT,
                                meta={"name": name, "brief": f"夹具：{name}",
                                      "task": "夹具：收录一份稿"})
    assert str(reg.get("state") or "") == "written", reg
    return tid


def _secretary(st: ST.Store, *, code: str, name: str) -> Secretary:
    sec = Secretary("B", root=st.root, store=st, instance=name, enable_model=False)
    sec.bind_task(code, mark_alive=False)
    return sec


def _concept(st: ST.Store, sec: Secretary, *, label: str = "夹具概念") -> str:
    """经真秘书写一行 `statements`（概念：没有正文闸；判据只看写者两格）。"""
    got = sec.record_statement({"kind": "concept", "label": label,
                                "statement_full": "夹具：这一条概念的良定义。",
                                "origin": "own_result", "self_authored": True,
                                "quote_verified": None,
                                "quote_reason": "夹具：自产概念"}, role="B")
    assert got.get("created") and got.get("checked"), got
    return str(got.get("stmt_id") or "")


def _statement_row(st: ST.Store, *, sid: str = SID, mid: str = MID,
                   rel: str = REL, created_by: str = "",
                   proof_text: str = "") -> None:
    """一行在册命题：稿已收进它名下，但那一份证明还没入库（`gap=True`）。"""
    row = {"stmt_id": sid, "origin": "own_result", "kind": "theorem",
           "label": f"夹具命题 {sid}", "statement_full": "夹具命题",
           "statement_text": "夹具命题", "proof_text": proof_text,
           "manuscript_id": mid, "manuscripts": {"1": rel},
           "evidence_kind": "heuristic", "status": "active",
           "quote_verified": None, "quote_reason": "夹具：还没有收录证明正文",
           "created_at": TS, "created_by": created_by, "bits": {}}
    with st.tx("statements", actor="test") as tx:
        tx.upsert("statements", row)


def _signed_manuscript(st: ST.Store, *, rel: str = REL) -> None:
    path = pathlib.Path(st.root) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("# F 的证明手稿\n\n- 计划：0000 · 子目标：S3\n\n"
                    f"## 命题\n\n夹具命题\n\n## 证明\n\n{PROOF}\n",
                    encoding="utf-8", newline="\n")
    got = VS.write_manuscript_sign(st.root, rel, proof_sha=SHA, streak=3, need=3,
                                   at=TS, ledger="verifications/000000.jsonl#v-000001")
    assert got.get("written") or got.get("idempotent"), got


def _duty(st: ST.Store) -> dict:
    rows = [dict(r) for r in st.rows("tasks")
            if str(r.get("input_key") or "").startswith(OBL.REGISTER_PREFIX)]
    assert rows, [r.get("input_key") for r in st.rows("tasks")]
    return rows[-1]


# ============================================================ ① 创建时带实例码 ⇒ 收件人可读
def test_1_an_obligation_created_with_an_instance_code_has_a_readable_recipient(tmp_path):
    st = _ws(tmp_path)
    code = _b_task(st, name="B1")
    sid = _concept(st, _secretary(st, code=code, name="B1"))
    got = OBL.ensure_registration(
        store=st, root=st.root, label=f"{sid}#p1", proof_sha=SHA,
        skip_gap=True, called_by="V", wake=False)
    assert got["state"] == "opened", got
    item = _duty(st)
    # 板项行：地址那一轴有值（不是两轴空）
    assert str(item.get("instance") or "") == "B1", item
    assert str(item.get("parent_task_id") or "") == code, item
    assert got.get("owner_instance_code") == code, got
    # 正文：身份与地址分开两格，且读得出来
    cells = OBL.recipient_cells_of(item.get("detail"))
    assert cells["state"] == "addressed", cells
    assert cells["instance_code"] == code, cells
    assert cells["address"] == "B1", cells


# ============================================================ ② 老义务 ⇒ unknown（不是 unowned）
def test_2_an_old_obligation_without_the_cells_reads_unknown_not_unowned(tmp_path):
    st = _ws(tmp_path)
    cond = conductor_for(st)
    # 改前开的那一种：正文只有稿/号/sha/时刻，没有收件人两格。
    old_id = cond.open_item(
        kind="notice", role="B", expects="work", action="notice",
        summary="待收录：000003#p1", called_by="obligations.sweep",
        parent_task_id=None, depth=1,
        input_key=OBL.register_key(f"{MID}#p1", SHA))
    cond.set_item_detail(old_id, "这是一条必须收录的义务，不是通知："
                                "`manuscripts/F/f-proof-000003.md` 上有成立的 V 签。")
    old = next(dict(r) for r in st.rows("tasks") if r["task_id"] == old_id)
    cells = OBL.recipient_cells_of(old.get("detail"))
    assert cells["state"] == "unknown", cells
    assert "不是「没人收」" in str(cells.get("why")), cells
    digest = OBL.registration_digest(st.root, st)
    assert digest["open"] == 1, digest
    assert digest["unknown"] == 1 and digest["unowned"] == 0, digest
    assert digest["rows"][0]["recipient_state"] == "unknown", digest["rows"][0]
    # ②b 负控：新义务（两格在、都写着没有收件实例）仍然是 `unowned` —— 两种形态分得开。
    _statement_row(st, created_by="")          # 没有登记实例 ⇒ 按角色地址
    got = OBL.ensure_registration(
        store=st, root=st.root, label=f"{SID}#p1", proof_sha=SHA,
        manuscript=REL, skip_gap=True, called_by="V", wake=False)
    assert got["state"] == "opened", got
    new_id = str(got["item_id"])
    new = next(dict(r) for r in st.rows("tasks") if r["task_id"] == new_id)
    new_cells = OBL.recipient_cells_of(new.get("detail"))
    assert new_cells["present"] is True and new_cells["state"] == "unowned", new_cells
    digest2 = OBL.registration_digest(st.root, st)
    assert digest2["unknown"] == 1 and digest2["unowned"] == 1, digest2


# ============================================================ ③ 摘掉创建时写码 ⇒ ① 红
def test_3_removing_the_creation_time_code_makes_the_recipient_empty_again(
        tmp_path, monkeypatch):
    """反真空：写侧不再写实例码（`_writer_identity_cells` 返回空码）⇒ 收件人读空。"""
    st = _ws(tmp_path)
    code = _b_task(st, name="B1")
    monkeypatch.setattr(
        SEC.StatementMixin, "_writer_identity_cells",
        lambda self: {"checked": False, "instance_code": "",
                      "role_actor": f"secretary-{self.role}",
                      "why": "反真空：创建时写码被摘掉"})
    sec = _secretary(st, code=code, name="B1")
    sid = _concept(st, sec)
    # 写侧真的没有码：created_by 退回事务 actor（角色 / 实例名，不是编码）。
    row = next(dict(r) for r in st.rows("statements") if r["stmt_id"] == sid)
    assert row["created_by"] != code, row
    got = OBL.ensure_registration(
        store=st, root=st.root, label=f"{sid}#p1", proof_sha=SHA,
        skip_gap=True, called_by="V", wake=False)
    item = _duty(st)
    cells = OBL.recipient_cells_of(item.get("detail"))
    # ① 的两条断言在注入下全数落空 —— 这就是「① 的绿来自创建时写码」的直接证据。
    assert cells["state"] != "addressed", cells
    assert cells["instance_code"] == "", cells
    assert str(item.get("instance") or "") == "", item
    assert got.get("owner_instance_code") == "", got


# ============================================================ ④ 稿号 ≠ 命题号 ⇒ 归属正确
def test_4_the_sweep_maps_the_manuscript_number_to_the_owning_statement(tmp_path):
    st = _ws(tmp_path)
    code = _b_task(st, name="B1")
    _signed_manuscript(st)
    _statement_row(st, created_by=code)        # 稿 000005 归命题 000071
    got = OBL.sweep_registrations(store=st, root=st.root, wake=False)
    assert got["checked"] is True and len(got["opened"]) == 1, got
    item = _duty(st)
    # 键仍然按稿号（幂等键的语义不变），而收件人按命题 000071 的登记实例。
    assert str(item.get("input_key") or "").startswith(
        OBL.register_key(f"{MID}#p1", SHA)), item
    assert str(item.get("instance") or "") == "B1", item
    cells = OBL.recipient_cells_of(item.get("detail"))
    assert cells["instance_code"] == code, cells
    assert cells["address"] == "B1", cells


def test_5_replacing_the_owner_mapping_with_the_manuscript_number_turns_4_red(
        tmp_path, monkeypatch):
    """反真空：把 `_manuscript_owner_row` 换回「稿号就是命题号」⇒ ④ 的归属红。"""
    st = _ws(tmp_path)
    code = _b_task(st, name="B1")
    _signed_manuscript(st)
    _statement_row(st, created_by=code)

    def _wrong(*, store=None, rel="", manuscript_id="", proof_sha=""):
        # 改前那一格：拿稿号当命题号（`obligations.py:1646` 的老形态）。
        # 2026-12-13（R2a）之后 `sweep_registrations` 不再传裸稿号，所以这一支的
        # "降级"由 `manuscript_id or MID` 显式重放（MID 就是稿号）。
        return {"checked": True, "found": True, "stmt_id": str(manuscript_id or MID),
                "status": "active", "why": "反真空：把归属映射换回稿号"}

    monkeypatch.setattr(OBL, "_manuscript_owner_row", _wrong)
    got = OBL.sweep_registrations(store=st, root=st.root, wake=False)
    assert got["checked"] is True and len(got["opened"]) == 1, got
    item = _duty(st)
    cells = OBL.recipient_cells_of(item.get("detail"))
    # 同号的「命题 000005」不存在 ⇒ 没有登记实例：收件人读空（④ 的断言在注入下红）。
    assert cells["state"] != "addressed", cells
    assert str(item.get("instance") or "") == "", item
    assert str(item.get("input_key") or "").startswith(
        OBL.register_key(f"{MID}#p1", SHA)), item
    assert code  # 实例码本身是存在的（红来自映射，不来自夹具）


# ============================================================ ⑥ R6：扫盘按收件实例叫醒
def test_6_the_sweep_wakes_the_recipient_instance_by_its_code(tmp_path):
    st = _ws(tmp_path)
    code = _b_task(st, name="B1", status="done")     # 静默未销号：可以同号继续
    _signed_manuscript(st)
    _statement_row(st, created_by=code)
    cond = conductor_for(st)
    woke: list[dict] = []
    cond.resume_runner = lambda task_id, **kw: (
        woke.append({"task_id": task_id, **kw})
        or {"started": True, "task_id": task_id, "reason": "夹具：同号继续"})
    got = OBL.sweep_registrations(store=st, root=st.root, wake=True)
    assert got["checked"] is True and len(got["opened"]) == 1, got
    assert got["wake"], got
    one = dict(got["wake"][0])
    assert one["state"] == "woken", one
    assert one["task_id"] == code, one
    assert one["statement_id"] == SID, one
    assert [w["task_id"] for w in woke] == [code], woke
    # 板项也按实例地址投给同一个实例。
    item = _duty(st)
    assert str(item.get("instance") or "") == "B1", item


def test_6b_without_a_loop_the_sweep_says_why_it_did_not_wake(tmp_path):
    """R6 的另一半：叫不动时逐条给理由（这一档是「无 loop」，不是「没义务」）。"""
    st = _ws(tmp_path)
    code = _b_task(st, name="B1", status="done")
    _signed_manuscript(st)
    _statement_row(st, created_by=code)
    got = OBL.sweep_registrations(store=st, root=st.root, wake=True)  # 没接 resume_runner
    one = dict(got["wake"][0])
    assert one["state"] == "attached", one
    assert "执行侧" in str(one["reason"]), one
    assert "义务仍按实例地址留在板上" in str(one["reason"]), one
    assert code


if __name__ == "__main__":
    raise pytest.main([__file__, "-q"])
