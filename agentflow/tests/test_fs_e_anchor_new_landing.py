# -*- coding: utf-8 -*-
"""E-ANCHOR 判据：保留表的行锚补到新落点（正文 `manuscripts/<角色>/`、草稿 `work/<角色>/`）。

## 缺口（改前实测，2026-11-22）

B2b-2 把产出切到新落点之后，`RESERVED_ARTIFACT_TABLE` 里 E 那一族的行还停在旧落点
（`prefix:reports/e-proof-`）。于是：

```text
E  fs.write("manuscripts/E/e-proof-000000.md")  ⇒ ok=True   （改前）
```

`manuscripts/E/` 是 E 自己的角色目录，落点闸（`_landing_refusal`）对它放行；而表里
没有任何一行接住这个族。e-proof 是框架渲染 + 要 V 签的穷举证明稿（开稿口发号、
三节正文、`## 证明` 的签都在 `exhaustionreport.land_manuscript` 那一步）——
手写它等于把开稿、号段与 V 签一起跳过。

## 判据 a–d

| 判据 | 造什么 | 期望 |
|---|---|---|
| a | E 写 `manuscripts/E/e-proof-000000.md` | 受控拒 `reserved_framework_artifact`、零写入，拒信指 E 的产出链（`verify.run_experiment`） |
| b | E 写 `work/E/e-num-000000.md`（自己的草稿族） | 放行并落盘（族级锚不许扩成"E 什么都不能写"） |
| c | F 写 `manuscripts/F/f-proof-000000.md`、B 写 `manuscripts/B/b-proof-000000.md`、D 写 `manuscripts/D/000000-research.md` | 各自被自己的锚拒（一族人一行） |
| c2 | G 写 `manuscripts/G/000000.md`；A 写同一路径 | G 那一族已有锚（2026-11-22 G-ANCHOR 补的 `prefix:manuscripts/G/`）⇒ 受控拒；别人的角色目录由落点闸拒 |
| d | 摘掉 E 那一行 | a 必须变红（写成 ok=True 并落盘）—— 绿来自这一行本身 |

## G 那一格：本路只报不改 → 已由 G-ANCHOR 同一笔补上（2026-11-22）

`manuscripts/G/<doc_id>.md` 由 `doc.build_document` / `doc.refresh_markdown` 渲染，而
`tools/doc_tools.py` 当年两处模型可见文案逐字教「要写主稿请用 `fs.edit` / `fs.write`」/
「要改主稿请用 `fs.edit`」⇒ 只补锚会造出"教法说能写、拒信说你不能"两个窗口。所以本路
只把它当读数上报。G-ANCHOR 在同一笔里做了两件事：表上补
`("G", "prefix:manuscripts/G/")`（拒信 `E_OWN_PROOF_MESSAGE` 的同族 `G_MANUSCRIPT_MESSAGE`，
出路指 `doc.build_document` / `G.revise` / `G.refresh_markdown`），并把 doc_tools 那两处
文案改成「主稿由 `doc.build_document` 渲染；你只改它要的输入，别手写正文」。
c2 因此从"缺口读数"改成"已拦"（判据更细的一支在
`tests/test_fs_g_anchor_new_landing.py`）。
"""
from __future__ import annotations

import pathlib
import sys

import pytest

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow import manuscriptfamily as MF
from agentflow.conductor import calling_as
from agentflow.store import Store
from agentflow.tools import build_registry
from agentflow.tools import fs_tools as FT

#: 受控码（与保留表同一档）。
KIND = "reserved_framework_artifact"

#: 落点闸那一档的受控码（`manuscripts/` / `work/` 的第二段不是调用者自己的角色）。
LANDING_KIND = "not_your_role_directory"

#: E 的那条新落点锚（本路补的那一行；反真空摘的正是它）。
E_ROW = ("E", f"prefix:{MF.dir_of('e-proof')}/e-proof-")


def _ws(base: pathlib.Path):
    """一个空工作区 + 装配好的工具面（与真机同一条装配入口）。"""
    root = base / "ws"
    store = Store(root)
    store.init()
    reg = build_registry(store=store, workspace_root=root).registry
    return root, reg


def _call(reg, role: str, rel: str):
    """按某个角色的身份调一次 `fs.write`（"我是谁"由 `calling_as` 挂上）。"""
    with calling_as("t-e-anchor", role):
        return reg.call("fs.write", role=role, path=rel, content="## 命题\n\n手写的一笔\n")


# ---------------------------------------------------------------- a：E 的穷举证明稿


def test_a_e_cannot_hand_write_its_own_proof_manuscript(tmp_path: pathlib.Path) -> None:
    """a：E 写 `manuscripts/E/e-proof-000000.md` ⇒ 受控拒、零写入、拒信给 E 的正路。"""
    rel = "manuscripts/E/e-proof-000000.md"
    assert FT._reserved_artifact_rule(rel, "E") in FT.E_OWN_PROOF_PATH_RULES, (
        "表里没有接住 E 自己那一族的新落点 ⇒ a 这一条在核一个空判据")
    root, reg = _ws(tmp_path)
    res = _call(reg, "E", rel)
    assert res.ok is False, ("改前 ok=True（缺口）；改后必须受控拒", res.to_dict())
    assert res.meta.get("kind") == KIND, res.meta
    assert res.meta.get("role") == "E", res.meta
    assert not (root / rel).exists(), "被拒了却仍落盘"
    error = str(res.error or "")
    for hint in ("verify.run_experiment", "manuscripts/E/", "exhaustionreport.land_manuscript"):
        assert hint in error, f"拒信没给 E 的出路 {hint!r}：{error}"


# ---------------------------------------------------------------- b：E 自己的数值族


def test_b_e_may_still_write_its_own_numeric_draft(tmp_path: pathlib.Path) -> None:
    """b（正控）：E 写 `manuscripts/E/e-num-000000.md` 仍然放行 —— 锚只锚证明族，不锚数值族。"""
    rel = "manuscripts/E/e-num-000000.md"
    assert FT._reserved_artifact_rule(rel, "E") is None, (
        "E 自己的数值族被表接住了 ⇒ b 的正控不成立（这一族由 E 的产出动作落）")
    root, reg = _ws(tmp_path)
    res = _call(reg, "E", rel)
    assert res.ok is True, ("E 自己的数值族被误伤了", res.to_dict())
    assert (root / rel).is_file(), "放行了却没落盘"


# ---------------------------------------------------------------- c：F / B / D 三族锚


@pytest.mark.parametrize("role,rel", (
    ("F", "manuscripts/F/f-proof-000000.md"),
    ("B", "manuscripts/B/b-proof-000000.md"),
    ("D", "manuscripts/D/000000-research.md"),
))
def test_c_each_family_has_its_own_anchor(
        tmp_path: pathlib.Path, role: str, rel: str) -> None:
    """c：F / B / D 各自的框架产物在新落点上都被自己的锚拒（一族人一行）。"""
    assert FT._reserved_artifact_rule(rel, role) is not None, (
        f"{role} 那一族在新落点没有锚：{rel}")
    root, reg = _ws(tmp_path)
    res = _call(reg, role, rel)
    assert res.ok is False, (role, rel, res.to_dict())
    assert res.meta.get("kind") == KIND, (role, rel, res.meta)
    assert not (root / rel).exists(), f"{role} 写 {rel} 被拒了却仍落盘"


def test_c2_g_family_is_anchored_by_the_g_anchor_lane(
        tmp_path: pathlib.Path) -> None:
    """c2（读数已翻面）：G 的论文正文现在有保留表锚；别人的角色目录仍由落点闸挡。

    E-ANCHOR 当时把这一格当缺口上报（"没锚、G 自己写 ok"）。G-ANCHOR 在同一笔里
    补了 `("G", "prefix:manuscripts/G/")` 并改掉了教 G 手写正文的两处文案 ⇒ 这一条
    从"缺口读数"翻成"已拦"：`_reserved_artifact_rule` 命中 G 那一行、G 自己写它受控拒、
    A 写同一路径仍是落点闸那一档（"别人也写不进去"这一半从来没缺）。
    """
    rel = "manuscripts/G/000000.md"
    assert FT._reserved_artifact_rule(rel, "G") in FT.G_MANUSCRIPT_PATH_RULES, (
        "G 的论文正文又没有锚了 ⇒ G-ANCHOR 补的那一行被谁摘掉了？"
        "（判据 `tests/test_fs_g_anchor_new_landing.py` 是这一格的正主）")
    root, reg = _ws(tmp_path / "g")
    mine = _call(reg, "G", rel)
    assert mine.ok is False, ("G 自己的论文正文又能手写了", mine.to_dict())
    assert mine.meta.get("kind") == KIND, mine.meta
    assert not (root / rel).exists(), "被拒了却仍落盘"
    root_a, reg_a = _ws(tmp_path / "a")
    other = _call(reg_a, "A", rel)
    assert other.ok is False, ("别人的论文正文目录对 A 敞着", other.to_dict())
    assert other.meta.get("kind") == LANDING_KIND, other.meta
    assert not (root_a / rel).exists()


# ---------------------------------------------------------------- d：反真空


def test_d_dropping_the_e_row_turns_a_red(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """d（反真空）：摘掉 E 那一行 ⇒ a 那一条必须变红（写得进去、真落盘）。

    打桩点是那张表本身（`fs_tools.RESERVED_ARTIFACT_TABLE`），不是匹配器：于是
    "E 写自己那一族被拒"的来源精确地是这一行，而不是落点闸或别处顺手写的判断
    （`manuscripts/E/` 是 E 自己的目录，落点闸对它放行 —— 这一条就是那个对照）。
    """
    kept = tuple(row for row in FT.RESERVED_ARTIFACT_TABLE if row != E_ROW)
    assert len(kept) == len(FT.RESERVED_ARTIFACT_TABLE) - 1, (
        "E 那一行没找齐 ⇒ 这条反真空在核一个空集")
    monkeypatch.setattr(FT, "RESERVED_ARTIFACT_TABLE", kept)
    rel = "manuscripts/E/e-proof-000000.md"
    root, reg = _ws(tmp_path)
    res = _call(reg, "E", rel)
    assert res.ok is True, (
        "E 那一行被摘掉了却还是拒绝 ⇒ a 的绿不来自它", res.to_dict())
    assert (root / rel).is_file(), "摘掉锚之后应该真的落盘"


# ---------------------------------------------------------------- 表读数


def test_the_new_rows_are_one_per_family_and_follow_the_family_table() -> None:
    """读数：A / B 各四行、E 一行；族目录从 `manuscriptfamily.DIR_OF` 现读（不写死）。

    同时钉住"旧落点那几行一个字没动"：新锚是补上去的，不是把老盘那批换掉 ——
    `reports/` 上的稿仍按同一条族级判据拒（退役闸之外那一句）。
    """
    table = FT.RESERVED_ARTIFACT_TABLE
    for fam in MF.FAMILY_ORDER:
        want = f"prefix:{MF.dir_of(fam)}/{fam}-"
        for role in ("A", "B"):
            assert (role, want) in table, (role, want, "新落点的族群锚缺一行")
    # E 的 e-num 是草稿面（判据 b 的正控）：E 那一侧不许有这一行，否则 b 会红。
    assert ("E", f"prefix:{MF.dir_of('e-num')}/e-num-") not in table, (
        "E 的 e-num 草稿面被表接住了 ⇒ 判据 b 会红")
    assert ("E", f"prefix:{MF.dir_of('e-proof')}/e-proof-") in table
    assert FT.E_OWN_PROOF_PATH_RULES == (f"prefix:{MF.dir_of('e-proof')}/e-proof-",), (
        FT.E_OWN_PROOF_PATH_RULES)
    for fam in MF.FAMILY_ORDER:
        for role in ("A", "B"):
            assert (role, f"prefix:reports/{fam}-") in table, (
                f"旧落点 {role}/{fam} 那一行被搬走了 ⇒ 老盘上的稿不再按族级判据拒")


def test_the_rules_are_per_family_not_one_big_regex() -> None:
    """读数：新锚是逐族的 `prefix:<族目录>/<族>-`，没有 `manuscripts:*` 之类的大正则。"""
    broad = [rule for who, rule in FT.RESERVED_ARTIFACT_TABLE
             if who in ("A", "B", "E") and rule.startswith("prefix:manuscripts:")
             and "*" in rule]
    assert broad == [], f"出现了跨族大正则：{broad}"
    for fam in MF.FAMILY_ORDER:
        assert f"{MF.dir_of(fam)}/{fam}-" in " ".join(
            rule for who, rule in FT.RESERVED_ARTIFACT_TABLE if who in ("A", "B")), fam
