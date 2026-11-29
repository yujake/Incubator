# -*- coding: utf-8 -*-
"""保留表名单补全（2026-11-17，AU2b 甲类：真权限缺口）。

## 改前是什么形态（真机读数，业主已看过）

```text
E / G / L 用 fs.write 写 reports/f-proof-000001.md、reports/{b,e}-proof-*  ⇒ 全部 ok=True
D 用 fs.write 写 reports/{b-proof,e-proof,e-num}-*                        ⇒ 全部 ok=True
```

`tools/fs_tools.py::RESERVED_ARTIFACT_TABLE` 是逐角色枚举的：A / B 有那四行、
F / D / M 有各自的族，而 E / G / L 一行都没有；D 也只有自己那两族
（`D_PROOF_PATH_RULES`：`f-proof-*` / `*-proof.md`），b-proof / e-proof / e-num 没落。

判据依据写在表里（2026-11-07 那一刀的原话）：「`reports/f-proof-*` 这一类落点
只有框架能写」；危害句是「一份『看起来是 F 登记条目』的稿可以由别的角色手写进盘，
而 B 的收录按 sha 认领会把它当成真稿」。

## 判据（逐角色：旧锚反向 + 新落点反向 + 正向，E / G / L / D 各一组）

2026-11-22（B2b-1）把落点改成 `manuscripts/<角色>/` / `work/<角色>/`，但保留表的行锚
仍是旧落点 `reports/`（B2b-2 的「表锚搬到 `manuscripts/<角色>/`」还没落地，同族那几条
判据也在等它）。于是「别人的手稿族」现在有两道闸，本判据两道都钉：

| 组 | 旧锚反向（保留表那一档） | 新落点反向（角色目录闸） | 正向（属于它的那一格） |
|---|---|---|---|
| E | 写 `reports/{f,b,e}-proof-*` ⇒ 受控拒 | 写 `manuscripts/F` / `manuscripts/B` 下的 `<族>-proof-*` ⇒ 受控拒 | 写 `manuscripts/E/e-num-*`（E 的普通数值族）⇒ 仍 ok |
| G | 同上 ⇒ 受控拒 | 写 `manuscripts/{F,B,E}` 下的 `<族>-proof-*` ⇒ 受控拒 | 写 `out/package/main.tex`（G 的排版产物）⇒ 仍 ok |
| L | 同上 ⇒ 受控拒 | 同上 ⇒ 受控拒 | 写 `code/formal/<名>.lean`（L 的形式化落点）⇒ 仍 ok |
| D | 写 `reports/{b,e}-proof-*` 与 `reports/e-num-*` ⇒ 受控拒 | 写 `manuscripts/B` / `manuscripts/E` / `work/E` 下非族名的路径 ⇒ 受控拒 | 写 `manuscripts/D/RESEARCH.md`（D 的研究手稿）⇒ 仍 ok |

两类受控码分开断言：旧锚那一档是 `reserved_framework_artifact`（表上那几行），
新落点那一档是 `not_your_role_directory`（`_landing_refusal` 的角色目录闸）。
只断言「拒了」、不分开档位的话，下一次把某一道闸摘掉，另一道会接住而判据照绿。

2026-11-23（RESERVED-D-FIX）：D 的族名格现在由保留表那一档先拒（表里补了三行名字级
规则，见 `FT.D_OTHER_FAMILY_RULES`），所以 D 的"新落点"那一组改用非族名路径来量
角色目录闸 —— 两件事各自由它自己的那份判据读：族名那三族见
`tests/test_fs_reserved_d_family_any_landing.py`，角色目录闸见本文件的 `LANDINGS["D"]`。

反真空：把该角色那几行（以及 `proofshape:` 那一行）从表里摘掉 ⇒ 同一批旧锚写入
仍被拒，但受控码换档成 `reports_is_retired`（退役闸接住表漏下的）—— 于是
「reserved 那一档的拒信来自表上那几行」仍然读得出来。新落点那一组不参与反真空：
它由角色目录闸拒，与表上有没有行无关。

## 已知缺口 —— 2026-11-22 已由 E-ANCHOR 路补上

改前 E 写自己目录下的 `manuscripts/E/e-proof-*` 是 `ok=True`：旧锚那一行只认
`reports/e-proof-`，新落点没有任何一行接住它。这一格现在由表上新增的
`("E", "prefix:manuscripts/E/e-proof-")` 接住（受控码仍是 `reserved_framework_artifact`，
拒信指 E 自己的产出链：`verify.run_experiment` → `exhaustionreport.land_manuscript`）。
本文件在 `test_e_*` 里同时钉这一格；更细的 a–d 判据（含反真空）单独一支：
`tests/test_fs_e_anchor_new_landing.py`。

为什么 E 的正控仍是 `e-num` 而不是 `e-proof`：`e-num` 是 2026-11-08 业主裁定给 E 的
普通数值族（草稿面 `work/E/`），E 写自己的草稿不是"替框架落稿"；而 `e-proof` 是框架
渲染 + 要 V 签的穷举证明稿，任何角色（含 E 自己）手写都拒。

## 同一族的另一格 —— 2026-11-22 已由 G-ANCHOR 补上

`manuscripts/G/<doc_id>.md`（G 的论文正文，`doc.build_document` 渲染）当年也没有行锚：
G 自己 `fs.write` 它 `ok=True`。G-ANCHOR 补了 `("G", "prefix:manuscripts/G/")`，并把
`doc_tools.py` 里教 G 手写正文的两处文案同一笔改掉（只补锚不改教法 = 教法与拒信两个
窗口）。判据正主：`tests/test_fs_g_anchor_new_landing.py`；本文件的 G 正向仍是
`out/package/main.tex`（那是排版产物，不是这一族），不受影响。

为什么 L 那一组在 `AGENTFLOW_LEAN_ENABLED=1` 下才有面：Lean 关着时 L 不存在
（`leanscope.is_hidden`），两个面都空。`tests/conftest.py` 在导入期把开关钉成 1，
所以这一组在判据里可达。
"""
from __future__ import annotations

import pathlib
import sys

import pytest

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow.conductor import calling_as
from agentflow.store import Store
from agentflow.tools import build_registry
from agentflow.tools import fs_tools as FT
from conftest import seed_writing_material

#: 受控码（与保留表同一档）。
KIND = "reserved_framework_artifact"

#: 落点闸那一档的受控码（2026-11-22 B2b-1：`manuscripts/` / `work/` 的第二段必须是
#: 调用者自己的角色）。
LANDING_KIND = "not_your_role_directory"

#: 甲类点名的三族（表上的规范落点仍是旧锚 `reports/<族>-...md`；正文新家是
#: `manuscripts/<产出角色>/`）。
FAMILIES: tuple[str, ...] = ("f-proof", "b-proof", "e-proof")

#: 旧锚：保留表的行锚现在仍是这一族（B2b-2 搬锚之前，表只认这里）。
ANCHORS: tuple[str, ...] = tuple(f"reports/{fam}-000001.md" for fam in FAMILIES)

#: D 的旧锚（它多一族 `e-num`、少一族 `f-proof` —— f-proof 走 D 自己那两行
#: `D_PROOF_PATH_RULES`）。
D_ANCHORS: tuple[str, ...] = ("reports/b-proof-000001.md", "reports/e-proof-000001.md",
                              "reports/e-num-000001.md")

#: 新落点：别人的角色目录（这一组由落点闸拒，不经过保留表）。
#:
#: 2026-11-23（PERM-MATRIX-FIX）：本文件原先用族名路径（`manuscripts/<别人>/<族>-proof-*`）
#: 来量角色目录闸。族名的逐角色矩阵补上之后，那一批格由更具体的保留表那一档先拒
#: （`reserved_framework_artifact`，拒信指该族产出角色）—— 两件事不再在同一格上读：
#: 族名那一档的正主是 `tests/test_fs_producer_matrix_any_landing.py`，这里改成同目录、
#: 非族名的路径，量的仍是"别人的正文/草稿目录对我敞不敞"。
LANDINGS: dict[str, tuple[str, ...]] = {
    "E": ("manuscripts/F/notes.md", "manuscripts/B/scratch.md", "work/B/scratch.md"),
    "G": ("manuscripts/F/notes.md", "manuscripts/B/scratch.md", "manuscripts/E/scratch.md"),
    "L": ("manuscripts/F/notes.md", "manuscripts/B/scratch.md", "manuscripts/E/scratch.md"),
    # 2026-11-23（RESERVED-D-FIX）：D 这一组同样不再用族名 —— 表里补了名字级三行
    # （`D_OTHER_FAMILY_RULES`：`prefix:b-proof-` / `prefix:e-proof-` / `prefix:e-num-`），
    # 族名路径现在由保留表那一档先说话（更具体："这一族的产出角色是 B/E"）。这一组要量的
    # 仍是"别人的角色目录对 D 敞不敞"，所以换成同目录、非族名的路径；族名那三族（含 D 自己
    # 目录里的那三格）的正主是 `tests/test_fs_reserved_d_family_any_landing.py`。
    "D": ("manuscripts/B/notes.md", "manuscripts/E/scratch.md", "work/E/scratch.md"),
}

#: 逐角色：旧锚那一档在表上对应哪些规则（反真空时摘掉的正是这些）。
#:
#: 2026-11-23（PERM-MATRIX-FIX）：族名的逐角色矩阵补上之后，`reports/<族>-*` 上每一格
#: 都有两条行接住（旧落点路径行 + 名字级族锚）。反真空要摘的是这一族对 D / E / G / L
#: 的全部规则 —— 只摘旧落点那几行时名字级那一行会接住，读数停在保留表那一档，
#: 「拒信换档」这条观察就无从成立（与 RESERVED-D-FIX 对 D 那一组同形）。
ROLE_RULES: dict[str, tuple[str, ...]] = {
    "E": (*(f"prefix:reports/{fam}-" for fam in FAMILIES),
          "prefix:f-proof-", "prefix:b-proof-", *FT.E_OWN_PROOF_PATH_RULES),
    "G": (*(f"prefix:reports/{fam}-" for fam in FAMILIES),
          *(f"prefix:{fam}-" for fam in ("f-proof", "b-proof", "e-proof", "e-num"))),
    "L": (*(f"prefix:reports/{fam}-" for fam in FAMILIES),
          *(f"prefix:{fam}-" for fam in ("f-proof", "b-proof", "e-proof", "e-num"))),
    # 2026-11-23（RESERVED-D-FIX）：D 的"别人的三族"现在两批行都在表上（旧落点 +
    # 名字级），反真空要摘的是这一族对 D 的全部规则 —— 只摘旧落点那三行时，名字级
    # 那行会接住 `reports/<族>-*`，读数停在保留表那一档，「拒信换档」这条观察就无从成立。
    "D": ("prefix:reports/b-proof-", "prefix:reports/e-proof-", "prefix:reports/e-num-",
          *FT.D_OTHER_FAMILY_RULES),
}


def _ws(path: pathlib.Path):
    root = path / "ws"
    store = Store(root)
    store.init()
    reg = build_registry(store=store, workspace_root=root).registry
    return root, reg


def _call(reg, role: str, tool: str, **params):
    """按某个角色的身份调一次工具（"我是谁"由 `calling_as` 挂上，与真机同一条路）。"""
    with calling_as("t-other-roles", role):
        return reg.call(tool, role=role, **params)


def _dropped(role: str, monkeypatch) -> None:
    """反真空打桩：把该角色本笔新增的那几行（旧锚）连同 `proofshape:` 一起摘掉。

    2026-11-22（B2b-1）：旧锚 `reports/` 上还压着一道退役闸，所以反真空的观察是
    "拒信换档"而不是"放行"（理由见 `test_dropping_that_roles_rows_turns_the_refusal_green`）。
    只摘角色行时"仍然被拒"这一条由
    `test_dropping_only_the_role_rows_keeps_them_refused` 单独钉住。
    """
    gone = set(ROLE_RULES[role])
    kept = tuple(row for row in FT.RESERVED_ARTIFACT_TABLE
                 if not (row[0] == role and row[1] in gone)
                 and not (row[0] == FT.MANUSCRIPT_ONLY_ROLE
                          and row[1].startswith(FT.PROOF_SHAPE_RULE_KIND + ":")))
    assert len(kept) == len(FT.RESERVED_ARTIFACT_TABLE) - len(gone) - 1, (
        f"{role} 那几行没找齐 ⇒ 这条反真空在核一个空集")
    monkeypatch.setattr(FT, "RESERVED_ARTIFACT_TABLE", kept)


def test_dropping_only_the_role_rows_keeps_them_refused(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """③ 的落点：只摘掉某个角色的那几行 ⇒ 同一批旧锚写入仍然被拒（形状行在管）。

    这不是"反真空失效"，而是补全后的分层读数：角色行给的是各自的拒信/角色归属，
    形状行给的是"这一类落点只有框架能写"。两层都在 ⇒ 摘一层不会开门。

    2026-11-22：路径用旧锚 —— 新落点那一组走的不是这张表，摘表上的行对它没有影响
    （那一组由角色目录闸拒，见 `LANDINGS`）。
    """
    role = "G"
    gone = set(ROLE_RULES[role])
    kept = tuple(row for row in FT.RESERVED_ARTIFACT_TABLE
                 if not (row[0] == role and row[1] in gone))
    assert len(kept) == len(FT.RESERVED_ARTIFACT_TABLE) - len(gone)
    monkeypatch.setattr(FT, "RESERVED_ARTIFACT_TABLE", kept)
    root, reg = _ws(tmp_path)
    for rel in ANCHORS:
        res = _call(reg, role, "fs.write", path=rel, content="摘掉角色行之后写的")
        assert res.ok is False, (rel, "摘掉角色行就开门了 ⇒ 形状行不在管这一批落点", res.meta)
        assert res.meta.get("kind") == KIND, (rel, res.meta)
        assert not (root / rel).exists(), (role, rel)


# ---------------------------------------------------------------- E


def test_e_cannot_write_other_roles_proof_families(tmp_path: pathlib.Path) -> None:
    """E 反向：旧锚三族（保留表）+ 新落点两个别人的目录（角色目录闸）都被拒。

    2026-11-22（E-ANCHOR）：另加一格 —— E 写自己那一族的新落点
    （`manuscripts/E/e-proof-*`）也受控拒。改前这一格是 `ok=True`（旧锚只认
    `reports/e-proof-`）；判据本体见 `tests/test_fs_e_anchor_new_landing.py`。
    """
    root, reg = _ws(tmp_path)
    for rel in ANCHORS:
        res = _call(reg, "E", "fs.write", path=rel, content="E 手写的证明稿")
        assert res.ok is False, (rel, res)
        assert res.meta.get("kind") == KIND, (rel, res.meta)
        assert res.meta.get("role") == "E", (rel, res.meta)
        assert not (root / rel).exists(), f"E 写 {rel} 被拒了却仍落盘"
    own = "manuscripts/E/e-proof-000001.md"
    res = _call(reg, "E", "fs.write", path=own, content="E 手写的证明稿")
    assert res.ok is False, ("E 写自己那一族的新落点却放行了（E-ANCHOR 的缺口回来了）", res)
    assert res.meta.get("kind") == KIND, (own, res.meta)
    assert not (root / own).exists(), f"E 写 {own} 被拒了却仍落盘"
    for rel in LANDINGS["E"]:
        res = _call(reg, "E", "fs.write", path=rel, content="E 手写的证明稿")
        assert res.ok is False, (rel, res)
        assert res.meta.get("kind") == LANDING_KIND, (
            f"{rel} 没被角色目录闸拒 ⇒ 别人的正文目录对 E 敞着", res.meta)
        assert res.meta.get("role") == "E", (rel, res.meta)
        assert not (root / rel).exists(), f"E 写 {rel} 被拒了却仍落盘"


def test_e_may_still_write_its_own_numeric_family(tmp_path: pathlib.Path) -> None:
    """E 正向：E 自己的普通数值族仍然写得进去。

    2026-11-22（B2b-1）：落点跟到 `work/E/`（`reports/` 退役，见
    `tests/test_b2b1_landing_gate.py`）。本判据测的是"别人的手稿族拒、自己的族不拒"，
    与落在哪个目录无关 —— 所以只换落点，判据要证明的东西一个字没变。
    """
    root, reg = _ws(tmp_path)
    rel = "manuscripts/E/e-num-000001.md"
    res = _call(reg, "E", "fs.write", path=rel, content="## 命题\n\n## 数值结果\n")
    assert res.ok is True, ("E 自己的数值族被误伤了", res)
    assert (root / rel).is_file()


# ---------------------------------------------------------------- G


def test_g_cannot_write_other_roles_proof_families(tmp_path: pathlib.Path) -> None:
    """G 反向：旧锚三族（保留表）+ 新落点三个别人的目录（角色目录闸）都被拒。"""
    root, reg = _ws(tmp_path)
    for rel in ANCHORS:
        res = _call(reg, "G", "fs.write", path=rel, content="G 手写的证明稿")
        assert res.ok is False, (rel, res)
        assert res.meta.get("kind") == KIND, (rel, res.meta)
        assert not (root / rel).exists(), f"G 写 {rel} 被拒了却仍落盘"
    for rel in LANDINGS["G"]:
        res = _call(reg, "G", "fs.write", path=rel, content="G 手写的证明稿")
        assert res.ok is False, (rel, res)
        assert res.meta.get("kind") == LANDING_KIND, (
            f"{rel} 没被角色目录闸拒 ⇒ 别人的正文目录对 G 敞着", res.meta)
        assert not (root / rel).exists(), f"G 写 {rel} 被拒了却仍落盘"


def test_g_may_still_write_its_own_typeset_output(tmp_path: pathlib.Path) -> None:
    """G 正向：`out/package/main.tex`（G 的论文正文）仍然写得进去。

    2026-11-17（DOCGATE2 ②）：这一格现在要过成文门（零签且零地基 ⇒ 拒），所以先补一份
    签（`seed_writing_material`）。本判据测的是保留表那一侧，补料之后断言一个字没改。
    """
    root, reg = _ws(tmp_path)
    seed_writing_material(Store(root))          # 成文门的前置料（不是本判据的被测对象）
    rel = "out/package/main.tex"
    res = _call(reg, "G", "fs.write", path=rel, content="\\documentclass{article}\n")
    assert res.ok is True, ("G 的论文正文被误伤了", res)
    assert (root / rel).is_file()


# ---------------------------------------------------------------- L


def test_l_cannot_write_other_roles_proof_families(tmp_path: pathlib.Path) -> None:
    """L 反向：旧锚三族 + 新落点三个别人的目录都被拒。

    2026-11-28（FIXCONN-7）：L 的通用 fs 写口整组不在它面上
    （`fs_tools.NO_GENERIC_FS_WRITE_ROLES`）⇒ 这一组拿到的是更靠前的那一档
    `role_denied`（"不在这个角色的可调用面里"）。两档都认，但只认这两档：
    把面那一档摘掉时它必须退回保留表那一档（反真空见
    `test_losing_the_face_exclusion_falls_back_to_the_reserved_table`），
    所以换成任何别的码照样红。
    """
    root, reg = _ws(tmp_path)
    allowed = {KIND, "role_denied"}
    for rel in ANCHORS:
        res = _call(reg, "L", "fs.write", path=rel, content="L 手写的证明稿")
        assert res.ok is False, (rel, res)
        assert res.meta.get("kind") in allowed, (rel, res.meta)
        assert not (root / rel).exists(), f"L 写 {rel} 被拒了却仍落盘"
    for rel in LANDINGS["L"]:
        res = _call(reg, "L", "fs.write", path=rel, content="L 手写的证明稿")
        assert res.ok is False, (rel, res)
        assert res.meta.get("kind") in allowed, (
            f"{rel} 没被拦 ⇒ 别人的正文目录对 L 敞着", res.meta)
        assert not (root / rel).exists(), f"L 写 {rel} 被拒了却仍落盘"


def test_l_may_still_write_its_formal_artifact(tmp_path: pathlib.Path) -> None:
    """L 正向：`code/formal/<名>.lean` 这条落点仍然是 L 的 —— 写它的只有 `formal.formalize`。

    2026-11-28（FIXCONN-7）改口径：通用写口对 L 整组关掉，于是"仍写得进去"这件事的
    观察从 `fs.write` 挪到面上 —— `formal.formalize` 在 L 面上（它是这条落点的唯一写法：
    源码 + 逐步对照 `code/formal/<名>.steps.jsonl` + sha 一笔落成），而 `fs.write` 那条路
    拿到 `role_denied`、零落盘。真"写进去了"的证据在 `tests/test_rehearsal_c11_formal.py`
    （它真跑检查器，不是只读声明）。
    """
    root, reg = _ws(tmp_path)
    face = {spec.name for spec in reg.for_role("L")}
    assert "formal.formalize" in face, ("L 的形式化落点没有写口了", sorted(face))
    rel = "code/formal/000004.lean"
    res = _call(reg, "L", "fs.write", path=rel, content="theorem t : True := trivial\n")
    assert res.ok is False, ("L 又拿得到 fs.write 了", res)
    assert res.meta.get("kind") == "role_denied", res.meta
    assert not (root / rel).exists(), "L 的 fs.write 被拒了却仍落盘"


def test_losing_the_face_exclusion_falls_back_to_the_reserved_table(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """反真空：把 L 的面排除摘掉 ⇒ 它又拿得到 `fs.write`，那时由保留表接住族名稿。

    两件事一起证明：这一组的绿既来自面那一道（新加的），也仍来自保留表那一道
    （原有的）—— 只摘一道不会让"L 能手写别人的族名稿"这件事复活。
    """
    monkeypatch.setattr(FT, "NO_GENERIC_FS_WRITE_ROLES", ())
    root, reg = _ws(tmp_path)
    rel = "reports/f-proof-000001.md"
    res = _call(reg, "L", "fs.write", path=rel, content="x")
    assert res.ok is False, ("摘掉面排除之后 L 能写族名稿了", res)
    assert res.meta.get("kind") in {KIND, "reports_is_retired"}, res.meta
    assert not (root / rel).exists()


# ---------------------------------------------------------------- D


def test_d_cannot_write_b_or_e_families(tmp_path: pathlib.Path) -> None:
    """D 反向：旧锚 b/e-proof + e-num（保留表）+ 新落点 B/E/work-E 的非族名路径（角色目录闸）。

    2026-11-23（RESERVED-D-FIX）：族名路径（`manuscripts/B/b-proof-*` 等）现在由保留表
    那三行名字级规则接住（同样是受控拒，拒信指该族产出角色），本判据量的角色目录闸改用
    非族名路径；族名那三族由 `test_fs_reserved_d_family_any_landing.py` 钉住。
    """
    root, reg = _ws(tmp_path)
    for rel in D_ANCHORS:
        res = _call(reg, "D", "fs.write", path=rel, content="D 手写的别人的手稿")
        assert res.ok is False, (rel, res)
        assert res.meta.get("kind") == KIND, (rel, res.meta)
        assert res.meta.get("role") == "D", (rel, res.meta)
        assert not (root / rel).exists(), f"D 写 {rel} 被拒了却仍落盘"
    for rel in LANDINGS["D"]:
        res = _call(reg, "D", "fs.write", path=rel, content="D 手写的别人的手稿")
        assert res.ok is False, (rel, res)
        assert res.meta.get("kind") == LANDING_KIND, (
            f"{rel} 没被角色目录闸拒 ⇒ 别人的正文/草稿目录对 D 敞着", res.meta)
        assert res.meta.get("role") == "D", (rel, res.meta)
        assert not (root / rel).exists(), f"D 写 {rel} 被拒了却仍落盘"


def test_d_may_still_write_its_own_research_manuscript(tmp_path: pathlib.Path) -> None:
    """D 正向：D 的研究手稿仍然写得进去。

    2026-11-04 补充裁定：研究手稿是 D 的既有交付物；本笔收窄的是"别人的手稿族"，
    不是 D 自己的交付面。

    2026-11-22（B2b-1）：落点跟到 `manuscripts/D/`（`reports/` 退役）—— 正文按角色
    分目录，D 的正文目录就是 `manuscripts/D/`。旧落点反过来是一条否定读数。
    """
    root, reg = _ws(tmp_path)
    rel = "manuscripts/D/RESEARCH.md"
    res = _call(reg, "D", "fs.write", path=rel, content="# 研究手稿\n\n## 成果概述\n")
    assert res.ok is True, ("D 的研究手稿被误伤了", res)
    assert (root / rel).is_file()
    gone = _call(reg, "D", "fs.write", path="reports/RESEARCH.md", content="# 研究手稿\n")
    assert gone.ok is False and gone.meta.get("kind") == "reports_is_retired", gone


# ---------------------------------------------------------------- 反真空 + 读数


@pytest.mark.parametrize("role", ("E", "G", "D"))
def test_dropping_that_roles_rows_turns_the_refusal_green(
        tmp_path: pathlib.Path, monkeypatch, role: str) -> None:
    """反真空：把该角色那几行（连同 `proofshape:`）摘掉 ⇒ 旧锚的拒信换档。

    L 不在这一组里了（2026-11-28 FIXCONN-7）：它现在连 `fs.write` 都拿不到，摘掉表上
    那几行不会换档 —— 那一档的反真空改由
    `test_losing_the_face_exclusion_falls_back_to_the_reserved_table` 判（摘面那一道、
    由保留表接住）。

    2026-11-22（B2b-1）：`reports/` 上还压着一道退役闸，两条闸串联时后一道会接住
    前一道漏下的 —— 所以"摘掉就放行"不再是对的观察（也不该是：`reports/` 退役对谁
    都是同一句话）。观察改成拒信换档：摘掉该角色那几行之后同一批旧锚仍被拒，但
    受控码变成 `reports_is_retired`，于是"这一组的绿来自那几行"仍然读得出来
    （表若一直缺那几行，那一档的拒信就永远出不来）。
    """
    _dropped(role, monkeypatch)
    root, reg = _ws(tmp_path)
    rels = D_ANCHORS if role == "D" else ANCHORS
    for rel in rels:
        res = _call(reg, role, "fs.write", path=rel, content="改前状态：写得进去")
        assert res.ok is False, (role, rel, res)
        assert res.meta.get("kind") == "reports_is_retired", (
            f"{role} 那几行被摘掉了，拒信却还是保留表那一档（{rel}）"
            "⇒ 这一组的绿不来自它们", res.meta)
        assert not (root / rel).exists(), (role, rel, "被拒了却仍落盘")


def test_the_table_names_are_complete_for_the_five_roles() -> None:
    """读数：三族对 A / B / E / G / L 都在表上；D 另有 b/e/e-num 三行。

    为什么钉读数：名单补全这件事的形态就是"表上有哪几行"；只钉行为不钉名单，
    下一次"再加一个角色"时不会有人发现它又一次只补了一半。

    2026-11-22：E-ANCHOR 把"E 自己那一族"的新落点锚补上了；其余角色的新落点仍由
    角色目录闸管，所以这一条按旧落点读名单（旧锚一个字没动），另加一条断言读
    E 的新锚（否则"补了没有"只能靠行为判据间接看出来）。
    """
    table = FT.RESERVED_ARTIFACT_TABLE
    for fam in FAMILIES:
        rule = f"prefix:reports/{fam}-"
        roles = {who for who, got in table if got == rule}
        assert {"A", "B", "E", "G", "L"} <= roles, (fam, sorted(roles))
        # 这三族不许出现"表外角色"（F 是产出侧但 `f-proof-*` 走它自己的名字档；
        # M 走自己的两行）—— 名单只该是这五个加 D（b/e 两族）。
        assert roles <= {"A", "B", "D", "E", "G", "L"}, (fam, sorted(roles))
    for rule in ("prefix:reports/b-proof-", "prefix:reports/e-proof-",
                 "prefix:reports/e-num-"):
        assert "D" in {who for who, got in table if got == rule}, rule
    assert {who for who, got in table if got == "prefix:reports/f-proof-"} == {
        "A", "B", "E", "G", "L"}, "f-proof 一族不该有 D（D 的 f-proof 走它自己那两行）"
    # 2026-11-22（E-ANCHOR）：E 自己那一族的新落点锚（`manuscripts/E/e-proof-`）。
    assert set(FT.E_OWN_PROOF_PATH_RULES) <= {rule for who, rule in table if who == "E"}, (
        "E 那一族的新落点锚不见了 ⇒ test_e_cannot_write_other_roles_proof_families 会红")
    # 2026-11-22（G-ANCHOR）：G 的论文正文那一族（`manuscripts/G/`）。
    assert set(FT.G_MANUSCRIPT_PATH_RULES) <= {rule for who, rule in table if who == "G"}, (
        "G 的论文正文锚不见了 ⇒ G 又能用自己的 fs.write 手写主稿（教法已改成不许写）")
    # D 的证明稿拒信仍是同一句（派 F）：`D_OTHER_PROOF_PREFIXES` 与表里那两行同源。
    d_rows = {rule for who, rule in table if who == "D"}
    assert set(FT.D_OTHER_PROOF_PREFIXES) <= d_rows, (
        "D 的「别人的证明族」规则与表里的行漂了")
    # 2026-11-23（RESERVED-D-FIX）：D 的"别人的三族"另有名字级那三行 —— 任何落点都拒，
    # 与 `RESERVED_PATH_HINT` 那句同口径（判据正主：`test_fs_reserved_d_family_any_landing.py`）。
    assert set(FT.D_OTHER_FAMILY_RULES) <= d_rows, (
        "D 的三族名字级行与 `D_OTHER_FAMILY_RULES` 漂了")
    assert ("D", "prefix:f-proof-") in table and ("D", "suffix:-proof.md") in table, (
        "D 自己的证明稿形状那两行不见了")
