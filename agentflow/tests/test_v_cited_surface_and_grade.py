# -*- coding: utf-8 -*-
"""p341 那三条口径要「工具做得到」：等级派生列 + 被引面只读口 + 短名解析。

## 现场（审计 `temp/audit-ghv/REPORT.md` §2.3 / §4.1，2026-11-28）

p341 的三条口径里有两条工具面做不到（这是"提示词与工具能力矛盾"，按工具面修）：

| # | 口径（改前 `specs/v.py:244-256`） | 工具面的硬读数 |
|---|---|---|
| ① | 「台账里其它命题只读被引面」 | 没有一件工具返回"被引面"：`fs.read` 只吃路径；`table.get` 取整行（带 `statement_full` + `proof_text`，真机 4266 B / 34 键） |
| ② | 「等级 `pre_theorem` 及以上当既定事实」 | `schema.Statement` 没有 `grade` 列（23 字段），盘上只有历史列 `evidence_kind` + 五位 `bits` ⇒ 模型读不到等级 |
| ③ | 「只判送来的那份稿」 | 判断口做到了（`v_prompt.cold_start_prompt` 只收命题/证明/读数/引文），循环侧没有"只读这份"的界 |

H 那一侧：`own.review` / `own.review_report` / `own.verify_fixes` 是 `write_local` ⇒ 被只读面
`for_role` 剥掉（`p23_own.py`：注入后在面上=False；真机 `own.*` 0 次 / 68 趟），而短名解析只映
`own.<短名>` ⇒ 照手册喊 `review` / `review_report` 一律 `unknown_tool`（真机 30 次失败里 13 次）。

## 判据（a–h，含两条反真空）

| # | 判据 | 造的是什么现场 |
|---|---|---|
| a | `table.get(statements)` 的返回里有 `grade`，值与 `bits` 现算一致 | 两条等级不同的在册命题 |
| b | 反真空：把 `grade` 派生摘掉 ⇒ a 红 | 打桩那一格派生 |
| c | `verify.cited_surface` 的返回里没有 `proof_text`，每条有五格 | 一份引用两条命题的稿 |
| d | 它只给 V（`for_role("V")` 有、`for_role("B")` / `("H")` 没有） | 三张真装配出来的角色面 |
| e | 读不到 ⇒ `checked=False` + `why`（三态：读不成 / 读成了但空 / 读到了） | 三份稿：不存在 / 依赖段坏 / 没有依赖段 |
| f | 渲染后的 V 提示词提到 `cited_surface` 与 `grade`，且不再教做不到的那两句 | `AP.role_prompt_registry("V").render(...)` |
| g | H 用短名 `review` ⇒ 走到 `review.review_document`，回执带 `aliased_from` | 真 `for_role("H")` 面 + `AgentLoop._do_tool` |
| h | 反真空：摘掉短名映射 ⇒ g 红 | 把那张映射打桩成空 |

零模型钱：不起进程、不联网、不碰 `projects/`。
"""
from __future__ import annotations

import json
import pathlib

import pytest

from agentflow import agent_loop as AL
from agentflow import depsection as DS
from agentflow import evidencebits as EB
from agentflow import schema as S
from agentflow.agent_loop import AgentLoop
from agentflow.store import Store
from agentflow.tools import build_registry
from agentflow.tools import table_tools as TT

TS = "2026-11-28T00:00:00+08:00"

#: 两条在册命题：一条有签（现算 `pre_theorem`）、一条只有正文（现算 `conjecture`）。
ROWS: tuple[dict, ...] = (
    {"stmt_id": "000001", "origin": "own_result", "kind": "theorem",
     "label": "引理 A", "statement_text": "设 G 是有限群；则 A 成立。",
     "statement_full": "设 G 是有限群；则 A 成立。", "proof_text": "1. 由定义得。",
     "quote_reason": "夹具：这一格不参与本轮判据", "quote_verified": None,
     "status": "active", "created_at": TS, "created_by": "fixture",
     "bits": {"proof": True, "reviewed": True}},
    {"stmt_id": "000002", "origin": "own_result", "kind": "theorem",
     "label": "引理 B", "statement_text": "设 G 是有限群；则 B 成立。",
     "statement_full": "设 G 是有限群；则 B 成立。", "proof_text": "1. 由定义得。",
     "quote_reason": "夹具：这一格不参与本轮判据", "quote_verified": None,
     "status": "active", "created_at": TS, "created_by": "fixture",
     "bits": {"proof": True}},
)

#: 引用了两条命题的那一份稿（依赖段登记 000001、正文另点 000002）。
MANUSCRIPT = "manuscripts/F/f-proof-000009.md"


def _workspace(tmp_path: pathlib.Path) -> Store:
    """一个工作区：两条在册命题 + 一份引用它们的证明稿。

    行是直接写盘的（与 `tests/test_table_list_projects_fields.py::_ws` 同一条做法）：
    写侧对 `bits` 的形状闸要求凭据那几格，而这一组要量的是读侧现算等级。
    """
    ws = tmp_path / "ws"
    store = Store(ws)
    store.init()
    path = ws / "data" / str(S.TABLES["statements"]["file"])
    path.write_bytes((json.dumps(
        {"schema_version": S.SCHEMA_VERSION, "rows": list(ROWS)},
        ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    target = ws / MANUSCRIPT
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes((
        "# 证明手稿\n\n\n## 命题\n\n若 A 与 B 成立，则 A 成立。\n\n"
        "## 证明\n\n1. 由引理 A 直接得到。\n2. 再由 stmt:000002 得到。\n\n"
        + DS.render_dependency_section(
            [{"quote": "由引理 A", "stmt_id": "000001", "step": 1}])
    ).encode("utf-8"))
    return store


@pytest.fixture()
def env(tmp_path: pathlib.Path):
    """`(registry, store)`：工具面与门店两边对照（与既有 table 判据同一形态）。"""
    store = _workspace(tmp_path)
    return build_registry(store=store, workspace_root=store.root).registry, store


def _recomputed(sid: str) -> str:
    """等级的第二份算法（判据侧独立现算）：直接问 `evidencebits` 那一位。"""
    row = next(x for x in ROWS if x["stmt_id"] == sid)
    return str(EB.bits_from_row(row).get("grade") or "")


def _expect_grade_is_the_recomputed_one(reg, sid: str) -> dict:
    """a 的那条判据本体（抽成函数：b 要拿它当反真空的靶子）。

    两件事一起判：① `grade` 这一格真的在返回里（改前 34 键里没有它）；
    ② 它的值等于另一条路现算的等级（不是写死的一张表，也不是历史列 `evidence_kind`）。
    """
    got = reg.call("table.get", role="V", table="statements", id=sid)
    assert got.ok, (got.error, got.meta)
    row = dict(got.data or {})
    assert "grade" in row, (
        f"`table.get(statements)` 的返回里没有 `grade`：{sorted(row)}")
    expected = _recomputed(sid)
    assert expected, f"夹具坏了：{sid} 的现算等级是空的"
    assert row["grade"] == expected, (
        f"{sid}：返回的 grade={row['grade']!r}，而按 bits 现算 {expected!r}")
    return row


# ============================================================ a 等级派生列


def test_a_table_get_carries_a_grade_column_computed_from_bits(env) -> None:
    """a：`table.get(statements)` 带 `grade`，值与 `bits` 现算一致（两条不同等级）。"""
    reg, _store = env
    got = {sid: _expect_grade_is_the_recomputed_one(reg, sid)
           for sid in ("000001", "000002")}
    # 两条的等级必须真的不同 —— 否则"值一致"可能只是两处都写了同一个常量。
    assert got["000001"]["grade"] != got["000002"]["grade"], got
    assert got["000001"]["grade"] == "pre_theorem", got["000001"]["grade"]
    assert got["000002"]["grade"] == "conjecture", got["000002"]["grade"]
    # 派生格不进盘：盘上那一行没有 `grade` 这一列（不新增表字段）。
    assert all("grade" not in row for row in ROWS), "夹具把 grade 写进盘了"


def test_a2_the_grade_can_be_projected_by_name(env) -> None:
    """a2：投影能点名 `grade`（派生列在 `_DERIVED_ROW_KEYS` 里，否则点它会受控拒）。"""
    reg, _store = env
    got = reg.call("table.list", role="V", table="statements",
                   fields=["stmt_id", "grade"], limit=5)
    assert got.ok, (got.error, got.meta)
    rows = list(got.data.get("rows") or [])
    assert rows, got.data
    for row in rows:
        assert set(row) == {"stmt_id", "grade"}, row
        assert row["grade"] == _recomputed(str(row["stmt_id"])), row


# ============================================================ b 反真空


def test_b_removing_the_grade_derivation_makes_a_red(
        env, monkeypatch: pytest.MonkeyPatch) -> None:
    """b 反真空：把 `grade` 那一格派生摘掉 ⇒ a 的判据必须红。

    造法：打桩 `table_tools._statement_grade_of`（`_with_proof_routes` 现算等级的唯一
    转发点）成"恒空串"。空串是「判不了」，而 a 要求它等于现算值 ⇒ 必红。
    """
    reg, _store = env
    # 正控：摘之前 a 的判据是绿的（否则这条反真空证明不了任何事）。
    _expect_grade_is_the_recomputed_one(reg, "000001")

    monkeypatch.setattr(TT, "_statement_grade_of", lambda row: "", raising=True)
    with pytest.raises(AssertionError):
        _expect_grade_is_the_recomputed_one(reg, "000001")


# ============================================================ c 被引面：五个键、没有 proof_text


def test_c_cited_surface_has_the_five_fields_and_no_proof_text(env) -> None:
    """c：`verify.cited_surface` 每条只有五格，整份返回里没有 `proof_text`。"""
    reg, _store = env
    got = reg.call("verify.cited_surface", role="V", proof_manuscript=MANUSCRIPT)
    assert got.ok, (got.error, got.meta)
    data = dict(got.data or {})
    assert data.get("checked") is True, data
    items = list(data.get("surface") or [])
    assert [it["stmt_id"] for it in items] == ["000001", "000002"], items
    for item in items:
        assert set(item) == {"stmt_id", "label", "statement_text", "grade", "dep_quote"}, item
        assert item["grade"] == _recomputed(item["stmt_id"]), item
    # 依赖段登记的那一条带 F 的原话；正文才点到的那一条没有那句话（空串，不是"说无关"）。
    assert items[0]["dep_quote"] == "由引理 A", items[0]
    assert items[1]["dep_quote"] == "", items[1]
    # 反真空的那一半：整份返回（含嵌套）里不许出现 proof_text 这个键，
    # 也不许把被审稿/台账那一行的证明正文搬进来。
    blown = json.dumps(data, ensure_ascii=False)
    assert "proof_text" not in blown, blown[:400]
    assert "1. 由定义得。" not in blown, "被引面里混进了证明全文：" + blown[:400]
    # 体积读数：一行的 table.get 比它大得多（真机 4266 B / 34 键），而被引面只有几百字节。
    row = reg.call("table.get", role="V", table="statements", id="000001")
    assert len(blown.encode("utf-8")) < len(
        json.dumps(dict(row.data or {}), ensure_ascii=False).encode("utf-8"))


# ============================================================ d 只给 V


def test_d_the_cited_surface_is_on_the_v_surface_only(env) -> None:
    """d：`for_role("V")` 有它；B / H 的角色面上没有（同一份真装配里取三张面）。"""
    reg, _store = env
    faces = {role: {s.name for s in reg.for_role(role)} for role in ("V", "B", "H")}
    assert "verify.cited_surface" in faces["V"], sorted(faces["V"])
    assert "verify.cited_surface" not in faces["B"], sorted(faces["B"])
    assert "verify.cited_surface" not in faces["H"], sorted(faces["H"])
    assert tuple(reg.get("verify.cited_surface").roles) == ("V",), (
        reg.get("verify.cited_surface").roles)
    assert reg.get("verify.cited_surface").side_effect == "read", (
        reg.get("verify.cited_surface").side_effect)


# ============================================================ e 三态


def test_e_a_reading_that_does_not_happen_says_so(env) -> None:
    """e：读不到 ⇒ `checked=False` + `why`（不许折成"这一份稿没有引用"）。"""
    reg, store = env
    # ① 路径不存在
    missing = reg.call("verify.cited_surface", role="V",
                       proof_manuscript="manuscripts/F/nope.md")
    assert missing.ok is True, "读不到不是工具失败（与 verify.verify_proof 同一纪律）"
    data = dict(missing.data or {})
    assert data.get("checked") is False, data
    assert str(data.get("why") or "").strip(), data
    assert "nope.md" in str(data.get("why") or ""), data
    assert data.get("surface") == [], data
    # ② 依赖段读不懂（表格缺列）⇒ 也是没查成
    bad_rel = "manuscripts/F/f-proof-000011.md"
    bad = pathlib.Path(store.root) / bad_rel
    bad.write_bytes((
        "## 命题\n\n甲。\n\n## 证明\n\n1. 由引理 A 得。\n\n"
        "## 依赖\n\n| 引用 |\n|---|\n| 由引理 A |\n"
    ).encode("utf-8"))
    broken = dict(reg.call("verify.cited_surface", role="V",
                           proof_manuscript=bad_rel).data or {})
    assert broken.get("checked") is False, broken
    assert "依赖" in str(broken.get("why") or ""), broken
    # ③ 对照：稿在、依赖段没有、但正文点了在册命题 ⇒ 这是"查过了"（有那一条），
    #    不是"没查成"：三态的第二档不许被折进第一档。
    ok_rel = "manuscripts/F/f-proof-000012.md"
    pathlib.Path(store.root, ok_rel).write_bytes(
        "## 命题\n\n甲。\n\n## 证明\n\n1. 由 stmt:000001 得。\n".encode("utf-8"))
    read = dict(reg.call("verify.cited_surface", role="V",
                         proof_manuscript=ok_rel).data or {})
    assert read.get("checked") is True, read
    assert [it["stmt_id"] for it in (read.get("surface") or [])] == ["000001"], read
    # ④ 空手稿（没有证明正文）⇒ 第三档：读不成，且不许冒充"没有引用"
    empty_rel = "manuscripts/F/f-proof-000013.md"
    pathlib.Path(store.root, empty_rel).write_bytes(b"")
    empty = dict(reg.call("verify.cited_surface", role="V",
                          proof_manuscript=empty_rel).data or {})
    assert empty.get("checked") is False, empty
    assert str(empty.get("why") or "").strip(), empty
    # ⑤ 不是 UTF-8 的那一份（二进制稿）⇒ 同样是"读不出来"，不许逃成工具层的 unexpected
    binary_rel = "manuscripts/F/f-proof-000014.md"
    pathlib.Path(store.root, binary_rel).write_bytes(b"\xff\xfe\x00\x01\x80\x81")
    binary = reg.call("verify.cited_surface", role="V", proof_manuscript=binary_rel)
    assert binary.ok is True, (binary.error, binary.meta)
    got_binary = dict(binary.data or {})
    assert got_binary.get("checked") is False, got_binary
    assert str(got_binary.get("why") or "").strip(), got_binary


# ============================================================ f 渲染面


def _v_prompt(reg) -> str:
    """V 的渲染面（R7：看渲染之后的那一份，不看 `specs/v.py` 的源串）。"""
    from agentflow import agent_prompts as AP

    return AP.role_prompt_registry("V", registry=reg).render(AP.Scope(role="V"))


def test_f_the_rendered_v_prompt_points_at_the_tool_that_does_it(env) -> None:
    """f：V 的提示词提到 `cited_surface` 与 `grade`，且不再教做不到的那两句。"""
    reg, _store = env
    text = _v_prompt(reg)
    assert "verify.cited_surface" in text, "提示词没告诉 V 被引面从哪来"
    assert "`grade`" in text, "提示词没告诉 V 等级从哪读"
    # 改前那两句（做不到的）：逐字读回来必须不在。
    for gone in ("其它命题只读被引面",
                 "要核它引的对不对，就去读那一份",
                 "读它们是**为了核对这一份**"):
        assert gone not in text, f"提示词里还留着做不到的那一句：{gone!r}"
    # 而且要说清"谁给"：被引面是工具给的、等级是那一列现算的。
    para = next((p for p in text.split("\n- ") if "被引面由工具给你" in p), "")
    assert para, "提示词里没有「被引面由工具给你」那一条"
    assert "verify.cited_surface" in para, para[:300]
    grade_para = next((p for p in text.split("\n- ") if "既定事实" in p), "")
    assert "`grade`" in grade_para and "evidence_kind" in grade_para, grade_para[:300]


# ============================================================ g / h 短名


def _h_loop(store: Store) -> AgentLoop:
    """H 这一趟的循环：注册表是真装配出来的 H 面（`own.review` 已被只读面剥掉）。"""
    from agentflow.tools import build_for_role

    face = build_for_role("H", store=store, workspace_root=store.root).registry
    assert "own.review" not in set(face.names()), (
        "夹具前提：H 的面上不该有 own.review（它 write_local，被只读面剥掉）")
    return AgentLoop(role="H", session_root=pathlib.Path(store.root), registry=face,
                     seam=None)


def _expect_short_name_reaches_its_real_tool(res: dict) -> None:
    """g 的判据本体（抽出来：h 要拿它当反真空的靶子）。"""
    assert res.get("tool") == "review.review_document", res
    assert res.get("aliased_from") == "review", res
    assert "unknown_tool" not in json.dumps(res, ensure_ascii=False), res


def test_g_a_short_action_name_reaches_the_real_tool_on_the_face(env) -> None:
    """g：H 喊短名 `review` ⇒ 走到 `review.review_document`，回执带 `aliased_from`。"""
    _reg, store = env
    loop = _h_loop(store)
    res = loop._do_tool({"name": "review", "args": {"doc_id": "000001"},
                         "why": "夹具：手册里的短名"})
    _expect_short_name_reaches_its_real_tool(res)
    # 第二个短名（真机 5 次 `review_report` + 2 次 `review.review_report` 那一档）：
    # 缺必填参数 ⇒ 工具层受控拒，但名字已经映到真工具（不是 unknown_tool）。
    rep = loop._do_tool({"name": "review_report", "args": {"doc_id": "000001"},
                         "why": "夹具：短名之二"})
    assert rep.get("tool") == "review.report", rep
    assert rep.get("aliased_from") == "review_report", rep
    assert "unknown_tool" not in json.dumps(rep, ensure_ascii=False), rep
    # 负控：没有对应真工具的短名照旧 `unknown_tool`（映射不是"什么都接"）。
    nope = loop._do_tool({"name": "no_such_action", "args": {}, "why": "负控"})
    assert nope.get("ok") is False, nope
    assert "unknown_tool" in json.dumps(nope, ensure_ascii=False), nope
    assert not nope.get("aliased_from"), nope


def test_h_removing_the_short_name_map_makes_g_red(
        env, monkeypatch: pytest.MonkeyPatch) -> None:
    """h 反真空：把短名映射摘掉 ⇒ g 的判据必须红（退回 `unknown_tool`）。"""
    _reg, store = env
    monkeypatch.setattr(AL, "_SHORT_NAME_TOOL_ALIASES", {}, raising=True)
    loop = _h_loop(store)
    res = loop._do_tool({"name": "review", "args": {"doc_id": "000001"},
                         "why": "夹具：映射摘掉之后"})
    with pytest.raises(AssertionError):
        _expect_short_name_reaches_its_real_tool(res)
    assert res.get("ok") is False, res
    assert "unknown_tool" in json.dumps(res, ensure_ascii=False), res
