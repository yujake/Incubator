# -*- coding: utf-8 -*-
"""判据 · B 的收工读数要点名「抽了但零引用的概念」（2026-12-02，真机第二趟）。

## 现场（R1 复算见 `temp/fix-mmenu/REPORT.md` §2）

`projects/paper-rewrite-3` 的第二趟：`statements` 从 29 行涨到 176 行，新增 147 行里
140 条是 `origin=external_lit` 的概念（按文献 49/30/29/21/9/1/1，6 批，峰值 30 条/分钟）；
而这 140 条一条都没有出现在 `dependencies` 的任何一头，141/147 条新增命题
`proof_text` 为空。文献抽取本身是设计，"抽完不落用途"是缺陷
（`temp/forensic-inherit/REPORT.md` Q3）。

## 这一条钉什么（对应任务判据 d / e / f / g / h）

| 判据 | 钉什么 | 反真空 |
|---|---|---|
| d | 造「抽 20 条概念、0 条进依赖面」⇒ 收工读数点名：条数 + 前 5 个号 | 把引用判定换成"恒不点名" ⇒ d 红 |
| e | 反真空就是 d 的另一端（只打 `conceptusage.orphan_ids` 这一处桩） | — |
| f | 正控：抽了且被依赖面引用 ⇒ 不点名 | — |
| g | 存量只读：p2 / p3 的数据跑同一份读数 ⇒ p3 那份点名 140 条 | — |
| h | 三态：引用判定读不成 ⇒ `unknown`（不折成「零引用 0 条」） | 折叠之后判据必须红 |

## 判据怎么读

只看 `AgentLoop._prompt` 的返回文本里那一段（规矩 R7：读渲染面，不读声明面）。
"""
from __future__ import annotations

import json
import pathlib

import pytest

from agentflow import conceptusage as CU
from agentflow import schema as S
from agentflow.agent_loop import AgentLoop
from agentflow.store import Store

from conftest import seed_statement_row

#: 判据 d 的锚：这一段的名字（逐字）。
BLOCK_ANCHOR = "【零引用概念（收工读数）】"


class _Spend:
    usd = 0.0


class _Seam:
    spend = _Spend()
    usd_budget = None

    def budget_limit(self) -> None:
        return None


def _ws(tmp_path: pathlib.Path, *, concepts: int = 20) -> dict:
    """最小工作区：B 从文献里抽了 `concepts` 条概念，依赖面一条边都没有。"""
    root = tmp_path / "ws"
    store = Store(root)
    store.init()
    rows = []
    for i in range(concepts):
        rows.append(seed_statement_row(
            store, statement_full=f"文献里的第 {i} 个术语", kind="concept",
            label=f"术语 {i}", origin="external_lit", source_lit_id="000000"))
    return {"root": root, "store": store, "rows": rows}


def _loop(role: str, env: dict, task: str = "把这几篇文献里的概念收进来") -> AgentLoop:
    loop = AgentLoop(role=role, session_root=env["root"], registry=None, seam=_Seam(),
                     sid="t-b-concepts", store=env["store"],
                     workspace_root=str(env["root"]))
    loop.task_text = task
    return loop


def _named_ids(text: str) -> list[str]:
    """从读数里抠出被点名的 `stmt:` 号（判据 d / f 的共同读点）。"""
    import re

    return re.findall(r"stmt:(\d{6})", text)


def _d_problems(text: str, *, expected_count: int, expected_ids: list[str]) -> list[str]:
    """判据 d 的读点（正控与反真空喂同一条）：条数 + 前 5 个号都得在。"""
    bad: list[str] = []
    if BLOCK_ANCHOR not in text:
        bad.append("没有「零引用概念（收工读数）」这一段")
    if f"零引用 {expected_count} 条" not in text:
        bad.append(f"读数里没有「零引用 {expected_count} 条」")
    named = _named_ids(text)
    if not named:
        bad.append("读数里一个号都没点")
    for want in expected_ids:
        if want not in named:
            bad.append(f"前 5 个号里少了 stmt:{want}")
    return bad


# ---------------------------------------------------------------- d：点名（条数 + 前 5 个号）
def test_d_the_readout_names_orphan_concepts_with_count_and_ids(
        tmp_path: pathlib.Path) -> None:
    """d：20 条概念、0 条进依赖面 ⇒ 收工读数点名「零引用 20 条」+ 前 5 个号。"""
    env = _ws(tmp_path)
    wanted = [str(r["stmt_id"]) for r in env["rows"][:5]]
    loop = _loop("B", env)
    block = loop._concept_block()

    assert BLOCK_ANCHOR in block, block
    assert _d_problems(block, expected_count=20, expected_ids=wanted) == [], (
        block, _d_problems(block, expected_count=20, expected_ids=wanted))
    # 读数里逐字写着"下一轮只为将被用到的概念落行"（不是建议，是约束）
    assert "只为「将被用到」的概念落行" in block, block
    # 渲染面：它必须真的进 `_prompt`（B 那一趟的提示词）
    prompt = loop._prompt([], step=0)
    assert block.strip() in prompt, prompt[-2000:]
    # 角色分开：M 那一趟拿不到这一段（同一份 store，只是角色不同）
    assert _loop("M", env)._concept_block() == ""


# ---------------------------------------------------------------- e：反真空（恒不点名 ⇒ d 红）
def test_e_a_judgment_that_never_names_anything_turns_d_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """e：把引用判定改成"恒不点名" ⇒ d 的读点必须红。

    只打一处桩（`conceptusage.orphan_ids`）：它是这条判据唯一的实现点。
    """
    env = _ws(tmp_path)
    wanted = [str(r["stmt_id"]) for r in env["rows"][:5]]
    loop = _loop("B", env)
    assert _d_problems(loop._concept_block(), expected_count=20,
                       expected_ids=wanted) == []

    monkeypatch.setattr(CU, "orphan_ids", lambda *_a, **_k: [])
    folded = loop._concept_block()
    assert "零引用 0 条" in folded, folded
    assert _d_problems(folded, expected_count=20, expected_ids=wanted) != [], (
        "「恒不点名」之后判据 d 仍然绿 ⇒ d 是橡皮图章：" + folded)


# ---------------------------------------------------------------- f：正控（被引用 ⇒ 不点名）
def test_f_a_concept_used_by_the_dependency_surface_is_not_named(
        tmp_path: pathlib.Path) -> None:
    """f：抽了且被依赖面引用的那一条不点名；同一批里没被引用的照旧点名。"""
    env = _ws(tmp_path, concepts=2)
    used, unused = env["rows"][0], env["rows"][1]
    dep = S.Dependency(
        dep_id="000000", used_by="stmt:" + str(used["stmt_id"]), kind="definition",
        label="术语 0", status="closed", source_stmt_id=str(used["stmt_id"]),
        created_at=S.now_iso())
    dep.validate()
    with env["store"].tx("dependencies", actor="test", note="fixture") as tx:
        tx.upsert("dependencies", dep.to_dict(), note="fixture")

    block = _loop("B", env)._concept_block()
    named = _named_ids(block)
    assert str(unused["stmt_id"]) in named, block
    assert str(used["stmt_id"]) not in named, (
        "被依赖面引用的概念被当成零引用了（方向反了）：" + block)
    assert "零引用 1 条" in block, block


def test_f_a_workspace_whose_concepts_are_all_used_shows_a_zero_reading(
        tmp_path: pathlib.Path) -> None:
    """f（续）：全都用到 ⇒ 读数写「零引用 0 条」，一个号都不点名。"""
    env = _ws(tmp_path, concepts=1)
    only = env["rows"][0]
    dep = S.Dependency(
        dep_id="000000", used_by="stmt:" + str(only["stmt_id"]), kind="definition",
        label="术语 0", status="closed", source_stmt_id=str(only["stmt_id"]),
        created_at=S.now_iso())
    dep.validate()
    with env["store"].tx("dependencies", actor="test", note="fixture") as tx:
        tx.upsert("dependencies", dep.to_dict(), note="fixture")

    block = _loop("B", env)._concept_block()
    assert "零引用 0 条" in block, block
    assert _named_ids(block) == [], block


# ---------------------------------------------------------------- h：三态（读不成 ⇒ unknown）
def test_h_an_unreadable_dependency_surface_is_unknown_not_zero(
        tmp_path: pathlib.Path) -> None:
    """h：引用判定读不成 ⇒ `state=unknown`，读数写「没查成」，绝不折成「零引用 0 条」。"""
    env = _ws(tmp_path)

    class _Broken(Store):
        def rows(self, name: str) -> list:
            if name == "dependencies":
                raise OSError("依赖表读不出来")
            return super().rows(name)

    broken = _Broken(env["root"])
    got = CU.concept_usage(broken)
    assert got["checked"] is False, got
    assert got["state"] == "unknown", got
    assert got["orphan_count"] is None, got
    assert got["orphans"] is None, got
    assert "dependencies 表读不出来" in got["why"], got

    block = CU.render_concept_block(got)
    assert "没查成" in block, block
    assert "零引用 0 条" not in block, block
    assert _named_ids(block) == [], block

    # 负控（折叠）：把同一份读数改回「查过了、零引用 0 条」⇒ 上面那条判据必须红
    folded = {**got, "checked": True, "state": "computed", "orphan_count": 0,
              "orphans": [], "sample": [], "why": ""}
    with pytest.raises(AssertionError):
        assert folded["state"] == "unknown"


def test_h_an_unreadable_statements_table_is_unknown_too(tmp_path: pathlib.Path) -> None:
    """h（续）：`statements` 读不出来也走同一档（两张表任一断了都判不了）。"""
    env = _ws(tmp_path)

    class _Broken(Store):
        def rows(self, name: str) -> list:
            if name == "statements":
                raise OSError("命题表读不出来")
            return super().rows(name)

    got = CU.concept_usage(_Broken(env["root"]))
    assert got["checked"] is False and got["state"] == "unknown", got
    assert got["orphan_count"] is None, got


# ---------------------------------------------------------------- g：存量（只读跑 p2 / p3）
def _project_dir(name: str) -> pathlib.Path:
    root = pathlib.Path(__file__).resolve().parents[2] / "projects" / name
    assert root.is_dir(), f"存量工作区不在盘上：{root}（判据 g 要求只读跑它）"
    return root


def _mtime_ns(prj: pathlib.Path) -> dict[str, int]:
    return {name: (prj / "data" / f"{name}.json").stat().st_mtime_ns
            for name in ("statements", "dependencies")}


def test_g_the_stock_workspace_is_read_only_and_names_140(
        tmp_path: pathlib.Path) -> None:
    """g：存量只读跑（p2 / p3）⇒ p3 那份点名 140 条，p2 是 0 条（它一条 external_lit 都没有）。

    不要求它"变绿"：这一条只是把存量读数读出来 —— 零引用 140 是现在的事实，
    收工读数把它点出来，处置由 B / M 判。
    """
    _base = pathlib.Path(__file__).resolve().parents[2] / "projects"
    if not (_base / "paper-rewrite-3").is_dir() or not (_base / "paper-rewrite-2").is_dir():
        pytest.skip("本地存量工作区 projects/paper-rewrite-2|3 不在盘上（projects/ 不入库），判据 g 无法运行")
    prj3 = _project_dir("paper-rewrite-3")
    before = _mtime_ns(prj3)
    got = CU.concept_usage(Store(prj3))
    after = _mtime_ns(prj3)

    assert got["checked"] is True and got["state"] == "computed", got
    assert got["concepts_total"] == 150, got
    assert got["from_lit_total"] == 140, got
    assert got["orphan_count"] == 140, got
    assert got["sample"] == ["000029", "000030", "000031", "000032", "000033"], got
    block = CU.render_concept_block(got)
    assert _d_problems(block, expected_count=140, expected_ids=got["sample"]) == [], (
        block, _d_problems(block, expected_count=140, expected_ids=got["sample"]))
    # 只读：两份表一个字节都没动（mtime 是同一条判据最便宜的形态）
    assert before == after, (before, after)

    prj2 = _project_dir("paper-rewrite-2")
    got2 = CU.concept_usage(Store(prj2))
    assert got2["checked"] is True, got2
    assert got2["from_lit_total"] == 0, got2
    assert got2["orphan_count"] == 0, got2
    assert CU.render_concept_block(got2) == ""   # 没有 external_lit 概念 ⇒ 不往 B 的上下文里塞噪音
