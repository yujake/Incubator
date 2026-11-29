# -*- coding: utf-8 -*-
"""保留表：D 写"别人的三族"在任何落点都拒 —— hint 说名字，名字才是判据。

## 现场（B2FIX-FACE 实测，`temp/b2fixface/REPORT.md` §3.1）

2026-11-23 改前，两个写口的 `path` 说明（`RESERVED_PATH_HINT`）那一句写着
「D 另拒 `b-proof-`/`e-proof-`/`e-num-`」，而 `RESERVED_ARTIFACT_TABLE` 里 D 那三行
只锚旧落点 `reports/`：

```text
fs.write(role="D", path="manuscripts/D/b-proof-000001.md") ⇒ ok=True（e-proof / e-num 同）
FT._reserved_artifact_rule("manuscripts/D/b-proof-000001.md", "D") ⇒ None
```

文件落在 D 自己的目录里，落点闸也放行 —— 于是这一格是「教法说拒、实际放行」。
旧落点 `reports/` 已退役（2026-11-22），那三行只剩"老盘上的稿仍拒"这一半作用。

## 修法（2026-11-23 RESERVED-D-FIX）

表补三行名字级规则（`FT.D_OTHER_FAMILY_RULES`：`prefix:b-proof-` /
`prefix:e-proof-` / `prefix:e-num-`），与 D 自己那两行（`D_PROOF_PATH_RULES`）同一口径：
名字是判据、目录不是（2026-10-27 D6）。旧落点那三行一个字不动。

为什么不是 `prefix:manuscripts/D/<族>-`：那只是把这一个新落点再锚一遍，
`notes/<族>-*` 这种"换个目录"的绕行口仍然敞着 —— D6 当年就是因为只锚目录才漏的。

## 判据

| 判据 | 它要证明的事 |
|---|---|
| a | 表里那三行在、是名字级；D 在自己的新落点 / `notes/` / 旧落点写三族 ⇒ 受控拒、零写入、拒信指对该族产出角色 |
| a2 | D 自己合法的稿仍放行（研究手稿 / 普通正文 / 草稿 / 普通笔记）—— 收紧别人的族不误伤自己的交付面 |
| b | B / E / F / M / G 写自己那一族仍按改前原样（拒的仍拒、放的仍放），普通笔记不被族名误伤 |
| c | 反真空：把这三行摘掉 ⇒ a 必红（同一条路径放行并真落盘）—— 绿必须来自那三行 |
| d | 说明面点名 F/M 的证明稿拒写面（改前表里有、hint 没点名），且这句文案与表的判定一致 |

零模型；每一格都走真工具（`calling_as` 挂身份 + `registry.call`），只落临时工作区。
"""
from __future__ import annotations

import pathlib
import sys

import pytest

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow import manuscriptfamily as MF      # noqa: E402
from agentflow.conductor import calling_as       # noqa: E402
from agentflow.store import Store                # noqa: E402
from agentflow.tools import build_registry       # noqa: E402
from agentflow.tools import fs_tools as FT       # noqa: E402

#: 受控码（保留表那一档）。
KIND = "reserved_framework_artifact"

#: D 的"别人的三族"（hint 逐字点名的三族；`f-proof` 归 D 自己那两行）。
FAMILIES: tuple[str, ...] = ("b-proof", "e-proof", "e-num")

#: 表里应当存在的那三行。刻意写成名字级字面量：规则串里带 `/` 就只锚一个落点。
NEW_RULES: tuple[str, ...] = tuple(f"prefix:{fam}-" for fam in FAMILIES)

#: 三族的真产出角色（独立期望表：a 的拒信断言不读实现的 `PRODUCER_OF_FAMILY`）。
PRODUCER: dict[str, str] = {"b-proof": "B", "e-proof": "E", "e-num": "E"}


def _ws(path: pathlib.Path):
    root = path / "ws"
    store = Store(root)
    store.init()
    return root, build_registry(store=store, workspace_root=root).registry


def _call(reg, role: str, **params):
    """按某个角色的身份调一次真工具（"我是谁"由 `calling_as` 挂上，与真机同一条路）。"""
    with calling_as(f"t-reserved-d-{role}", role):
        return reg.call("fs.write", role=role, **params)


# ---------------------------------------------------------------- a：反向（三族 · 三处落点）


def test_a_d_cannot_hand_write_the_three_families_anywhere(tmp_path: pathlib.Path) -> None:
    """a：三族对 D 在任何落点都拒（改前 `manuscripts/D/` 那三格是 `ok=True`）。"""
    table = FT.RESERVED_ARTIFACT_TABLE
    for rule in NEW_RULES:
        assert ("D", rule) in table, (f"表里没有 D 的 {rule!r} 这一行", table)
        assert "/" not in rule.partition(":")[2], (
            f"{rule!r} 带目录 ⇒ 它只锚一个落点，下一个落点又会漏（2026-10-27 D6）")
    # 旧落点那三行不许被这三行顶掉：老盘上的稿仍按同一条判据拒。
    for fam in FAMILIES:
        assert ("D", f"prefix:{FT._RESERVED_DIR}/{fam}-") in table, (
            f"旧落点 {fam} 那一行不见了 —— 老盘上的稿不再按同一条判据拒")

    root, reg = _ws(tmp_path)
    for fam in FAMILIES:
        for rel in (f"manuscripts/D/{fam}-000001.md",
                    f"notes/{fam}-000001.md",
                    f"{FT._RESERVED_DIR}/{fam}-000001.md"):
            res = _call(reg, "D", path=rel, content="D 手写的别人的手稿")
            assert res.ok is False, (rel, "D 写别人的族放行了", res.to_dict())
            assert res.meta.get("kind") == KIND, (rel, res.meta)
            assert res.meta.get("role") == "D", (rel, res.meta)
            assert f"产出角色是 **{PRODUCER[fam]}**" in str(res.error or ""), (
                rel, "拒信没指对该族的产出角色", res.error)
            assert not (root / rel).exists(), f"{rel} 被拒了却仍落盘"

    # 新落点的产出者目录也一起钉住：D 写 `manuscripts/B|E/…` 现在由更具体的保留表
    # 那三行先说话（受控码仍是 KIND，拒信指产出角色），不再落到笼统的落点闸。
    for rel in ("manuscripts/B/b-proof-000002.md", "manuscripts/E/e-proof-000002.md",
                "manuscripts/E/e-num-000002.md"):
        res = _call(reg, "D", path=rel, content="D 手写的别人的手稿")
        assert res.ok is False, (rel, res.to_dict())
        assert res.meta.get("kind") == KIND, (rel, res.meta)
        assert not (root / rel).exists(), f"{rel} 被拒了却仍落盘"


# ---------------------------------------------------------------- a2：正向（D 自己的稿）


def test_a2_d_still_writes_its_own_manuscripts(tmp_path: pathlib.Path) -> None:
    """a2（正控）：D 合法的稿仍放行 —— 收紧"别人的族"，不动 D 自己的交付面。

    这四格是 D 的既有交付面：研究手稿 `RESEARCH.md`、普通正文 `manuscripts/D/`、
    草稿 `work/D/`、普通笔记 `notes/`。三族收紧不许把它们一起吃掉。
    """
    root, reg = _ws(tmp_path)
    cases = (
        ("manuscripts/D/RESEARCH.md", "# 研究手稿\n\n## 成果概述\n\n收录 F 侧成果。\n"),
        ("manuscripts/D/000001.md", "# 研究正文\n\n## 结论\n"),
        ("work/D/notes.md", "# 草稿\n"),
        ("notes/d-scratch.md", "# 随手记\n"),
    )
    for rel, body in cases:
        res = _call(reg, "D", path=rel, content=body)
        assert res.ok is True, (rel, "D 自己的合法落点被误伤了", res.error)
        assert (root / rel).is_file(), (rel, "放行了却没落盘")


# ---------------------------------------------------------------- b：正控（别人不动）


@pytest.mark.parametrize("role,rel,ok,kind", (
    # 自己那一族仍按改前原样（期望值摘自改前探针 `temp/reservedd/matrix_before.log`）。
    ("B", "manuscripts/B/b-proof-000001.md", False, KIND),
    ("B", "reports/b-proof-000001.md", False, KIND),
    ("E", "manuscripts/E/e-proof-000001.md", False, KIND),
    ("E", "reports/e-proof-000001.md", False, KIND),
    ("E", "manuscripts/E/e-num-000001.md", True, ""),
    ("F", "manuscripts/F/f-proof-000001.md", False, KIND),
    ("F", "reports/f-proof-000001.md", False, KIND),
    ("M", "manuscripts/M/f-proof-000001.md", False, KIND),
    ("M", "reports/f-proof-000001.md", False, KIND),
    ("G", f"{FT.G_MANUSCRIPT_DIR}/000001.md", False, KIND),
    # 普通笔记仍写得进去：这条闸只认族名，不是"封掉别人的 notes/"。
    ("B", "notes/b-notes.md", True, ""),
    ("E", "notes/e-scratch.md", True, ""),
    ("F", "notes/f-notes.md", True, ""),
    ("M", "notes/m-plan.md", True, ""),
    ("G", "notes/g-notes.md", True, ""),
))
def test_b_the_other_roles_keep_their_old_reading(
        tmp_path: pathlib.Path, role: str, rel: str, ok: bool, kind: str) -> None:
    """b（正控）：B / E / F / M / G 写自己那一族仍按改前原样 —— 本笔不许误拒别人。

    改前的读数（同一份探针 `temp/reservedd/matrix_before.log`）就是这里的期望值：
    新补的三行只对角色 D 生效，别人的那一格（拒的仍拒、放的仍放）一个都不许翻。
    """
    root, reg = _ws(tmp_path)
    res = _call(reg, role, path=rel, content="改前读数：这一格不许翻")
    assert res.ok is ok, (role, rel, ok, res.to_dict())
    if kind:
        assert res.meta.get("kind") == kind, (role, rel, res.meta)
    assert (root / rel).is_file() is ok, (role, rel, "落盘与判定不一致")


# ---------------------------------------------------------------- c：反真空


def test_c_dropping_the_new_rows_turns_a_red(
        tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """c（反真空）：把这三行摘掉 ⇒ a 必红（同一条路径放行并真落盘）。

    打桩点是那张表本身（与产品读的是同一处）：摘掉之后 `manuscripts/D/<族>-*` 落在
    D 自己的角色目录里，落点闸放行 —— 于是"a 的绿来自这三行"是读得出来的，
    不是来自"路径恰好写得进不去"。
    """
    live = tuple(row for row in FT.RESERVED_ARTIFACT_TABLE
                 if not (row[0] == "D" and row[1] in NEW_RULES))
    assert len(live) == len(FT.RESERVED_ARTIFACT_TABLE) - len(NEW_RULES), (
        "这三行没找齐 ⇒ 这条反真空在核一个空集")
    monkeypatch.setattr(FT, "RESERVED_ARTIFACT_TABLE", live)
    root, reg = _ws(tmp_path)
    for fam in FAMILIES:
        rel = f"manuscripts/D/{fam}-000001.md"
        res = _call(reg, "D", path=rel, content="摘掉那三行之后写的")
        assert res.ok is True, (rel, "三行被摘掉了却还是拒绝 ⇒ a 的绿不来自它们", res.to_dict())
        assert (root / rel).is_file(), (rel, "摘掉之后应该真的落盘")


# ---------------------------------------------------------------- d：说明面（F/M 点名）


def test_d_the_hint_names_f_and_m_proof_refusal_and_the_table_agrees() -> None:
    """d：说明面点名 F/M 的证明稿拒写面，且这句文案说的与表的判定一致。

    改前 `RESERVED_PATH_HINT` 只点名 A/B、E/G/L、`manuscripts/E/e-num-*`、D、G —— 表里 F/M
    的 `prefix:f-proof-` / `suffix:-proof.md` 两行在工具面上没有一句。这不是越权
    （行为仍拒），是"教法比表窄"：F/M 读工具面时不知道这条边界（B2FIX-FACE §3.2）。
    """
    hint = FT.RESERVED_PATH_HINT
    # 2026-11-23（PERM-MATRIX-FIX）：说明面换成一张逐角色矩阵，「F/M 自己也不许手写证明稿」
    # 那一句并进了「F/M 四族全拒」—— 说的事更宽（F/M 连别人的三族也拒），不是更窄。
    # 逐族逐角色的互推（两个方向 + 反真空）由
    # `tests/test_fs_producer_matrix_any_landing.py` 的 d 组钉住；这里仍然钉住本判据要的
    # 两件事：F/M 在那一句里被点名，以及表真的接得住 F/M 自己的证明稿形状。
    clause = next(iter(hint.split("逐角色：")[1:]), "")
    assert clause, ("`path` 说明没有那句逐角色矩阵", hint)
    group = clause.split(" 四族全拒")[0]
    for role in ("F", "M"):
        assert role in group.split("/"), (f"`path` 说明的逐角色矩阵没点名 {role}", hint)
    for token in ("`f-proof-`", "`*-proof.md`"):
        assert token in hint, (f"`path` 说明没点名 {token}", hint)
    # 文案说的必须是表真做得到的：F 与 M 写自己的那两族形状都受控拒。
    for role in ("F", "M"):
        for rel in (f"manuscripts/{role}/f-proof-000001.md", f"notes/{role}-proof.md"):
            assert FT._reserved_artifact_rule(rel, role) is not None, (
                role, rel, "文案说拒、表却没接住")
        # 「四族全拒」那一句对 F/M 成立（规范落点上逐族核一次）。
        for fam in ("f-proof", "b-proof", "e-proof", "e-num"):
            canon = f"{MF.dir_of(fam)}/{fam}-000001.md"
            assert FT._reserved_artifact_rule(canon, role) is not None, (
                role, canon, "说明面说四族全拒、表却放行")
