# -*- coding: utf-8 -*-
"""NAMEFIX-B1 ②：`out/surfaces/` 是面池（沙箱根），归还之后不许留空槽位目录。

## 事故（2026-11-22，draft/195 #34）

`out/surfaces/t-<owner>/S<NN>/` 是父给子代理切出来的沙箱根（空目录本身是设计：
子代理没往面里写过东西，它就是空的）。但 `Secretary.surface_release` 归档之后又
`mkdir` 一个空目录放回盘上（面本来就空时则原样留着），于是每归还一次就多一个
空目录 —— 真机 26 个工作区 772 个槽位目录、585 个空（2026-11-22 复测：26 个工作区
598 个槽位目录全部空着；`lp-ball-10` 46 个 alloc 对 46 个 release）。

## 改法（不是把机制删掉）

- `surface_alloc` 照旧 `mkdir`（这一步是必须的：子代理拿到的 `fs.*` 根就是那个目录）；
- `surface_release` 归还成功后把空目录 `rmdir` 掉（只删空的；删不掉不影响归还）；
- 归档失败那一支不动目录（槽位停在"待释放"，面里的东西还在原地）。

## 判据（正控 3 / 负控 1 / 反真空 2）

- 正控①：alloc ⇒ 目录在（机制没被删掉）；
- 正控②：release（面是空的）⇒ 目录没了、池里那一格是"空闲"；
- 正控③：release（面里有东西）⇒ 东西进归档、目录没了；再 alloc ⇒ 目录按需重建且是干净的；
- 负控：归档失败 ⇒ 目录还在、槽位停在"待释放"（不许把没归档干净的面删掉）；
- 反真空①：把"归还后重建空目录"塞回盘上 ⇒ 空槽位判据必须报出来；
- 反真空②：一串 alloc/release 之后空槽位目录数不增长。
"""
from __future__ import annotations

import pathlib

from agentflow.conductor import Conductor, LocalBackend
from agentflow.secretary import Secretary, surface_dir
from agentflow.store import Store


def _env(tmp_path: pathlib.Path) -> tuple[pathlib.Path, Secretary]:
    ws = tmp_path / "ws"
    st = Store(ws)
    st.init()
    Conductor(st, policy=None, backend=LocalBackend({}))
    return ws, Secretary("M", root=ws, store=st)


def _empty_slot_dirs(ws: pathlib.Path) -> list[str]:
    """`out/surfaces/<owner>/S<NN>/` 里的空目录（这就是那批"目录垃圾"）。"""
    root = ws / "out" / "surfaces"
    if not root.is_dir():
        return []
    out: list[str] = []
    for owner_dir in sorted(p for p in root.iterdir() if p.is_dir()):
        for slot_dir in sorted(p for p in owner_dir.iterdir() if p.is_dir()):
            if not any(slot_dir.iterdir()):
                out.append(f"{owner_dir.name}/{slot_dir.name}")
    return out


# --------------------------------------------------------------- 正控


def test_alloc_still_makes_the_sandbox_root(tmp_path: pathlib.Path) -> None:
    """正控①：切面照旧建目录 —— 子代理的 `fs.*` 根就是它，这一格不许被"清空目录"带坏。"""
    ws, sec = _env(tmp_path)
    got = sec.surface_alloc(owner="t-0001", name="D1")
    assert got["problem"] == "", got
    assert pathlib.Path(got["path"]).is_dir(), got
    assert pathlib.Path(got["path"]).name == "S01", got


def test_releasing_an_empty_slot_leaves_no_directory(tmp_path: pathlib.Path) -> None:
    """正控②：面是空的 ⇒ 归还之后那个目录不许留（改前留着，这就是 585 个空目录的来源）。"""
    ws, sec = _env(tmp_path)
    got = sec.surface_alloc(owner="t-0001", name="D1")
    slot = got["slot"]
    state, why = sec.surface_release(owner="t-0001", name="D1", slot=slot)
    assert (state, why) == ("空闲", ""), (state, why)
    assert not surface_dir(ws, "t-0001", slot).exists(), (
        "归还之后槽位回池，盘上不该还留一个空的" + slot)
    assert sec.surface_state("t-0001")["free"] == [slot], sec.surface_state("t-0001")


def test_releasing_a_used_slot_archives_and_takes_the_directory_with_it(
        tmp_path: pathlib.Path) -> None:
    """正控③：面里有东西 ⇒ 进归档、目录没了；再分配同一个槽位 ⇒ 目录按需重建且干净。"""
    ws, sec = _env(tmp_path)
    got = sec.surface_alloc(owner="t-0001", name="D1")
    slot = got["slot"]
    (surface_dir(ws, "t-0001", slot) / "draft.txt").write_text("前任的草稿", encoding="utf-8")
    state, why = sec.surface_release(owner="t-0001", name="D1", slot=slot)
    assert (state, why) == ("空闲", ""), (state, why)
    assert not surface_dir(ws, "t-0001", slot).exists(), "归档之后空目录也不许留"
    archived = ws / "out" / "surfaces" / "archive" / "t-0001-D1" / "draft.txt"
    assert archived.read_text(encoding="utf-8") == "前任的草稿", archived
    again = sec.surface_alloc(owner="t-0001", want=slot, name="D2")
    assert again["problem"] == "", again
    assert pathlib.Path(again["path"]).is_dir(), "再分配时要按需把目录建回来"
    assert list(pathlib.Path(again["path"]).iterdir()) == [], "新主人拿到的面必须是干净的"


# --------------------------------------------------------------- 负控


def test_a_failed_archive_keeps_the_directory(tmp_path: pathlib.Path,
                                              monkeypatch) -> None:
    """负控：归档失败 ⇒ 目录还在、槽位停在"待释放"（不许删掉没归档干净的面）。"""
    ws, sec = _env(tmp_path)
    got = sec.surface_alloc(owner="t-0001", name="D1")
    slot = got["slot"]
    (surface_dir(ws, "t-0001", slot) / "x.txt").write_text("有内容", encoding="utf-8")

    import shutil as _sh

    def boom(*_a, **_kw):
        raise OSError("注入的归档故障")

    monkeypatch.setattr(_sh, "move", boom)
    state, why = sec.surface_release(owner="t-0001", name="D1", slot=slot)
    assert state == "待释放" and why, (state, why)
    assert surface_dir(ws, "t-0001", slot).is_dir(), "没归档干净就不许把面删掉"
    assert (surface_dir(ws, "t-0001", slot) / "x.txt").is_file(), "面里的东西还在原地"


# --------------------------------------------------------------- 反真空


def test_an_empty_slot_predicate_is_not_vacuous(tmp_path: pathlib.Path) -> None:
    """反真空①：把"归还后重建空目录"塞回盘上 ⇒ 空槽位判据必须报出来。"""
    ws, sec = _env(tmp_path)
    got = sec.surface_alloc(owner="t-0001", name="D1")
    slot = got["slot"]
    assert _empty_slot_dirs(ws) == [f"t-0001/{slot}"], "alloc 之后那个空面本来就在（这是设计）"
    sec.surface_release(owner="t-0001", name="D1", slot=slot)
    assert _empty_slot_dirs(ws) == [], _empty_slot_dirs(ws)
    # 旧写法：归还之后再 mkdir 一个空目录放回去
    surface_dir(ws, "t-0001", slot).mkdir(parents=True)
    assert _empty_slot_dirs(ws) == [f"t-0001/{slot}"], (
        "旧写法塞回来时这条断言必须报出来（否则正控②是真空的）")


def test_empty_slot_dirs_do_not_grow_across_a_cycle(tmp_path: pathlib.Path) -> None:
    """反真空②：一串 alloc/release 之后，空槽位目录数是 0（不是"每次多一个"）。"""
    ws, sec = _env(tmp_path)
    for i in range(3):
        got = sec.surface_alloc(owner="t-0001", name=f"D{i + 1}")
        assert got["problem"] == "", got
        state, why = sec.surface_release(owner="t-0001", name=f"D{i + 1}", slot=got["slot"])
        assert (state, why) == ("空闲", ""), (state, why)
        assert _empty_slot_dirs(ws) == [], f"第 {i + 1} 轮归还后又留了空目录：{_empty_slot_dirs(ws)}"
