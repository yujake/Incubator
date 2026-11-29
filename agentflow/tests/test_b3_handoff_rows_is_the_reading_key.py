# -*- coding: utf-8 -*-
"""判据（B3，`draft/195` §十四）：交接手稿那一档的读数键正名成 `handoff_rows`。

## 背景（为什么改）

`manuscript` 一词在系统里指两样东西（`draft/195` #22/#24）：①「交接手稿」
`work/handoffs.jsonl`（每行 `to`/`summary`/`body` 齐全）；②「论文/证明手稿」
（`documents` 表 + 盘上的稿）。这一档数的是①，旧名却叫 `manuscript_rows` —— 与并列的
`document_rows` / `document_body_rows` / `document_claim_rows`（数②）摆在一张读数表上，
人很容易把「交接手稿份数」读成「论文手稿份数」。这是"名实不符"的第七类。

## 这一份钉什么

| # | 判据 | 期望 |
|---|---|---|
| a | 新键 `handoff_rows` 存在，且值 == `work/handoffs.jsonl` 的行数（独立数一遍） | 绿 |
| b | 旧键 `manuscript_rows` 仍在、与正名「同值」、带 `deprecated: "use handoff_rows"` | 绿 |
| c | 反真空：把新键摘掉 ⇒ a 必红；把旧键算成另一个值 ⇒ b 必红 | 两条都红 |

c 的两条都在「真实路径」上做（不是只喂合成 dict）：
- "摘掉新键" = 让 `known_leg_kind("handoff_rows")` 不再认这个词 ⇒ 验收行读不懂 ⇒ 读数里
  没有正名那一行/那个键 ⇒ a 红；
- "旧键改成不同值" = 给 `_leg_reading` 加一条"旧名单独算一份"的岔路（+1）⇒ b 红。

这两条证明的不是"测试会写 assert"，而是：a/b 断言的对象「在真实门上」真的会长出来、
也真的会坏掉 —— 否则那两条绿就是真空的（本项目反复踩的"扫描空集"）。

另外两条：
- `test_the_two_names_are_one_reading_body`：两个名字直接调 `_leg_reading` 必须「逐步相等」
  （同一个函数、同一次现算）—— 这是"同源一处真身"的可执行形态；
- `test_the_page_gets_the_new_name_and_keeps_the_old_one`：`/api/artifacts` 那一栏
  （`readers._acceptance_checks`）把正名投到 `kind_reading`、旧名投到 `kind_deprecated`，
  而盘上原值 `kind` 一个字不改（页面读正名，核盘的人仍读原值）。
"""
from __future__ import annotations

import json
import pathlib
from typing import Any, Mapping

from agentflow import closing as CL
from agentflow import manuscripts as MS

from test_closing_gate import _acceptance_checks, _gate, _good

#: 造几份交接：a/b 的期望值不是一个"拍出来的数"，而是同一个账本当场的行数。
HANDOFFS = 2

#: 旧名逐字（判据要钉的就是这个名字，不引用 `LEG_KIND_RENAMES` 的键——否则改名表一删，
#: 这一条会跟着"自洽地"通过）。
LEGACY = "manuscript_rows"


def _seed_handoffs(root: pathlib.Path) -> int:
    """写两份模型自撰的交接 ⇒ 返回账本行数（独立数一遍，不从 closing 拿）。"""
    MS.write(root, sender="D", recipient="F", summary="族证据",
             body="实验 0002 的族证据在 out/experiments/0002.log。\n")
    MS.write(root, sender="M", recipient="ALL", summary="本轮结论", body="见报告。\n")
    rows, _bad = MS.read_rows(root)
    return len(rows)


def _reading(rep: Any) -> Mapping[str, Any]:
    return rep.readings["acceptance"]


def _rows(rep: Any) -> dict[str, Mapping[str, Any]]:
    return {str(r.get("id") or ""): r for r in _reading(rep).get("rows") or []}


# ============================================================ a / b 的判据本体
def _a_problem(reading: Mapping[str, Any], ledger_rows: int) -> str:
    """a：新键存在，且值 == handoffs 行数。返回空串 = 绿。"""
    keys = reading.get("reading_keys") or {}
    if CL.HANDOFF_LEG_KIND not in keys:
        return (f"读数里没有新键 {CL.HANDOFF_LEG_KIND!r}（有：{sorted(keys)}）"
                " ⇒ 交接手稿那一档又被叫回旧名了")
    if keys[CL.HANDOFF_LEG_KIND] != ledger_rows:
        return (f"新键 {CL.HANDOFF_LEG_KIND}={keys[CL.HANDOFF_LEG_KIND]!r}，"
                f"而账本行数是 {ledger_rows} ⇒ 新键没有数交接手稿")
    hits = [r for r in reading.get("rows") or []
            if str(r.get("kind") or "") == CL.HANDOFF_LEG_KIND]
    if not hits:
        return f"读数行里没有 kind={CL.HANDOFF_LEG_KIND} 的任何一行"
    bad = [r.get("id") for r in hits if r.get("got") != ledger_rows]
    if bad:
        return f"新键那一行的 got 与账本行数不符：{bad}（要求 {ledger_rows}）"
    return ""


def _b_problem(reading: Mapping[str, Any], ledger_rows: int) -> str:
    """b：旧键仍在、同值、带 deprecated 标记。返回空串 = 绿。"""
    keys = reading.get("reading_keys") or {}
    deprecated = reading.get("deprecated_keys") or {}
    if CL.HANDOFF_LEG_KIND not in keys or LEGACY not in keys:
        return f"两个读数键不齐（要有 {CL.HANDOFF_LEG_KIND!r} 与 {LEGACY!r}）：{sorted(keys)}"
    if keys[LEGACY] != keys[CL.HANDOFF_LEG_KIND]:
        return (f"旧键与正名不同值：{LEGACY}={keys[LEGACY]!r} vs "
                f"{CL.HANDOFF_LEG_KIND}={keys[CL.HANDOFF_LEG_KIND]!r} ⇒ 不是同源一处真身")
    if keys[LEGACY] != ledger_rows:
        return f"旧键 {LEGACY}={keys[LEGACY]!r}，而账本行数是 {ledger_rows}"
    if deprecated.get(LEGACY) != "use handoff_rows":
        return f"旧键没带 `deprecated: \"use handoff_rows\"`：{deprecated!r}"
    old_rows = [r for r in reading.get("rows") or []
                if str(r.get("kind_declared") or "") == LEGACY]
    if not old_rows:
        return "读数行里没有留下旧名（`kind_declared == \"manuscript_rows\"` 一行都没有）"
    wrong = [r for r in old_rows
             if r.get("deprecated") != "use handoff_rows" or r.get("got") != ledger_rows]
    if wrong:
        return (f"旧名那一行没做到「同值 + deprecated」：{[r.get('id') for r in wrong]}")
    return ""


# ============================================================ a 新键（真机路径）
def test_a_the_new_key_is_the_handoff_count(tmp_path: pathlib.Path) -> None:
    """a：表里写正名 `handoff_rows` ⇒ 读数键存在、值 == 账本行数。"""
    st, report = _good(tmp_path)
    n = _seed_handoffs(tmp_path)
    _acceptance_checks(tmp_path, [
        {"id": "H1", "name": "交接手稿（正名）", "kind": "handoff_rows", "min": n},
    ], st=st)
    rep = _gate(st, report)
    reading = _reading(rep)
    problem = _a_problem(reading, n)
    assert problem == "", problem
    row = _rows(rep)["H1"]
    assert row["kind"] == CL.HANDOFF_LEG_KIND, row
    assert row["got"] == n and row["ok"] is True, row
    # 写正名时没有旧名可标：两个过渡格都不该出现。
    assert "kind_declared" not in row and "deprecated" not in row, row


# ============================================================ b 旧名（同值 + 标记）
def test_b_the_old_key_is_kept_with_the_same_value_and_marked_deprecated(
        tmp_path: pathlib.Path) -> None:
    """b：表里写旧名 ⇒ 读数仍算得出、与正名同值、带 deprecated 标记与旧名原文。"""
    st, report = _good(tmp_path)
    n = _seed_handoffs(tmp_path)
    _acceptance_checks(tmp_path, [
        {"id": "H1", "name": "正名那一行", "kind": "handoff_rows", "min": n},
        {"id": "H2", "name": "旧名那一行（老表照读）", "kind": LEGACY, "min": n},
    ], st=st)
    rep = _gate(st, report)
    reading = _reading(rep)
    assert _a_problem(reading, n) == "", _a_problem(reading, n)
    problem = _b_problem(reading, n)
    assert problem == "", problem
    new, old = _rows(rep)["H1"], _rows(rep)["H2"]
    assert old["kind"] == CL.HANDOFF_LEG_KIND, old            # 读数主名字是正名
    assert old["kind_declared"] == LEGACY, old                # 旧名原文没有被抹掉
    assert old["deprecated"] == "use handoff_rows", old        # 读数里带 deprecated
    assert old["got"] == new["got"] == n, (old, new)          # 两个键同值（同一次现算）
    assert rep.status["acceptance"] == "pass", rep.to_dict()


# ============================================================ 同源一处真身
def test_the_two_names_are_one_reading_body(tmp_path: pathlib.Path) -> None:
    """两个名字直接调 `_leg_reading` ⇒ 逐字段相等（不是两次算出来的巧合）。"""
    st, _report = _good(tmp_path)
    n = _seed_handoffs(tmp_path)
    new = CL._leg_reading(st, CL.HANDOFF_LEG_KIND, tmp_path)
    old = CL._leg_reading(st, LEGACY, tmp_path)
    assert new == old, (new, old)
    assert new[0] == n, new


# ============================================================ c 反真空（真机路径）
def test_c_removing_the_new_key_turns_a_red(tmp_path: pathlib.Path,
                                            monkeypatch: Any) -> None:
    """c①：让「交接手稿」这个词不再被认（= 把新键摘掉）⇒ a 必红。

    改的是 `closing.known_leg_kind`（`_check_acceptance` 唯一问"这个词认不认"的地方）：
    于是表里写 `handoff_rows` 的那一行落 `unreadable`，读数里既没有键、也没有行。
    """
    st, report = _good(tmp_path)
    n = _seed_handoffs(tmp_path)
    _acceptance_checks(tmp_path, [
        {"id": "H1", "name": "交接手稿（正名）", "kind": "handoff_rows", "min": n},
    ], st=st)
    monkeypatch.setattr(CL, "known_leg_kind", lambda name: name in CL.LEG_CHECK_KINDS)
    rep = _gate(st, report)
    problem = _a_problem(_reading(rep), n)
    assert problem != "", "新键被摘掉之后 a 仍绿 ⇒ 这条判据是真空的"
    assert "H1" in _rows(rep) and _rows(rep)["H1"]["state"] == "unreadable", _rows(rep)


def test_c_a_diverging_old_key_turns_b_red(tmp_path: pathlib.Path,
                                           monkeypatch: Any) -> None:
    """c②：把旧键算成另一个值（+1）⇒ b 必红（同值不是"恰好"两遍）。"""
    st, report = _good(tmp_path)
    n = _seed_handoffs(tmp_path)
    _acceptance_checks(tmp_path, [
        {"id": "H1", "name": "正名那一行", "kind": "handoff_rows", "min": n},
        {"id": "H2", "name": "旧名那一行", "kind": LEGACY, "min": n},
    ], st=st)
    real = CL._leg_reading
    real_kind = CL.canonical_leg_kind

    def _identity(name: str) -> str:
        """把"旧名折成正名"这一折拿掉 —— 旧名于是走自己那一支。"""
        return name

    def _diverging(store: Any, kind: str, root: pathlib.Path):
        got, detail = real(store, kind, root)
        if kind == LEGACY:            # 旧名"另算一份"：这正是要钉死的分岔
            return got + 1, detail
        return got, detail

    monkeypatch.setattr(CL, "canonical_leg_kind", _identity)
    monkeypatch.setattr(CL, "_leg_reading", _diverging)
    problem = _b_problem(_reading(_gate(st, report)), n)
    assert problem != "", "旧键算出不同值而 b 仍绿 ⇒ b 根本没在比「同值」"


# ============================================================ 页面（读侧投影）
def test_the_page_gets_the_new_name_and_keeps_the_old_one(
        tmp_path: pathlib.Path) -> None:
    """`/api/artifacts` 那一栏：正名投影 + 旧名标记，而盘上原值 `kind` 不改。"""
    from agentflow.webui import readers as R

    project = tmp_path / "proj"
    (project / "out" / "package").mkdir(parents=True)
    (project / "out" / "package" / "ACCEPTANCE-TARGETS.json").write_text(
        json.dumps({"checks": [
            {"id": "H1", "kind": "handoff_rows", "min": 1, "name": "正名"},
            {"id": "H2", "kind": LEGACY, "min": 1, "name": "旧名"},
        ]}, ensure_ascii=False), encoding="utf-8")
    face = R._acceptance_checks(project)
    assert face["tri"] == "computed", face
    rows = {str(r["id"]): r for r in face["checks"]}
    assert rows["H1"]["kind_reading"] == "handoff_rows", rows["H1"]
    assert "kind_deprecated" not in rows["H1"], rows["H1"]
    assert rows["H2"]["kind"] == LEGACY, rows["H2"]              # 盘上原值不动
    assert rows["H2"]["kind_reading"] == "handoff_rows", rows["H2"]
    assert rows["H2"]["kind_deprecated"] == "use handoff_rows", rows["H2"]
