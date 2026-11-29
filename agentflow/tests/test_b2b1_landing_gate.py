# -*- coding: utf-8 -*-
"""写侧落点闸（B2b-1）：`reports/` 退役 + `manuscripts/<角色>/` / `work/<角色>/` 的归属。

## 这一条判据守的是什么（业主 2026-11-22 裁定，`draft/194` §二/§三）

「草稿区不能叫 report 这个名字，换名且按角色整理」。这一批只立闸与规则、不搬目录
（搬是 B2b-2），于是写侧从今天起：

- 正文写 `manuscripts/<角色>/…`、草稿写 `work/<角色>/…`，第二段必须是调用者自己的角色目录；
- `reports/` 退役 —— 写进去受控拒，受控码 `reports_is_retired`，拒信给三条出路
  （草稿 `work/<角色>/` · 正文 `manuscripts/<角色>/` · 记录进表）。

## 判据

| 判据 | 它要证明的事 | 改前是什么形态 |
|---|---|---|
| a | A 写 `manuscripts/B/x.md` ⇒ 拒（`not_your_role_directory`）；写 `manuscripts/A/x.md`、`work/A/x.md`、`manuscripts/a/x.md` ⇒ 通且真落盘 | 改前四条全部 `ok=True`（本闸不存在） |
| b | 写 `reports/x.md` ⇒ 拒（`reports_is_retired`）+ 三条出路；`reports/x.json` 也拒（不是按扩展名拦）；`code/x.py` / `out/x.md` / `notes/x.md` / `out/data/notes.md` ⇒ 通（正控，不折平） | 改前 `reports/x.md` / `reports/x.json` 都写得进去 |
| b2 | 四个写口（write / edit / delete / move）同一处结论：`reports/` 下的每一份 与别人的角色目录上四口全拒，盘上逐字节未动 | `fs.delete` / `fs.move` 连保留表都不查（既有档），落点闸更不存在 |
| c | 三态：没有角色上下文（脚本 / 判据直调）写角色目录 ⇒ 拒，但 `code/` / `out/` 照旧通 | —— |
| d 反真空 | 把 `_landing_refusal` 打桩成"永远放行" ⇒ a / b 必须变绿（于是 a / b 的绿来自这道闸，而不是别的东西） | —— |
| e 开关 | 产品缺省就是拒（`AGENTFLOW_STRICT_LANDING` 未设 ⇒ 受控拒）；显式 `=0` 才是只记读数档。退档时"本该拒"的那几条在 `landing_readings()` 里读得出来 | —— |

## 为什么这道闸缺省是"拒"（业主 2026-11-22 裁定；B4/p317 起翻转）

闸与教法必须同一批窗口翻转。这一批（B2b-1）立闸时，教 `reports/` 的字还在（`specs/` 94 处 +
`agent_skills.py` 60 处 + `agent_prompts.py` 17 处），所以那一个窗口的产品缺省只能是"只记读数"，
否则 A/M 照旧写 `reports/` ⇒ 被拒 ⇒ 每一趟都在同一个格子上空转。B4 已把教法改完（p317）：
现盘渲染面里教 `reports/` 的字为 0（`apply_b4.py --verify-target`）⇒ 缺省翻成拒 —— 教法与闸
停在同一个窗口的两端，`reports/` 写进去就是受控拒。显式 `=0`（`0`/`false`/`no`/`off`）保留为
取证与老盘过渡的退档。判据侧（`tests/conftest.py`）钉的仍是"开"档 —— 要验的是闸开着时的
判据本身；"缺省是拒"与"`=0` 只记读数"由本条 e 自己验。两个方向都有判据，缺一个都会让"开关"
变成没人看着的一行。

## 为什么拒信必须带出路

模型被拒之后的行为只有两种：换一条正路，或者换着写法重试到 `no_progress_limit`。真机踩过
前者缺席的那一侧（`draft/196` §4 的 B2f：脚本写 `data/` 被拒后没有出路，47 个会话里
`fs.*` 进 `data/` 0 次而脚本照写）。所以这两条拒信都带 `how_to_fix`，判据读它。
"""
from __future__ import annotations

import pathlib
import sys

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow.conductor import calling_as
from agentflow.store import Store
from agentflow.tools import build_registry
from agentflow.tools import fs_tools as FT

#: 两个受控码（写侧唯一的两个新码；`reports_is_retired` 是业主点名的那个）。
RETIRED = "reports_is_retired"
ROLE_DIR = "not_your_role_directory"


def _ws(path: pathlib.Path):
    """一个 init 过的工作区 + 一张真注册表（与真机同一条装配路径）。"""
    root = path / "ws"
    store = Store(root)
    store.init()
    reg = build_registry(store=store, workspace_root=root).registry
    return root, reg


def _call(reg, role: str, tool: str, **params):
    """按某个角色的身份调一次工具（与真机同一条身份挂点）。"""
    with calling_as("t-b2b1", role):
        return reg.call(tool, role=role, **params)


def _seeded(root: pathlib.Path, rel: str, text: str = "旧正文\n") -> pathlib.Path:
    """先直接落一份盘上文件（fixture 不走 fs.*；否则测的就变成上一道闸了）。"""
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


# ============================================================ a：角色目录归属


def test_a_another_roles_dir_is_refused_and_own_dir_is_open(tmp_path: pathlib.Path) -> None:
    """a：写别人的角色目录 ⇒ 拒；写自己的（含小写写法）⇒ 通且真落盘。

    改前红在哪：四条路径全部 `ok=True` —— `manuscripts/` 与 `work/` 这个名字在 2026-11-22
    之前根本没有一条写侧判据（`RESERVED_ARTIFACT_TABLE` 只管文件名形状，不管目录归属）。
    """
    root, reg = _ws(tmp_path)

    denied = _call(reg, "A", "fs.write", path="manuscripts/B/x.md", content="A 想写进 B 的目录")
    assert denied.ok is False, ("A 写进了 B 的正文目录", denied)
    assert denied.meta.get("kind") == ROLE_DIR, denied.meta
    assert "`B`" in str(denied.error or "") and "`A`" in str(denied.error or ""), (
        "拒信没点名「第二段是 B、你是 A」", denied.error)
    how = str(denied.meta.get("how_to_fix") or "")
    assert how, "拒信没带来路（模型只会换着写法重试）"
    assert "`manuscripts/A/" in how and "`work/A/" in how, (
        "how_to_fix 没指向这个角色自己的两个落点", how)
    assert not (root / "manuscripts" / "B" / "x.md").exists(), "被拒了却仍落盘"

    # 文件名各不相同：Windows 上 `manuscripts/a/x.md` 与 `manuscripts/A/x.md` 是同一份，
    # 同名的第二个循环会撞上"已存在"那道无关的闸（那是假红，不是本判据的事）。
    for rel in ("manuscripts/A/x.md", "work/A/x.md", "manuscripts/a/lower.md"):
        got = _call(reg, "A", "fs.write", path=rel, content="A 自己的正文 / 草稿")
        assert got.ok is True, (rel, "自己的角色目录被误伤了", got)
        assert (root / rel).is_file(), (rel, "放行了却没落盘")

    # 正控的另一半：别人的草稿目录同样不归你（不只是 body 那一侧）。
    denied = _call(reg, "A", "fs.write", path="work/B/y.md", content="A 想写进 B 的草稿目录")
    assert denied.ok is False and denied.meta.get("kind") == ROLE_DIR, denied
    assert not (root / "work" / "B" / "y.md").exists(), "被拒了却仍落盘"


def test_a_the_role_segment_must_exist_as_a_role_name(tmp_path: pathlib.Path) -> None:
    """a 的边界：`manuscripts/` 下第二段不是角色名（或干脆没有第二段）⇒ 同一档拒。

    这一条与上一条成对：两条合起来才说明"第二段必须是角色名"这条判据真的按角色表判，
    而不是"只要有个目录名就放行"。
    """
    root, reg = _ws(tmp_path)
    for rel in ("manuscripts/notes/x.md", "work/notes/x.md",
                "manuscripts/x.md", "work/x.md"):
        denied = _call(reg, "A", "fs.write", path=rel, content="落在没有角色名的目录里")
        assert denied.ok is False, (rel, "第二段不是角色名却写进去了", denied)
        assert denied.meta.get("kind") == ROLE_DIR, (rel, denied.meta)
        assert not (root / rel).exists(), (rel, "被拒了却仍落盘")


def test_a_the_handoffs_ledger_is_not_writable_by_hand(tmp_path: pathlib.Path) -> None:
    """a 的边界：交接账本（旧家 `manuscripts/handoffs.jsonl`、新家 `work/handoffs.jsonl`）
    住在这两个目录的根上，两个位置都不走 `fs.*`。

    读侧只认新家（`work/handoffs.jsonl` 是 canonical、`manuscripts/handoffs.jsonl` 报
    「旧布局（不再支持）」，见 `test_wellformed_layout.py`）；写侧不宽容：账本的编号与那一行
    在同一把锁里分配，手写会让两者分家。
    """
    root, reg = _ws(tmp_path)
    for rel in ("manuscripts/handoffs.jsonl", "work/handoffs.jsonl"):
        denied = _call(reg, "A", "fs.write", path=rel, content="{}\n")
        assert denied.ok is False, (rel, "交接账本被手写进去了", denied)
        assert denied.meta.get("kind") == ROLE_DIR, (rel, denied.meta)
        assert "交接账本" in str(denied.error or ""), (rel, denied.error)


# ============================================================ b：reports/ 退役


def test_b_reports_is_retired_and_the_refusal_carries_three_ways_out(
        tmp_path: pathlib.Path) -> None:
    """b：写 `reports/x.md` ⇒ 拒（码 `reports_is_retired`）+ 三条出路逐条点名。

    改前红：`fs.write("reports/x.md")` 是 A/M 的正常产出面（`test_fs_reserved_ledger_paths`
    的 c 正控当时就是这么钉的）—— 690 份平铺文件就是这么长出来的。
    """
    root, reg = _ws(tmp_path)
    denied = _call(reg, "A", "fs.write", path="reports/x.md", content="A 的检索记录草稿")
    assert denied.ok is False, ("`reports/` 已退役却还写得进去", denied)
    assert denied.meta.get("kind") == RETIRED, denied.meta
    text = str(denied.error or "")
    assert "`work/" in text and "`manuscripts/" in text, ("拒信没给出草稿 / 正文两条落点", text)
    assert "表" in text, ("拒信没给「记录型进表」那一条", text)
    assert denied.meta.get("how_to_fix"), "拒信没带 how_to_fix"
    assert not (root / "reports" / "x.md").exists(), "被拒了却仍落盘"

    # 不是按扩展名拦：同一个退役目录里的 `.json` 一样拒（真机 `reports/` 里不只有 .md）。
    denied = _call(reg, "A", "fs.write", path="reports/x.json", content="{}")
    assert denied.ok is False and denied.meta.get("kind") == RETIRED, denied


def test_b_legit_landing_spots_are_still_open(tmp_path: pathlib.Path) -> None:
    """b 正控：`code/` / `out/` / `notes/` / `out/data/` 照旧可写（落点闸不折平）。

    没有这一条，一个"把一切都拒掉"的闸也能让 a / b 全绿 —— 而误伤面的代价与漏放相同：
    模型换着写法重试到 `no_progress_limit`。
    """
    root, reg = _ws(tmp_path)
    for rel in ("code/x.py", "out/x.md", "notes/x.md", "out/data/notes.md",
                "work/A/run1/notes.md"):
        got = _call(reg, "A", "fs.write", path=rel, content="正常产出")
        assert got.ok is True, (rel, "不是本规范管的路径被误伤了", got)
        assert (root / rel).is_file(), (rel, "放行了却没落盘")


# ============================================================ b2：四个写口同一处结论


def test_b2_all_four_write_ports_share_the_verdict(tmp_path: pathlib.Path) -> None:
    """b2：`fs.edit` / `fs.delete` / `fs.move` 与 `fs.write` 读同一处结论。

    为什么必须逐口钉：`fs.delete` 与 `fs.move` 历史上连保留表都不查（`draft/194` §二 之前
    的形态），"只在新写入口上立闸"正是这条闸会被绕开的地方 —— 删一份旧稿与写一份新稿，
    在"reports/ 还该不该有东西"这件事上是同一个答案。
    """
    root, reg = _ws(tmp_path)
    _seeded(root, "reports/old.md", "旧稿正文\n")
    _seeded(root, "manuscripts/B/x.md", "B 的正文\n")

    # edit：先把目标"读过"，免得撞上另一道无关的读后写闸（否则测出来的是假绿）。
    rd = _call(reg, "A", "fs.read", path="reports/old.md")
    assert rd.ok is True, rd
    gone = _call(reg, "A", "fs.edit", path="reports/old.md", old_string="旧稿", new_string="新稿")
    assert gone.ok is False and gone.meta.get("kind") == RETIRED, gone
    assert (root / "reports" / "old.md").read_text(encoding="utf-8") == "旧稿正文\n", "被拒了却变了"

    removed = _call(reg, "A", "fs.delete", path="reports/old.md")
    assert removed.ok is False and removed.meta.get("kind") == RETIRED, removed
    assert (root / "reports" / "old.md").is_file(), "被拒了却没了"

    moved = _call(reg, "A", "fs.move", src="reports/old.md", dst="work/A/old.md")
    assert moved.ok is False and moved.meta.get("kind") == RETIRED, moved
    assert (root / "reports" / "old.md").is_file(), "被拒了却挪走了"
    assert not (root / "work" / "A" / "old.md").exists(), "被拒了却仍落盘"

    # 别人的角色目录上同样是四口全拒。
    rd = _call(reg, "A", "fs.read", path="manuscripts/B/x.md")
    assert rd.ok is True, rd
    got = _call(reg, "A", "fs.edit", path="manuscripts/B/x.md",
                old_string="B 的", new_string="A 的")
    assert got.ok is False and got.meta.get("kind") == ROLE_DIR, got
    got = _call(reg, "A", "fs.delete", path="manuscripts/B/x.md")
    assert got.ok is False and got.meta.get("kind") == ROLE_DIR, got
    got = _call(reg, "A", "fs.move", src="manuscripts/B/x.md", dst="manuscripts/A/x.md")
    assert got.ok is False and got.meta.get("kind") == ROLE_DIR, got
    assert (root / "manuscripts" / "B" / "x.md").is_file(), "被拒了却没了"


# ============================================================ c：三态（没有角色上下文）


def test_c_a_caller_without_a_role_has_no_directory(tmp_path: pathlib.Path) -> None:
    """c：没有角色挂点（脚本 / 判据直调）写角色目录 ⇒ 拒；写 `code/` / `out/` ⇒ 照旧通。

    "没挂角色"在这一档不是豁免：手稿保留表那条 `MANUSCRIPT_ONLY_ROLE` 早就立过同一条纪律。
    而 `code/` / `out/` 不在本规范里 ⇒ 走既有逻辑（不折平），所以这里必须通 ——
    否则一个没有角色挂点的脚本连自己 `out/` 下的读数都写不了。
    """
    root, reg = _ws(tmp_path)
    # `scoped_to` 只绑工具面；不套 `calling_as` ⇒ `_caller_role()` 是空串（脚本 / 直调那一趟）。
    scoped = reg.scoped_to("A")
    denied = scoped.call("fs.write", path="manuscripts/A/x.md", content="无角色的直调")
    assert denied.ok is False, ("没有角色上下文却写进了角色目录", denied)
    assert denied.meta.get("kind") == ROLE_DIR, denied.meta
    assert "角色上下文" in str(denied.error or ""), denied.error
    assert not (root / "manuscripts" / "A" / "x.md").exists(), "被拒了却仍落盘"

    got = scoped.call("fs.write", path="out/x.md", content="无角色也能写 out/")
    assert got.ok is True, ("没有角色上下文时 `out/` 被误伤了", got)


# ============================================================ d：反真空


def test_d_stubbing_the_gate_turns_a_and_b_green(tmp_path: pathlib.Path,
                                                 monkeypatch) -> None:
    """d：把 `_landing_refusal` 打桩成"永远放行" ⇒ a / b 两条读数必须翻转。

    第一条先断言"没打桩时是拒"，再打桩断言"通、且真落盘" —— 打桩之后仍然拒，说明拦住它的
    不是这道闸（判据红在这一行）；打桩之前就是通的，说明夹具本身没造出被拦的形态。
    """
    root, reg = _ws(tmp_path / "before")
    before = _call(reg, "A", "fs.write", path="manuscripts/B/x.md", content="x")
    assert before.ok is False and before.meta.get("kind") == ROLE_DIR, before
    before = _call(reg, "A", "fs.write", path="reports/x.md", content="x")
    assert before.ok is False and before.meta.get("kind") == RETIRED, before

    monkeypatch.setattr(FT, "_landing_refusal", lambda rel, role: None)

    root, reg = _ws(tmp_path / "after")
    got = _call(reg, "A", "fs.write", path="manuscripts/B/x.md", content="闸被摘掉了")
    assert got.ok is True, ("闸被摘掉了却还是拒 ⇒ a 的绿不来自它", got)
    assert (root / "manuscripts" / "B" / "x.md").is_file(), "摘掉闸却没落盘"
    got = _call(reg, "A", "fs.write", path="reports/x.md", content="闸被摘掉了")
    assert got.ok is True, ("闸被摘掉了却还是拒 ⇒ b 的绿不来自它", got)
    assert (root / "reports" / "x.md").is_file(), "摘掉闸却没落盘"


# ============================================================ e：开关（缺省拒 / `=0` 只记读数）


def test_the_gate_ships_open_and_zero_is_the_readings_tier(tmp_path: pathlib.Path,
                                                           monkeypatch) -> None:
    """e：产品缺省就是拒（`AGENTFLOW_STRICT_LANDING` 未设也拒）；显式 `=0` 才是只记读数档。

    为什么这一条必须单独存在：缺省档是"闸到底在不在管"的唯一出处，而"缺省开着"与
    "`=0` 退档"在行为上正相反 —— 只有这一条能把它们分开。两个方向都判：
    ① 未设环境变量 ⇒ 同一笔 `reports/` 写入受控拒且不落盘，`landing_readings()` 里
       `strict=True`、那条"拒了"仍记着；
    ② 显式 `=0` ⇒ 同一笔写入只记读数、放行且真落盘，`strict=False`、`by_kind` 仍记一条。
    把 `strict_landing()` 改回恒关（或恒开）⇒ 这两半里必有一半红。
    """
    monkeypatch.delenv(FT.STRICT_LANDING_ENV, raising=False)
    FT.clear_landing_readings()
    root, reg = _ws(tmp_path / "open")

    denied = _call(reg, "A", "fs.write", path="reports/x.md", content="旧教法已清零，写进去该拒")
    assert denied.ok is False, ("缺省已是拒档却放行了 ⇒ 闸没翻过来", denied)
    assert denied.meta.get("kind") == RETIRED, denied.meta
    assert not (root / "reports" / "x.md").exists(), "被拒了却仍落盘"

    reading = FT.landing_readings()
    assert reading["strict"] is True, reading
    assert reading["by_kind"].get(FT.REPORTS_RETIRED_KIND) == 1, reading
    assert reading["by_code"].get("layout_reports_retired") == 1, reading
    assert str(reading["recent"][-1]["path"]).replace("\\", "/") == "reports/x.md", reading

    # 别人的角色目录那一档：缺省同样受控拒（三态现场，不是只判 reports/）。
    other = _call(reg, "A", "fs.write", path="manuscripts/B/x.md", content="别人的角色目录")
    assert other.ok is False, ("缺省拒档却放行了别人的角色目录", other)
    assert other.meta.get("kind") == FT.LANDING_ROLE_KIND, other.meta
    assert FT.landing_readings()["by_kind"].get(FT.LANDING_ROLE_KIND) == 1

    # 显式 `=0`：同一笔路径退回只记读数档 —— 判据一个字没改，改的只是动作。
    FT.clear_landing_readings()
    monkeypatch.setenv(FT.STRICT_LANDING_ENV, "0")
    got = _call(reg, "A", "fs.write", path="reports/y.md", content="退档取证")
    assert got.ok is True, ("`=0` 是只记读数档，却拒了", got)
    assert (root / "reports" / "y.md").is_file(), "退档却也没落盘 ⇒ 那是另一种拒"
    reading = FT.landing_readings()
    assert reading["strict"] is False, reading
    assert reading["by_kind"].get(FT.REPORTS_RETIRED_KIND) == 1, reading
    assert str(reading["recent"][-1]["path"]).replace("\\", "/") == "reports/y.md", reading
    FT.clear_landing_readings()
