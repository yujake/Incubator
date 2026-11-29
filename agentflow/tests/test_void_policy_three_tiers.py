# -*- coding: utf-8 -*-
"""① `expects=work` 的板项只许按三档撤，且每档带证据（业主 2026-11-28 裁定）。

## 业主裁定（逐字，唯一依据）

    我只给了 1.数学错误、2.过分困难、3.不再需要

作废 / 放弃一条要交付的活只许这三档，且每档要有对应证据：

| 档 | 必须带的那一格 | 证据 |
|---|---|---|
| 数学错误 | `defect` | 指到判词 / 缺陷台账的引用 |
| 困难 | `salvaged` | 把可取之处拆成的引理（`|` 分隔，至少一条） |
| 不再需要 | `withdrawn` | 被撤掉的那条需求 |

「没人处理 / 取消信号已置位」不是理由，不许折成「不再需要」—— 所以判据不看
"收件人还在不在跑"，只看档与证据在不在。

## 现场（2026-11-28 ode-cdc，报告 §2/§7.3）

14:20:35 M 一笔作废 20 项，其中 6 条是 `expects=work` 的「必须重送」义务
（t-000059/078/090/095/106/114）。工具声明的「要交付的活不许作废」写在
`Conductor._void_item_gate` 的 `if not revoke:` 分支里，而工具恒传 `revoke=True`
（`conductor_tools.conductor_void_items`）⇒ 那道保护对工具面是空的。

修法：三档闸搬到 `revoke` 之外（`Conductor.void_items` 里逐条判，工具层无法绕过），
缺格 ⇒ `work_void_needs_evidence` 受控拒，拒信点名缺哪一格。

## 判据（与任务单 a–f 对齐）

| 格 | 用例 |
|---|---|
| a | `test_a_a_work_item_cannot_be_voided_without_a_reason`（+ 工具路 `test_a2_...`） |
| b | `test_b_math_error_with_a_defect_reference_goes_through` |
| c | `test_c_too_hard_needs_salvaged_lemmas`（带 ⇒ 放行；缺 ⇒ 拒） |
| d | `test_d_no_longer_needed_needs_the_withdrawn_requirement`（带 ⇒ 放行；缺 ⇒ 拒） |
| e | `test_e_removing_the_gate_turns_a_red`（反真空：把证据闸打桩成恒真 ⇒ a 绿） |
| f | `test_f_void_writes_a_row_that_does_not_say_block_and_done`（② 的读数自洽） |
"""
from __future__ import annotations

import pathlib
from typing import Any, Mapping

from agentflow import conductor as C
from agentflow import schema as S
from agentflow.conductor import Conductor, LocalBackend, calling_as
from agentflow.store import Store
from agentflow.tools import build_registry


# ---------------------------------------------------------------- 夹具


def _workspace(tmp_path: pathlib.Path) -> tuple[pathlib.Path, Conductor]:
    """M（根）→ D1（父）→ F1；板项一律挂在 F1 名下。"""
    ws = tmp_path / "ws"
    ws.mkdir(parents=True, exist_ok=True)
    st = Store(ws)
    st.init()
    return ws, Conductor(st, policy=None, backend=LocalBackend({}))


def _agent(box: Conductor, *, role: str, parent: str | None, detail: str) -> str:
    return box._write_new_row({
        "role": role, "action": "run", "called_by": (parent and "M") or "user",
        "parent_task_id": parent, "depth": (1 if parent is None else 2),
        "input_key": f"test:{role}:{detail}", "status": "running",
        "outcome": None, "refusal_reason": None, "instance": "", "detail": detail,
        "error": None, "started_at": "2026-11-28T08:00:00+08:00", "ended_at": None,
        "tokens": 0, "usd": 0.0, "artifacts": [], "inputs": [],
        "kind": "", "expects": "", "item_state": "", "item_close": "",
        "seen_by": "", "seen_step": None, "keep_alive": False,
    }, note=f"test:agent:{role}")


def _hierarchy(tmp_path: pathlib.Path) -> tuple[pathlib.Path, Conductor,
                                                dict[str, str]]:
    ws, box = _workspace(tmp_path)
    ids = {"M": _agent(box, role="M", parent=None, detail="顶趟"), "D1": "", "F1": ""}
    ids["D1"] = _agent(box, role="D", parent=ids["M"], detail="D1")
    ids["F1"] = _agent(box, role="F", parent=ids["D1"], detail="F1")
    return ws, box, ids


def _work_item(box: Conductor, owner: str, summary: str = "一件要交付的活") -> str:
    return box.open_item(kind="delegation", role="F", expects="work",
                         action="step", summary=summary, called_by="M",
                         parent_task_id=owner, depth=3,
                         input_key=f"test:work:{summary}")


def _row(box: Conductor, item_id: str) -> dict[str, Any]:
    return next(dict(r) for r in box._tasks()
                if str(r.get("task_id") or "") == str(item_id))


def _refused(got: Mapping[str, Any]) -> dict[str, Any]:
    return next(dict(r) for r in (got.get("refused") or ())
                if isinstance(r, Mapping))


# ---------------------------------------------------------------- a —— 无理由 ⇒ 拒


def test_a_a_work_item_cannot_be_voided_without_a_reason(
        tmp_path: pathlib.Path) -> None:
    """a：`expects=work` 的项，`revoke=True` + 一句普通理由（无三档证据）⇒ 受控拒。

    拒信必须点名缺哪一格（这里是「档」），并把三档写法给出来 —— 模型下一拍要
    照着补的正是那一格。
    """
    ws, box, ids = _hierarchy(tmp_path)
    item = _work_item(box, ids["F1"])

    got = box.void_items([item], by_task_id=ids["D1"],
                         why="收口而已：这一条不再需要做，撤了名册才能销号",
                         revoke=True)
    assert got["checked"] is True, got
    assert got["voided"] == [], got
    refusal = _refused(got)
    assert str(refusal.get("code") or "") == "work_void_needs_evidence", refusal
    why = str(refusal.get("why") or "")
    assert "缺「档」" in why, why
    for needle in ("数学错误", "困难", "不再需要", "defect", "salvaged", "withdrawn"):
        assert needle in why, (needle, why)
    # 一个格都不许动
    row = _row(box, item)
    assert str(row.get("item_state")) != "done", row
    assert str(row.get("status")) != "done", row
    assert str(row.get("outcome") or "") == "", row


def test_a2_the_tool_route_cannot_bypass_the_gate(
        tmp_path: pathlib.Path) -> None:
    """a2（工具层）：`conductor.void_items` 恒传 `revoke=True` 也不许绕过三档闸。

    现场根因就是这一层：工具恒传 `revoke=True`，而旧代码的保护只在 `revoke=False`
    生效。这里走真注册表（与生产同一条路），断言它同样被拒、拒因同一个码。
    """
    ws, box, ids = _hierarchy(tmp_path)
    item = _work_item(box, ids["F1"], summary="必须重送的义务")
    reg = build_registry(store=box.store, conductor=box,
                         workspace_root=ws).registry
    reg.bound_role = "M"
    with calling_as(ids["M"]):
        res = reg.call("conductor.void_items", item_ids=[item],
                       why="未签是读数、不是 blocker：撤销只为让名册能销号")
    data = dict(res.data or {})
    assert data.get("state") == "refused", data
    assert data.get("voided") == [], data
    codes = [str((r or {}).get("code") or "") for r in (data.get("refused") or ())]
    assert "work_void_needs_evidence" in codes, data
    assert str(_row(box, item).get("item_state")) != "done"


# ---------------------------------------------------------------- b —— 数学错误


def test_b_math_error_with_a_defect_reference_goes_through(
        tmp_path: pathlib.Path) -> None:
    """b：`[数学错误] defect=<引用>` ⇒ 放行，且台账留痕（行、返回的 traces 都读得到）。"""
    ws, box, ids = _hierarchy(tmp_path)
    item = _work_item(box, ids["F1"], summary="000070#p1 第 7 步那处改稿要求")
    why = ("[数学错误] defect=verifications/000070.jsonl#u-000069 :: "
           "第 7 步 δ₀=2r₀ 与半径 r₀ 不相称，端点可超出球心 r₀ 之外")

    got = box.void_items([item], by_task_id=ids["D1"], why=why, revoke=True)
    assert got["checked"] is True, got
    assert got["voided"] == [item], got
    assert got["refused"] == [], got

    trace = next(dict(t) for t in (got.get("traces") or ())
                 if str(t.get("item_id")) == str(item))
    evidence = dict(trace.get("work_evidence") or {})
    assert evidence.get("tier") == "数学错误", trace
    assert evidence.get("field") == "defect", trace
    assert "verifications/000070.jsonl#u-000069" in str(evidence.get("value") or ""), trace

    row = _row(box, item)
    assert str(row.get("item_state")) == "done", row
    assert str(row.get("item_close")) == "expired", row
    assert str(row.get("expects")) == "" and str(row.get("expects_was")) == "work", row
    line = next((str(x) for x in (row.get("inputs") or ())
                 if str(x).startswith(C.VOID_EVIDENCE_PREFIX)), "")
    assert line, row.get("inputs")
    for needle in ("tier=数学错误", "field=defect", "u-000069"):
        assert needle in line, (needle, line)
    read_back = C.void_evidence_of(row)
    assert read_back.get("tier") == "数学错误", read_back
    assert "u-000069" in str(read_back.get("value") or ""), read_back


# ---------------------------------------------------------------- c —— 困难 + 引理


def test_c_too_hard_needs_salvaged_lemmas(tmp_path: pathlib.Path) -> None:
    """c：`[困难] salvaged=引理A|引理B` ⇒ 放行；缺 `salvaged` ⇒ 拒（点名这一格）。"""
    ws, box, ids = _hierarchy(tmp_path)

    ok_item = _work_item(box, ids["F1"], summary="第 8 步整体唯一性那处补法")
    ok_why = ("[困难] salvaged=闭集论证 S 非空且闭|连通性把局部相等推到整段 J :: "
              "整体唯一性这一步推不动，但前面两段可留作引理")
    got = box.void_items([ok_item], by_task_id=ids["D1"], why=ok_why, revoke=True)
    assert got["voided"] == [ok_item], got
    trace = next(dict(t) for t in (got.get("traces") or ()))
    assert trace["work_evidence"]["tier"] == "困难", trace
    assert trace["work_evidence"]["lemmas"] == ["闭集论证 S 非空且闭",
                                                "连通性把局部相等推到整段 J"], trace
    # 行上的落痕读回来也要拆得开（`|` 是落痕的字段分隔符，引理之间用 `;`；
    # 这一格第一版写成 `|`，`_trace_value` 把它换成 `/`，读回来永远是空表）。
    read_back = C.void_evidence_of(_row(box, ok_item))
    assert read_back.get("lemmas") == ["闭集论证 S 非空且闭",
                                       "连通性把局部相等推到整段 J"], read_back

    bad_item = _work_item(box, ids["F1"], summary="第二条推不动的活")
    bad = box.void_items([bad_item], by_task_id=ids["D1"],
                         why="[困难] :: 做不动了，先撤", revoke=True)
    assert bad["voided"] == [], bad
    refusal = _refused(bad)
    assert str(refusal.get("code") or "") == "work_void_needs_evidence", refusal
    assert "缺「salvaged」" in str(refusal.get("why") or ""), refusal
    assert str(_row(box, bad_item).get("item_state")) != "done"


# ---------------------------------------------------------------- d —— 不再需要


def test_d_no_longer_needed_needs_the_withdrawn_requirement(
        tmp_path: pathlib.Path) -> None:
    """d：`[不再需要] withdrawn=<被撤的需求>` ⇒ 放行；缺那一格 ⇒ 拒。

    「没人处理 / 取消信号已置位」不是理由：所以缺 `withdrawn` 时不许放行 ——
    必须说清哪一条需求被撤了。
    """
    ws, box, ids = _hierarchy(tmp_path)

    ok_item = _work_item(box, ids["F1"], summary="外部引文档的 b-proof 重送义务")
    ok_why = ("[不再需要] withdrawn=「000034/000035/000036 的 b-proof 必须重送」这条需求 :: "
              "这一趟改为收口，重送义务移交下一趟")
    got = box.void_items([ok_item], by_task_id=ids["D1"], why=ok_why, revoke=True)
    assert got["voided"] == [ok_item], got

    bad_item = _work_item(box, ids["F1"], summary="第二条重送义务")
    bad = box.void_items(
        [bad_item], by_task_id=ids["D1"],
        why="[不再需要] :: 取消信号已置位，没人会处理它了", revoke=True)
    assert bad["voided"] == [], bad
    refusal = _refused(bad)
    assert str(refusal.get("code") or "") == "work_void_needs_evidence", refusal
    assert "缺「withdrawn」" in str(refusal.get("why") or ""), refusal
    assert str(_row(box, bad_item).get("item_state")) != "done"


# ---------------------------------------------------------------- e —— 反真空


def test_e_removing_the_gate_turns_a_red(tmp_path: pathlib.Path,
                                         monkeypatch: Any) -> None:
    """e（反真空）：把三档证据闸打桩成「永远有证据」⇒ a 那一条当场变绿。

    两向都做：先证明同一句无证据的 why 在闸在时被拒（a 的前提），再把闸摘掉、
    证明它真的过了 —— 只做一向，分不清「闸在起作用」与「整条路本来就不通」。
    """
    ws, box, ids = _hierarchy(tmp_path)
    plain = "收口而已：这一条不再需要做"

    # 闸在：拒
    gate_on = _work_item(box, ids["F1"], summary="闸在时的那一条")
    assert box.void_items([gate_on], by_task_id=ids["D1"], why=plain,
                          revoke=True)["voided"] == []

    # 闸摘掉（把 `parse_work_void_reason` 打桩成恒「有证据」）⇒ 同一句理由被放行
    real = C.parse_work_void_reason

    def _always_ok(why: Any) -> dict[str, Any]:
        return {"checked": True, "tier": "不再需要", "field": "withdrawn",
                "value": str(why or ""), "lemmas": [], "rationale": "",
                "missing": "", "why": ""}

    monkeypatch.setattr(C, "parse_work_void_reason", _always_ok)
    try:
        gate_off = _work_item(box, ids["F1"], summary="闸摘掉之后的那一条")
        got = box.void_items([gate_off], by_task_id=ids["D1"], why=plain,
                             revoke=True)
        assert got["voided"] == [gate_off], got
        assert str(_row(box, gate_off).get("item_state")) == "done"
    finally:
        monkeypatch.setattr(C, "parse_work_void_reason", real)

    # 闸装回去：同样一句又拒（证明上面那一绿是打桩造成的，不是"这条路本来通"）
    back = _work_item(box, ids["F1"], summary="闸装回去之后的那一条")
    assert box.void_items([back], by_task_id=ids["D1"], why=plain,
                          revoke=True)["voided"] == []


# ---------------------------------------------------------------- f —— 读数自洽（②）


def test_f_void_writes_a_row_that_does_not_say_block_and_done(
        tmp_path: pathlib.Path) -> None:
    """f：作废之后 `status` / `outcome` / `item_state` 三格自洽，不再出现 block+done。

    现场（2026-11-28 ode-cdc）：`tasks.json` 434 行 `status=block`，而 434/434 的
    `item_state` 已是 `done` —— 作废只改后两根轴，于是"已作废"与"待办"在行级读数上
    分不开。这一条造一行真的 block 板项（优雅停止把两根轴一起翻），再走带证据的
    作废，读回四格。
    """
    ws, box, ids = _hierarchy(tmp_path)
    item = _work_item(box, ids["F1"], summary="停机时还挂在板上的那条活")
    assert box.mark_item_seen(item, by_task_id=ids["F1"], step=1)[0] == "seen"
    # 造出现场的行：status=block（优雅停止翻的），item_state=block（板轴同翻）。
    with box.store.tx("tasks", actor="framework") as tx:
        row = dict(tx.find("tasks", task_id=item) or {})
        row["status"] = "block"
        row["item_state"] = "block"
        row["detail"] = (str(row.get("detail") or "") +
                         "；优雅停止（dispose）：这活停在这里、没做完 —— 由框架翻的 block")
        row["ended_at"] = "2026-11-28T14:21:23+08:00"
        tx.upsert("tasks", S.Task(**{k: v for k, v in row.items()
                                     if k in S.Task.__dataclass_fields__}).to_dict())
    before = _row(box, item)
    assert before["status"] == "block" and before["item_state"] == "block", before

    got = box.void_items(
        [item], by_task_id=ids["D1"],
        why=("[不再需要] withdrawn=「这条活」这一项需求 :: "
             "停机收口，这一条不再需要做"), revoke=True)
    assert got["voided"] == [item], got

    after = _row(box, item)
    assert after["status"] == "done", after
    assert after["outcome"] == "voided", after
    assert after["item_state"] == "done", after
    assert after["item_close"] == "expired", after
    assert str(after["ended_at"]).strip(), after
    assert not (after["status"] == "block" and after["item_state"] == "done"), after
    # 全表不变量：再没有哪一行同时是 block 与 done。
    bad = [r for r in box._tasks()
           if str(r.get("kind") or "") and str(r.get("status") or "") == "block"
           and str(r.get("item_state") or "") == "done"]
    assert bad == [], bad
    # 读侧：它不再算未消项（已作废 ≠ 待办）。
    assert item not in {str(r.get("task_id")) for r in box.open_items_of(ids["F1"])}
