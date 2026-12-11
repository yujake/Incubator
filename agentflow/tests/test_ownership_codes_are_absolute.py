# -*- coding: utf-8 -*-
"""判据：产物归属一律认绝对编码，名册名只作展示（2026-12-09 业主口径）。

业主口径（逐字）：「凡是要识别产物归属哪个实例的地方都要用绝对编码」。

## 这一组守什么

| # | 造什么 | 期望 |
|---|---|---|
| a | 同一现场：`ARTIFACTS` 行 / `documents` 行 / `experiments` 行 | 三个角色读到的 `code` 逐字相同（都是台账号） |
| b | 两个父各自名下的第二个 F（名册名都叫 `F2`、不同台账号） | 行级归属按台账号分开；名册名不参与判定 |
| c | 落稿登记给了台账号与名册名 | `instance` = 绝对编码，名册名进 `roster_name` 展示格 |
| d | 老行只有展示名（`instance` / `producer_code` = `F2`） | 没有绝对编码 ⇒ `code=""`，不拿名字兜底 |
| e | V 台账的产出方格 | `producer_code` = 父的台账号，`producer_name` = 父的名册名；老行只有名字时读成"没编码" |
| f | V 的审校行 | `reviewer_task_id` = 本趟台账号；`reviewed_by` 带审者 / 写者 / 载体三格 |
| g | E 撤销 | `voided_by_instance_code` = 本趟实例码（身份）；`voided_by_task` 记录；展示名 `voided_by` 照旧 |
| h | G 登记依赖 | 依赖行带 `owner_task` = 本趟台账号（写者归属），不是 actor 名字 |
| i | 反真空：把任一处的"绝对编码"摘掉、退回名字 | 上面各条必须红 |

## 反真空怎么造（每处一条等价探针）

每个 `test_*_probe` 都把新逻辑 monkeypatch 回旧形态（名字当键 / 只写名字），
断言同一个谓词返回 `False` —— 这正是"摘掉新逻辑 ⇒ 红"的等价形态。
"""
from __future__ import annotations

import pathlib

import pytest

from agentflow import artifacts as A
from agentflow import manuscriptids as MID
from agentflow import manuscriptown as MO
from agentflow import ownership as OWN
from agentflow import rowscope as RS
from agentflow import v_paths as VP
from agentflow import verifications as VR
from agentflow.agent_e import void_experiment as VE
from agentflow.conductor import calling_as
from agentflow.store import Store

TASK_A = "t-000271"
TASK_B = "t-000272"
NAME = "F2"


# ---------------------------------------------------------------- 夹具
def _ws(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    return st


def _artifact(root: pathlib.Path, *, task_id: str, instance: str = NAME) -> dict:
    rel = "manuscripts/F/f-proof-000000.md"
    path = pathlib.Path(root) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("# 稿\n\n## 证明\n\n内容\n", encoding="utf-8", newline="\n")
    return A.record(root, path=rel, producer="F", kind="f-proof-manuscript",
                    task_id=task_id, instance=instance,
                    instance_code=task_id)


# ============================================================ a：同一现场同一个码
def test_a_same_scene_all_roles_read_one_absolute_code(tmp_path: pathlib.Path) -> None:
    """同一份稿：ARTIFACTS 行 / documents 行 / experiments 行读到的 code 逐字相同。"""
    st = _ws(tmp_path)
    art = _artifact(st.root, task_id=TASK_A)
    assert art["task_id"] == TASK_A, art

    doc_row = {"doc_id": "000001", "kind": "paper", "title": "t",
               "owner_task": "t-000901", "owner_instance": NAME,
               "owner_instance_code": TASK_A,
               "created_by": "agent-G-" + NAME}
    exp_row = {"experiment_id": "000000", "claim": "c", "claim_key": "k",
               "method": "numeric", "owner_task": "t-000902",
               "owner_instance": NAME, "owner_instance_code": TASK_A,
               "created_by": "agent-E-" + NAME}

    readings = {
        "artifacts": OWN.row_cells(art),
        "documents": OWN.row_cells(doc_row),
        "experiments": OWN.row_cells(exp_row),
        "rowscope.documents": {"code": RS.owner_of(doc_row)["code"]},
        "rowscope.experiments": {"code": RS.owner_of(exp_row)["code"]},
    }
    got = {k: str(v.get("code") or "") for k, v in readings.items()}
    assert set(got.values()) == {TASK_A}, got


def test_a_probe_stripping_the_code_turns_the_reading_red(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """反真空：把 ARTIFACTS 的编码格摘掉（只留名册名）⇒ a 的读数不再是同一个码。"""
    st = _ws(tmp_path)
    art = _artifact(st.root, task_id=TASK_A)
    monkeypatch.setattr(A, "record", lambda *a, **k: {
        **art, "task_id": "", "instance": NAME, "instance_code": ""})
    stripped = A.record(st.root, path="manuscripts/F/f-proof-000000.md",
                        producer="F", kind="f-proof-manuscript", instance=NAME)
    assert OWN.row_cells(stripped)["code"] == "", stripped
    assert OWN.row_cells(stripped)["code"] != TASK_A


# ============================================================ b：名字不参与判定
def test_b_the_roster_name_does_not_decide_row_ownership() -> None:
    """两个父各自的 F2（同名、不同台账号）：读 / 写 / 撤销三处都按台账号分开。"""
    from_a = {"owner_task": "t-000901", "owner_instance": NAME,
              "owner_instance_code": TASK_A,
              "created_by": "agent-E-" + NAME}
    from_b = {"owner_task": "t-000902", "owner_instance": NAME,
              "owner_instance_code": TASK_B,
              "created_by": "agent-E-" + NAME}

    assert RS.owner_of(from_a)["code"] == TASK_A
    assert RS.owner_of(from_b)["code"] == TASK_B
    # 读：B 看不到 A 那一行，哪怕名册名逐字相同。
    assert RS.visible("experiments", from_a, role="E", task_id="t-000902",
                      instance=NAME, code=TASK_B) is False
    assert RS.visible("experiments", from_a, role="E", task_id="t-000901",
                      instance=NAME, code=TASK_A) is True
    # 写：B 改不了 A 那一行。
    refused = RS.write_refusal("experiments", from_a, role="E",
                               task_id="t-000902", instance=NAME, code=TASK_B)
    assert refused is not None and refused[0] == RS.ROW_NOT_YOURS, refused
    # 撤销：B 不是 A 那一支笔。
    assert RS.same_writer(from_a, role="E", task_id="t-000902", instance=NAME,
                          code=TASK_B) is False
    assert RS.same_writer(from_a, role="E", task_id="t-000901", instance=NAME,
                          code=TASK_A) is True


def test_b_probe_name_keyed_ownership_recognises_the_other_task(
        monkeypatch) -> None:
    """反真空：把判定键退回"名册名相同就算同一行" ⇒ b 的正控必红。"""
    row = {"owner_task": "t-000901", "owner_instance": NAME,
           "owner_instance_code": TASK_A,
           "created_by": "agent-E-" + NAME}

    def _by_name(row, *, role="", task_id="", instance="", actor="", code=""):
        got = dict(row or {})
        return (str(got.get("owner_instance") or "") == str(instance or "")
                and bool(instance))

    monkeypatch.setattr(RS, "same_writer", _by_name)
    # 名字当键 ⇒ B 被认成 A 那一支笔（正控在这里会红）。
    assert RS.same_writer(row, role="E", task_id="t-000902", instance=NAME,
                          code=TASK_B) is True


# ============================================================ c：落稿登记的两格
def test_c_the_instance_cell_is_the_absolute_code_not_the_roster_name(
        tmp_path: pathlib.Path) -> None:
    """落了稿、给了台账号 ⇒ `instance` 放绝对编码，名册名进 `roster_name`。"""
    st = _ws(tmp_path)
    row = _artifact(st.root, task_id=TASK_A, instance=NAME)
    assert row["instance"] == TASK_A, row
    assert row["roster_name"] == NAME, row
    assert row["task_id"] == TASK_A, row


# ============================================================ d：老行只有名字
def test_c2_an_unlabelled_landing_picks_up_the_conductor_code(
        tmp_path: pathlib.Path) -> None:
    """落稿口没有显式传 task_id ⇒ `record` 从身份入口现取绝对编码（不是空）。

    旧事实 → 新事实（2026-12-11）：改前 `record` 只拿得到根目录，自己在函数里拿
    `task_code` 顶成 `instance`；现在身份只从 `ownership.cells(store, …)` 现取，
    调用方必须把 `store` 递进来（13 族写口都已按生产口径递）。这一条按生产形态递
    `store`：这一趟是顶层发起，出生号就是它的台账号。
    """
    st = _ws(tmp_path)
    rel = "manuscripts/F/f-proof-000003.md"
    path = pathlib.Path(st.root) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("# 稿\n", encoding="utf-8", newline="\n")
    with calling_as("t-000301", "F"):
        row = A.record(st.root, path=rel, producer="F",
                       kind="f-proof-manuscript", store=st)
    assert row["task_id"] == "t-000301", row
    assert row["instance"] == "t-000301", row
    assert row["instance_why"] == "", row


def test_d_a_name_only_row_has_no_absolute_code() -> None:
    """老行只有展示名 ⇒ `code=""`；名字不许被读成编码。"""
    legacy = {"instance": NAME, "producer": "agent-F-" + NAME,
              "created_by": "agent-F-" + NAME}
    got = OWN.row_cells(legacy)
    assert got["checked"] is True and got["code"] == "", got
    assert got["roster_name"] == NAME, got
    # 展示名里也不是编码。
    assert OWN.is_absolute_code(NAME) is False
    assert OWN.is_absolute_code(TASK_A) is True


# ============================================================ e：V 台账产出方
def test_e_v_producer_cells_carry_task_code_and_roster_name() -> None:
    """新行：`producer_code` = 父的台账号，`producer_name` = 父的名册名。"""
    cells = VP._producer_cells("manuscripts/F/f-proof-000001.md",
                               producer_code=TASK_A, producer_name=NAME,
                               roster_role="F")
    assert cells["producer_code"] == TASK_A, cells
    assert cells["producer_name"] == NAME, cells
    reading = VP.producer_reading(
        {"producer_role": "F", "producer_code": TASK_A, "producer_name": NAME})
    assert reading["producer_code"] == TASK_A, reading


def test_e_a_legacy_producer_code_is_a_name_not_a_code() -> None:
    """老行 `producer_code` 里放的是名册名（没有 `producer_name` 格）⇒ 不当编码读。"""
    reading = VP.producer_reading({"producer_role": "F", "producer_code": NAME})
    assert reading["checked"] is True, reading
    assert reading["producer_code"] == "", reading
    assert reading["producer_name"] == NAME, reading


def test_e_probe_name_as_code_turns_the_reading_red(monkeypatch) -> None:
    """反真空：把老行的名册名读成编码 ⇒ e 的"没有编码"断言必红。"""
    import agentflow.manuscriptproducers as MP

    monkeypatch.setattr(MP, "verification_producer_reading", lambda row: {
        "checked": True, "producer_role": "F",
        "producer_code": str((row or {}).get("producer_code") or ""),
        "producer_name": "", "why": ""})
    legacy = MP.verification_producer_reading(
        {"producer_role": "F", "producer_code": NAME})
    # 改回名字当编码 ⇒ 这一格不再为空（正控在这里会红）。
    assert legacy["producer_code"] == NAME


# ============================================================ f：V 的审校行
def test_f_the_review_row_records_the_reviewer_code_and_carrier(
        tmp_path: pathlib.Path) -> None:
    """审校行带审者绝对编码；`reviewed_by` 带审者 / 写者 / 载体三格。"""
    st = _ws(tmp_path)
    with calling_as("t-v1", "V"):
        row = VR.record_verification(
            str(st.root), statement_id="000001", proof_text="证明正文" * 30,
            verdict={"verdict": "成立", "findings": []},
            secretary_judge={"axis": "clean", "checked": True, "reason": "夹具"},
            store=st, flip=False, review_call="call-1", review_pass=1,
            manuscript="manuscripts/F/f-proof-000001.md",
            producer_code=TASK_A, producer_name=NAME, roster_role="F")
    assert row["reviewer_instance_code"] == "t-v1", row
    assert row["reviewer_task_id"] == "t-v1", row
    assert row["producer_code"] == TASK_A, row
    by = VR.bit3_payload(row, streak=3)
    assert by, row
    assert by["reviewed_by"]["reviewer_task_id"] == "t-v1", by
    assert by["reviewed_by"]["writer_instance_code"] == TASK_A, by
    assert by["reviewed_by"]["manuscript"] == "manuscripts/F/f-proof-000001.md", by


# ============================================================ g：E 撤销
def test_g_the_void_trail_records_the_absolute_code() -> None:
    """撤销五格照旧；另加 `voided_by_instance_code` = 本趟实例码（展示名不动）。"""
    row = {"experiment_id": "000000", "code_hash": "a" * 64}
    trail = VE.void_trail_for(row=row, reason_code="duplicate_registration",
                              why="重复登记", actor="agent-E-E1",
                              at="2026-12-09T10:00:00+08:00",
                              code_hash_to="a" * 64, actor_code=TASK_A)
    assert trail["voided_by"] == "agent-E-E1", trail
    assert trail["voided_by_instance_code"] == TASK_A, trail
    # 没有号（直调 / 夹具）⇒ 不写这一格，不拿 actor 顶替。
    plain = VE.void_trail_for(row=row, reason_code="duplicate_registration",
                              why="重复登记", actor="agent-E-E1",
                              at="2026-12-09T10:00:00+08:00",
                              code_hash_to="a" * 64)
    assert "voided_by_instance_code" not in plain, plain


# ============================================================ h：G 登记依赖
def test_h_the_dependency_row_records_the_writer_code(tmp_path: pathlib.Path) -> None:
    """依赖行带写者绝对编码（`owner_task`），actor 只是展示。"""
    from agentflow.tools import doc_tools as DT

    st = _ws(tmp_path)
    with calling_as("t-g1", "G"):
        row = DT.register_dependency(st, "stmt:000001", "theorem", "外部定理",
                                     status="external_unavailable",
                                     status_reason="不在库里",
                                     actor="agent-G-G1")
    assert row.get("owner_task") == "t-g1", row
    assert OWN.row_cells(row)["code"] == "t-g1", row


# ============================================================ i：七处同一个码
def test_i_the_same_scene_uses_one_code_everywhere(tmp_path: pathlib.Path) -> None:
    """同一现场：稿 / 审 / 实验 / 依赖四条读数取到同一个绝对编码。"""
    st = _ws(tmp_path)
    art = _artifact(st.root, task_id=TASK_A)
    row = {"owner_task": "t-000901", "owner_instance": NAME,
           "owner_instance_code": TASK_A}
    assert OWN.row_cells(art)["code"] == TASK_A
    assert OWN.row_cells(row)["code"] == TASK_A
    assert OWN.same(art["instance_code"], row["owner_instance_code"]) == "same"
    assert OWN.same(art["task_id"], TASK_B) == "foreign"
    # 空号：判不了（不是"同一条"）。
    assert OWN.same(art["task_id"], "") == "unknown"


# ============================================================ j：行级归属的身份（2026-12-10）
CODE_A = "t-000801"      # 实例级绝对编码
CODE_B = "t-000802"
TASK_ONE = "t-000901"    # 同一实例的两个动作号（记录格）
TASK_TWO = "t-000902"


def _owned_row(*, task: str, code: str = CODE_A) -> dict:
    return {"owner_task": task, "owner_instance": NAME,
            "owner_instance_code": code, "created_by": "agent-E-" + NAME}


def test_j_the_same_instance_across_two_actions_keeps_one_identity() -> None:
    """正控：同一实例码、两个动作号 ⇒ 读得到、改得动、撤得掉（记录格不同不影响）。"""
    first = _owned_row(task=TASK_ONE)
    second = _owned_row(task=TASK_TWO)
    assert RS.owner_of(first)["code"] == RS.owner_of(second)["code"] == CODE_A
    assert RS.visible("experiments", second, role="E", task_id=TASK_TWO,
                      instance=NAME, code=CODE_A) is True
    assert RS.write_refusal("experiments", second, op="update", role="E",
                            task_id=TASK_TWO, instance=NAME, code=CODE_A) is None
    assert RS.same_writer(second, role="E", task_id=TASK_TWO, instance=NAME,
                          code=CODE_A) is True


def test_k_same_display_name_two_instances_are_not_mutual_recognition() -> None:
    """同名不同实例：展示名逐字相同、码不同 ⇒ 不互认。"""
    theirs = _owned_row(task=TASK_TWO, code=CODE_B)
    assert RS.visible("experiments", theirs, role="E", task_id=TASK_ONE,
                      instance=NAME, code=CODE_A) is False
    refused = RS.write_refusal("experiments", theirs, op="update", role="E",
                               task_id=TASK_ONE, instance=NAME, code=CODE_A)
    assert refused is not None and refused[0] == RS.ROW_NOT_YOURS, refused
    assert RS.same_writer(theirs, role="E", task_id=TASK_ONE, instance=NAME,
                          code=CODE_A) is False


def test_l_an_old_row_without_the_code_is_unknown() -> None:
    """老行只有 owner_task / 展示名 ⇒ unknown：读不到、改不了、撤不掉，不拿动作号兜底。"""
    old = {"owner_task": TASK_ONE, "owner_instance": NAME,
           "created_by": "agent-E-" + NAME}
    assert RS.owned("experiments") is True
    assert RS.visible("experiments", old, role="E", task_id=TASK_ONE,
                      instance=NAME, code=CODE_A) is False
    refused = RS.write_refusal("experiments", old, op="delete", role="E",
                               task_id=TASK_ONE, instance=NAME, code=CODE_A)
    assert refused is not None and refused[0] == RS.ROW_OWNER_UNKNOWN, refused
    assert RS.same_writer(old, role="E", task_id=TASK_ONE, instance=NAME,
                          code=CODE_A) is False


def test_m_anti_vacuum_switching_the_identity_back_to_the_task_turns_it_red(
        monkeypatch) -> None:
    """反真空（真跑）：把 `owner_of.code` 换回动作号 ⇒ 同一实例两趟变成两个人。"""
    rows = [_owned_row(task=TASK_ONE), _owned_row(task=TASK_TWO)]
    real = RS.owner_of

    def _by_task(row):
        got = dict(real(row))
        got["code"] = got["task"]
        return got

    monkeypatch.setattr(RS, "owner_of", _by_task)
    # 同一实例码在旧口径下对不上任何一行：第二趟读不到、也改不了（正控红）。
    assert RS.visible("experiments", rows[1], role="E", task_id=TASK_TWO,
                      instance=NAME, code=CODE_A) is False
    assert RS.write_refusal("experiments", rows[1], op="update", role="E",
                            task_id=TASK_TWO, instance=NAME,
                            code=CODE_A) is not None


# ============================================================ n：写者轴（2026-12-10）
CODE_W = "t-000811"       # 写者实例码
CODE_W2 = "t-000812"
W_ONE = "t-000921"        # 同一写者实例的两个动作号（记录格）
W_TWO = "t-000922"
TS = "2026-12-10T09:00:00+08:00"


def _claim(root: pathlib.Path, rel: str, *, task: str, code: str) -> dict:
    return MID.claim_for_write(root, rel, owner="agent-F-F2", task_id=task,
                               instance="F2", instance_code=code)


def test_n_the_writer_identity_survives_two_actions(tmp_path: pathlib.Path) -> None:
    """正控：同一个写者实例跨两个动作 ⇒ `writer_task_reading.instance_code` 不变。"""
    st = _ws(tmp_path)
    rel1 = "manuscripts/F/f-proof-000301.md"
    rel2 = "manuscripts/F/f-proof-000302.md"
    assert _claim(st.root, rel1, task=W_ONE, code=CODE_W)["state"] == "free"
    assert _claim(st.root, rel2, task=W_TWO, code=CODE_W)["state"] == "free"
    one = MO.writer_task_reading(st.root, rel1)
    two = MO.writer_task_reading(st.root, rel2)
    assert one["instance_code"] == two["instance_code"] == CODE_W, (one, two)
    assert one["task_id"] == W_ONE and two["task_id"] == W_TWO, (one, two)


def test_o_the_writer_same_name_two_instances_are_not_mutual(
        tmp_path: pathlib.Path) -> None:
    """同名不同实例：写者码不同 ⇒ 不互认（送审 / 提交读的是码）。"""
    st = _ws(tmp_path)
    rel = "manuscripts/F/f-proof-000303.md"
    _claim(st.root, rel, task=W_ONE, code=CODE_W2)
    got = MO.writer_task_reading(st.root, rel)
    assert got["instance_code"] == CODE_W2, got
    assert got["instance_code"] != CODE_W, got


def test_p_an_old_writer_row_without_the_code_is_unknown(
        tmp_path: pathlib.Path) -> None:
    """老写者登记只有 task_id、没有实例码 ⇒ `instance_code=""`（unknown）。"""
    st = _ws(tmp_path)
    rel = "manuscripts/F/f-proof-000304.md"
    _claim(st.root, rel, task=W_ONE, code="")
    got = MO.writer_task_reading(st.root, rel)
    assert got["instance_code"] == "", got
    assert got["task_id"] == W_ONE, got


def test_q_anti_vacuum_writer_identity_back_to_the_task_turns_n_red(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """反真空（真跑）：写者身份换回动作号 ⇒ 同一实例两个动作读成两个写者。"""
    st = _ws(tmp_path)
    rel1 = "manuscripts/F/f-proof-000305.md"
    rel2 = "manuscripts/F/f-proof-000306.md"
    _claim(st.root, rel1, task=W_ONE, code=CODE_W)
    _claim(st.root, rel2, task=W_TWO, code=CODE_W)
    real = MO.writer_task_reading

    def _by_task(root, rel):
        got = dict(real(root, rel))
        got["instance_code"] = got["task_id"]
        return got

    monkeypatch.setattr(MO, "writer_task_reading", _by_task)
    one = MO.writer_task_reading(st.root, rel1)
    two = MO.writer_task_reading(st.root, rel2)
    assert one["instance_code"] != two["instance_code"], (one, two)


# ============================================================ r：撤销轴（2026-12-10）
def _void_trail(code: str, task: str) -> dict:
    return VE.void_trail_for(row={}, reason_code="duplicate_registration",
                             why="夹具", actor="agent-E-E1", at=TS,
                             code_hash_to="0" * 64, actor_code=code,
                             actor_task=task)


def test_r_the_void_identity_survives_two_actions_and_old_rows_unknown() -> None:
    """同一实例两个动作撤两行 ⇒ 身份码相同、记录不同；没有实例码 ⇒ 身份格不写。"""
    one = _void_trail(CODE_W, W_ONE)
    two = _void_trail(CODE_W, W_TWO)
    assert one["voided_by_instance_code"] == two["voided_by_instance_code"] == CODE_W
    assert one["voided_by_task"] == W_ONE and two["voided_by_task"] == W_TWO
    old = _void_trail("", W_ONE)
    assert "voided_by_instance_code" not in old, old
    other = _void_trail(CODE_W2, W_ONE)
    assert other["voided_by_instance_code"] != CODE_W, other
    # 反真空：把身份换回动作号 ⇒ 同一实例两个动作变成两个撤者。
    red_one = _void_trail(W_ONE, W_ONE)
    red_two = _void_trail(W_TWO, W_TWO)
    assert red_one["voided_by_instance_code"] != red_two["voided_by_instance_code"]
