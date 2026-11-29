# -*- coding: utf-8 -*-
"""CLAIM-INTEGRITY ①：同一个名字只许挂一条 active 命题（受控拒 + 盘上零写入）。

## 缺陷现场（只读数，不在这里复算全过程）

真机 `projects/sylow-4`：000062 与 000063 的 `label` 逐字都是「Sylow 第三定理」，
而 000063 的正文是 `n_p = [G:N(P)]`（指数公式）—— 论文对应表 `thm:index → 000063`
于是「编号对了、名字错了」。同型的第二处 `projects/lp-ball-18`：000060 与 000065
同名（000065 后来把命题口径改对、000060 留作被替代的旧转述）。
全仓此前没有一条判据问过「这个名字是不是已经有主」：两笔登记各自都合法。

## 判据（本文件钉的就是这四条）

| # | 造什么 | 期望 |
|---|---|---|
| a | 两条不同名的命题照常登记 | 都落，`created=True` |
| b | 第二个名字与在册 active 行同名（含全角空格 / 句号的归一写法） | 受控拒 `statement_label_taken`；`statements` / `counters` 字节不变、行数不变 |
| c | 反真空：把名字位判据打桩成「恒没主」 | b 必须变绿（第二条照常落）—— 证明 b 的红不是别的东西造成的 |
| d | 只读回放：现盘两处同名 | sylow-4 的 000062/000063（两条 active）与 lp-ball-18 的 000060/000065 都被点名；`projects/` 一个字节都不写 |
| e | 负控：先放弃旧的那一条、再用同一个名字登记新的 | 放行（换号是既有的正当路，判据不许把它挡掉） |

`d` 若盘上没有那两个工作区就 skip（`projects/` 不在交付物里时仍然能跑 a/b/c/e）。
"""
from __future__ import annotations

import json
import pathlib

import pytest

from agentflow import secretary as SEC
from agentflow import statementledger as SL
from agentflow.store import Store

ROOT = pathlib.Path(__file__).resolve().parents[1]
PROJECTS = ROOT.parent / "projects"
LABEL = "Sylow 第三定理"
INDEX_LABEL = "Sylow 指数公式"

#: 不判同一性（零模型调用）：`checked=False` 的判定 ⇒ 照常走「新建」那一支。
UNJUDGED = {"checked": False, "verdict": "unjudged", "canonical_name": "",
            "reason": "夹具：这一笔不判同一性"}


def _ws(tmp_path: pathlib.Path) -> Store:
    st = Store(tmp_path / "ws")
    st.init()
    return st


def _secretary(st: Store) -> SEC.Secretary:
    return SEC.Secretary("B", root=str(st.root), store=st, seam=None, enable_model=False)


def _payload(label: str, full: str, *, kind: str = "theorem") -> dict:
    return {"origin": "own_result", "kind": kind, "label": label,
            "statement_full": full}


def _register(st: Store, payload: dict) -> dict:
    return _secretary(st).record_statement(payload, role="B",
                                          adjudication=dict(UNJUDGED))


def _data_bytes(st: Store, name: str) -> bytes:
    path = pathlib.Path(st.root) / "data" / name
    return path.read_bytes() if path.is_file() else b""


def test_a_two_distinct_labels_both_land(tmp_path: pathlib.Path) -> None:
    """正控：判据不许把正常登记挡掉（两条不同名的命题都落）。"""
    st = _ws(tmp_path)
    first = _register(st, _payload(LABEL, "设 G 是有限群；则 n_p 整除 m。"))
    second = _register(st, _payload(INDEX_LABEL, "设 P 是 p-Sylow 子群；则 n_p = [G:N(P)]。"))
    assert first["checked"] is True and first["created"] is True, first
    assert second["checked"] is True and second["created"] is True, second
    assert first["stmt_id"] != second["stmt_id"], (first, second)
    assert [r["label"] for r in st.rows("statements")] == [LABEL, INDEX_LABEL]


@pytest.mark.parametrize("dup_label", [
    LABEL,                       # 逐字相同
    "Sylow　第三定理",             # 全角空格（`textutil.normalize` 归一后同名）
    "Sylow 第三定理。",            # 句号（归一后同名）
])
def test_b_duplicate_label_is_refused_with_zero_writes(
        tmp_path: pathlib.Path, dup_label: str) -> None:
    """同一把尺：归一之后同名就算同名；受控拒且盘上零写入。"""
    st = _ws(tmp_path)
    first = _register(st, _payload(LABEL, "设 G 是有限群；则 n_p 整除 m，且 n_p ≡ 1 (mod p)。"))
    assert first["created"] is True, first
    before = {name: _data_bytes(st, name)
              for name in ("statements.json", "counters.json", "dependencies.json")}
    rows_before = len(st.rows("statements"))

    dup = _register(st, _payload(dup_label, "设 P 是 p-Sylow 子群；则 n_p = [G:N(P)]。"))

    assert dup["checked"] is False and dup["created"] is False, dup
    assert dup["refused"] == "statement_label_taken", dup
    #: 出路必须写在 reason 里（模型只看返回值）：改名 / 或声明是 derived_from。
    assert "改名" in dup["reason"] and "derived_from" in dup["reason"], dup["reason"]
    reading = dict(dup.get("label_uniqueness") or {})
    assert reading.get("taken") is True, reading
    assert reading["owners"][0]["stmt_id"] == first["stmt_id"], reading
    #: 「一个字节都没写」：三张盘上文件逐字节相同、行数不变。
    assert {name: _data_bytes(st, name) for name in before} == before
    assert len(st.rows("statements")) == rows_before


def test_c_anti_vacuum_without_the_criterion_b_goes_green(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空：把名字位判据摘掉（恒「没主」）⇒ 第二条同名命题照常落。

    这一条证明 b 的红是这一格造成的，不是别的闸（bits / 洗格式 / 同一性）碰巧挡的。
    """
    st = _ws(tmp_path)
    _register(st, _payload(LABEL, "设 G 是有限群；则 n_p 整除 m。"))
    real = SL.label_owner

    def _never_taken(**kw):
        got = real(**kw)
        got.update(taken=False, owners=[], owned_by="",
                   why="反真空：把名字位这一格摘掉（恒「没主」）")
        return got

    monkeypatch.setattr(SL, "label_owner", _never_taken)
    dup = _register(st, _payload(LABEL, "设 P 是 p-Sylow 子群；则 n_p = [G:N(P)]。"))
    assert dup["checked"] is True and dup["created"] is True, dup
    assert [r["label"] for r in st.rows("statements")] == [LABEL, LABEL]


def test_e_relabel_after_abandon_is_still_allowed(tmp_path: pathlib.Path) -> None:
    """负控：放弃旧的、再用同一个名字登记新的 —— 这是既有的换号路，判据不许挡。

    `statementabandon.relabel_events` 就是按同名把这两行读成一次换号的；判据只看
    `active` 行，正是为了不把这条路堵死。这里把旧那一行就地置成 `abandoned`
    （放弃理由的闸是另一条判据，本文件不测它）。
    """
    st = _ws(tmp_path)
    first = _register(st, _payload(LABEL, "设 G 是有限群；则 n_p 整除 m。"))
    row = dict(st.rows("statements")[0])
    row["status"] = "abandoned"
    #: 放弃标记的形状由唯一实现拼（`statementabandon`）；这一条只造历史行的状态。
    from agentflow import statementabandon as SA

    row["quote_reason"] = SA.abandon_marker(
        at="2026-01-01T00:00:00+08:00",
        reason=SA.structured_reason(
            kind="difficulty", basis="这一条按原表述是假的，重述之后另登记。",
            difficulty="重述需要先补一条引理。",
            salvaged=[{"stmt_id": first["stmt_id"], "why": "重述之后另登记"}])
    )
    with st.tx("statements", actor="test") as tx:
        tx.upsert("statements", row)
    relabel = _register(st, _payload(LABEL, "设 P 是 p-Sylow 子群；则 n_p = [G:N(P)]。"))
    assert relabel["checked"] is True and relabel["created"] is True, relabel
    assert relabel["stmt_id"] != first["stmt_id"], (first, relabel)
    assert sorted(r["status"] for r in st.rows("statements")) == ["abandoned", "active"]


# ---------------------------------------------------------------- d 只读回放


def _same_label_groups(project: str) -> list[list[dict]]:
    """一个工作区里同名（归一后）的 label 分组（纯读）。"""
    doc = json.loads((PROJECTS / project / "data" / "statements.json")
                     .read_text(encoding="utf-8"))
    groups: dict[str, list[dict]] = {}
    for row in doc.get("rows") or []:
        key = SL.T.normalize(str(row.get("label") or ""))
        if not key:
            continue
        groups.setdefault(key, []).append({
            "stmt_id": row.get("stmt_id"), "label": row.get("label"),
            "status": row.get("status"), "kind": row.get("kind")})
    return [g for g in groups.values() if len(g) > 1]


@pytest.mark.parametrize("project,ids", [
    ("sylow-4", {"000062", "000063"}),
    ("lp-ball-18", {"000060", "000065"}),
])
def test_d_field_replay_names_the_two_duplicates(project: str, ids: set[str]) -> None:
    """只读回放：现盘两处同名都要被点名（并读它们的 status —— 一档 active 一档换号）。"""
    path = PROJECTS / project / "data" / "statements.json"
    if not path.is_file():
        pytest.skip(f"盘上没有 {project} 工作区（projects/ 不随交付物走）")
    before = path.read_bytes()
    groups = _same_label_groups(project)
    hits = [g for g in groups if {one["stmt_id"] for one in g} & ids]
    assert hits, (project, groups)
    assert {one["stmt_id"] for one in hits[0]} == ids, hits[0]
    #: 两处名字逐字相同（这是这条缺陷的读数本身）。
    assert len({one["label"] for one in hits[0]}) == 1, hits[0]
    #: 只读：一个字节都不写。
    assert path.read_bytes() == before
    if project == "sylow-4":
        #: 两条都是 active ⇒ 写入期判据会拒掉后来那一条。
        assert {one["status"] for one in hits[0]} == {"active"}, hits[0]
    else:
        #: 一条 active、一条 abandoned ⇒ 换号形状（历史；只报不改）。
        assert {one["status"] for one in hits[0]} == {"active", "abandoned"}, hits[0]
