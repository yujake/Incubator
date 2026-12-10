# -*- coding: utf-8 -*-
"""判据（E / 并发 P1）：同一稿件路径写互斥 —— 两条 task 不许共用一个文件名。

现场（`temp/analysis/10-concurrency-budget.md` §2.1）：两个并行的 F（`F#1` / `F#2`）
把稿落到同一个 `manuscripts/F/f-proof-000001.md` 上（一个起草、一个改稿+转送），两条送审
路径因此指向同一个正文 sha。改前号源只回答"盘上这个号被占了没有"，回答不了
"这一份稿归谁写" —— 第二笔会就地覆盖第一份。

2026-12-09（业主口径「每个产出者只送审自己的稿」）：互斥键是（task_id, 稿路径），
不是 actor 字符串。本文件里的两个 F 刻意同名（`agent-F-F2`，真机两个父各自名下的
第二个 F 都叫 F2），只有 task 号分得开 —— 这样这条判据量的就是绝对编码，不是名字。

选的是「受控拒」（不是「自动分号」）：走到落稿那一刻 `mid` 已经是调用方点名要写的
那一份（`product.manuscript_id` / 上一轮沿用的号），悄悄换号会把它后面的读数
（`manuscript_path(mid)` / 送审 / 收录）指到另一份稿上。自动分号只发生在"还没有号"
的分配那一支（`next_manuscript_id` 跳过别人占着的号）——判据 b 量的就是它。

判据：
1. 同路径二次落稿（另一条 task、actor 同名）⇒ 受控拒 `manuscript_path_taken`，盘上那份一个字没变；
2. 负控：两条 task 各自新开稿 ⇒ 各拿各的号、互不影响（自动分号那一半）；
3. 同一 task 续写自己的稿 ⇒ 照常（`mine`，续跑不被自己上一次的占用挡住）；
4. 反真空：把占用判据打成恒 `free` ⇒ 第 1 条必红（第二笔真的覆盖了第一份）。
"""
from __future__ import annotations

import pathlib

from agentflow import conductor as CND
from agentflow import manuscriptids as MID
from agentflow.agent_f import AgentF
from agentflow.store import Store

FULL = "设 G 是 3-正则群；则弦长函数不是常值。"
SG = {"sid": "s1", "text": "证明弦长函数非常值"}
PLAN = {"plan_id": "p-1"}

#: 两条 task 的绝对编码（actor 刻意同名：真机两个父各自名下的第二个 F 都是这个 actor）。
TASK_ONE = "t-000131"
TASK_TWO = "t-000178"


def _product(tag: str) -> dict:
    return {"proposition": f"{FULL}（{tag}）",
            "steps": [{"text": f"第 1 步：{tag}", "cites": []},
                      {"text": f"第 2 步：{tag}", "cites": []}]}


def _writer(st: Store, name: str) -> AgentF:
    """一个 F 写者：`actor` 就是 host 造的写者身份（真机 F2 这个名字两条 task 都叫）。"""
    return AgentF(st, config={"workspace_root": str(st.root)}, actor=name)


def _env(tmp_path: pathlib.Path) -> tuple[Store, AgentF, AgentF]:
    st = Store(tmp_path / "ws")
    st.init()
    return st, _writer(st, "agent-F-F2"), _writer(st, "agent-F-F2")


def _write(f: AgentF, task_id: str, *args, **kwargs) -> dict:
    """以一条 task 的绝对编码写（`calling_as` 是运行期唯一的号源；名字只作展示）。"""
    with CND.calling_as(task_id, "F", instance="F2"):
        return f.proof_manuscript(*args, **kwargs)


def test_another_task_cannot_take_the_same_manuscript_path(tmp_path: pathlib.Path) -> None:
    """同路径二次落稿（另一条 task，actor 同名）⇒ 受控拒，盘上那份一个字没变。"""
    st, f1, f2 = _env(tmp_path)
    first = _write(f1, TASK_ONE, _product("甲"), sg=SG, plan=PLAN)
    assert first["ok"] is True, first
    rel, mid = str(first["path"]), str(first["manuscript_id"])
    before = (pathlib.Path(st.root) / rel).read_text(encoding="utf-8")

    second = _write(f2, TASK_TWO, _product("乙"), sg=SG, plan=PLAN, manuscript_id=mid)

    assert second["ok"] is False, second
    assert second["refused"] == "manuscript_path_taken", second
    assert second["kind"] == "manuscript_path_taken", second
    assert second["written"] is False, second
    assert str(second["path"]) == rel, second
    # 拒信点名的是绝对编码（那条 task 的号），不是 actor / 名册名。
    assert TASK_ONE in str(second["why"]), second["why"]
    assert (pathlib.Path(st.root) / rel).read_text(encoding="utf-8") == before, (
        "被拒之后盘上那份稿还是被改了 —— 互斥没生效")
    # 占用登记读得出来：这一份归 TASK_ONE。
    got = MID.claim_for_write(st.root, rel, owner="agent-F-F2", task_id=TASK_ONE,
                              instance_code=TASK_ONE)
    assert got["state"] == "mine", got
    got_other = MID.claim_for_write(st.root, rel, owner="agent-F-F2", task_id=TASK_TWO,
                                    instance_code=TASK_TWO)
    assert got_other["state"] == "other", got_other


def test_two_tasks_each_open_their_own_manuscript(tmp_path: pathlib.Path) -> None:
    """负控：两条 task 各自新开稿 ⇒ 各拿各的号（自动分号），互不影响。"""
    st, f1, f2 = _env(tmp_path)
    one = _write(f1, TASK_ONE, _product("甲"), sg=SG, plan=PLAN)
    two = _write(f2, TASK_TWO, _product("乙"), sg=SG, plan=PLAN)

    assert one["ok"] is True and two["ok"] is True, (one, two)
    assert one["path"] != two["path"], (one["path"], two["path"])
    assert one["manuscript_id"] != two["manuscript_id"], (one, two)
    assert (pathlib.Path(st.root) / one["path"]).is_file()
    assert (pathlib.Path(st.root) / two["path"]).is_file()


def test_the_same_task_may_rewrite_its_own_manuscript(tmp_path: pathlib.Path) -> None:
    """同一 task 续写自己的稿 ⇒ 照常（`mine`）：续跑不被自己上一次的占用挡住。"""
    st, f1, _f2 = _env(tmp_path)
    first = _write(f1, TASK_ONE, _product("甲"), sg=SG, plan=PLAN)
    assert first["ok"] is True, first
    again = _write(f1, TASK_ONE, _product("甲改"), sg=SG, plan=PLAN,
                   manuscript_id=str(first["manuscript_id"]))
    assert again["ok"] is True, again
    assert again["path"] == first["path"], (again, first)
    assert "甲改" in (pathlib.Path(st.root) / str(again["path"])).read_text(encoding="utf-8")


def test_anti_vacuum_stubbing_the_occupancy_judge_lets_it_overwrite(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """反真空：占用判据打成恒 free ⇒ 第二笔真的覆盖第一份（第 1 条必红）。"""
    st, f1, f2 = _env(tmp_path)
    first = _write(f1, TASK_ONE, _product("甲"), sg=SG, plan=PLAN)
    assert first["ok"] is True, first
    rel, mid = str(first["path"]), str(first["manuscript_id"])
    monkeypatch.setattr(MID, "claim_for_write",
                        lambda *a, **kw: {"checked": True, "state": "free",
                                          "rel": str(kw.get("rel") or a[1]),
                                          "holder": {}, "why": "打桩：恒 free"})

    second = _write(f2, TASK_TWO, _product("乙"), sg=SG, plan=PLAN, manuscript_id=mid)

    assert second["ok"] is True, ("打桩之后仍然被拒 —— 打桩没生效，反真空不成立", second)
    body = (pathlib.Path(st.root) / rel).read_text(encoding="utf-8")
    assert "乙" in body, ("打桩之后第二笔没有覆盖 —— 反真空不成立", body[:200])
