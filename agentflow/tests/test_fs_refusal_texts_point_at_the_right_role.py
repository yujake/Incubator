# -*- coding: utf-8 -*-
"""REFUSAL-TEXT-2：拒信必须把人指到「对的角色 / 对的落点」（四条，逐条 a 正控 + b 反真空）。

## 四条现场（改前实测：`temp/refusaltext2/probe_before.py` 的逐字读数）

```text
① E 写自己的穷举证明稿（旧落点 reports/e-proof-000001.md）⇒ 受控拒，但拒信是通用那句
   「用 F 的 proof 动作 / D 的交付动作」—— E 的专用拒信 E_OWN_PROOF_MESSAGE 只接了新落点
   manuscripts/E/e-proof-*。E 写自己的稿，读到的是 F / D 的规矩。
② _F_MANUSCRIPT_REF 的正则里写死 reports、_F_MANUSCRIPT_DIRS 里写死 manuscripts/F
   （真身分别是 _RESERVED_DIR 与 manuscriptfamily.dir_of("f-proof")）⇒ 落点再变就漂。
③ fs.write 的 path 说明写「e-num- 只对 D 拒」—— 实测矩阵是：E 的草稿 manuscripts/E/e-num-* 可写
   （E 的正控），A/B 换目录也拒，D 只拒旧落点、notes/e-num-* 放行 ⇒ 原句会被读反。
④ fs.edit 的 path 说明仍是短句「相对工作区根的路径」，矩阵只接在 fs.write 上
   ⇒ 两个写口的说明面不一致。
```

## 判据结构

每条两个函数式判据：a 是「改后必须成立」（读真工具 / 读真常量），b 是反真空
（把改前那句话 / 那个口径喂回同一个判定函数 ⇒ 必须判红）。判据本身不写死期望值：
族目录从 `manuscriptfamily` 现读、保留面从 `RESERVED_ARTIFACT_TABLE` 现读、
「别的角色一律拒」由真工具现探。

零模型、只落临时工作区；不碰 `projects/`。
"""
from __future__ import annotations

import pathlib
import re
import sys

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow import manuscriptfamily as MF          # noqa: E402
from agentflow.conductor import calling_as           # noqa: E402
from agentflow.store import Store                    # noqa: E402
from agentflow.tools import build_registry           # noqa: E402
from agentflow.tools import fs_tools as FT           # noqa: E402

#: 受控码（保留表那一档）。
KIND = "reserved_framework_artifact"

#: E 自己那条产出链上必须被点到的三格（`E_OWN_PROOF_MESSAGE` 的出路）。
E_CHAIN_HINTS: tuple[str, ...] = (
    "verify.run_experiment", "exhaustionreport.land_manuscript", "manuscripts/E/")

#: 改前 E 在旧落点上读到的两句"别人的规矩"（反真空用）。
F_D_POINTERS: tuple[str, ...] = ("F 的 proof 动作", "D 的交付动作")

#: 改前 `fs.edit` 的 `path` 说明（逐字；反真空用）。
OLD_EDIT_PATH_HINT = "相对工作区根的路径"

#: 改前那句会被读反的话（逐字片段；反真空用）。
OLD_E_NUM_SENTENCE = "E/G/L 拒前三族（`e-num-` 只对 D 拒）"

#: 改前 `_F_MANUSCRIPT_REF` / `_F_MANUSCRIPT_DIRS` 写死的那两份（反真空用）。
OLD_F_DIRS: tuple[str, ...] = ("manuscripts/F", "reports")
OLD_F_REF = re.compile(
    r"(?:manuscripts[/\\][A-Za-z]+|reports)[/\\]f-proof-[A-Za-z0-9_.\-]+\.md",
    re.IGNORECASE)


def _ws(base: pathlib.Path):
    """一个空工作区 + 装配好的工具面（与真机同一条装配入口）。"""
    root = base / "ws"
    store = Store(root)
    store.init()
    reg = build_registry(store=store, workspace_root=root).registry
    return root, reg


def _write(reg, role: str, rel: str):
    with calling_as("t-rt2", role):
        return reg.call("fs.write", role=role, path=rel, content="## 命题\n\n手写的一笔\n")


# ---------------------------------------------------------------- ① E 自己的证明稿


def e_own_way_out_problems(error: str) -> list[str]:
    """E 自己那一族的拒信是否把出路指到 E 的产出链（空清单 = 指对了）。"""
    text = str(error or "")
    out = [f"没点到 E 的出路 {hint!r}" for hint in E_CHAIN_HINTS if hint not in text]
    out += [f"还在指 {wrong!r}（E 不是「派产出方」）"
            for wrong in F_D_POINTERS if wrong in text]
    return out


def test_a_e_own_proof_refusal_points_at_e_chain(tmp_path: pathlib.Path) -> None:
    """a：E 写自己那一族（旧落点与新落点两处）⇒ 拒信都指 E 自己的产出链。"""
    table = FT.RESERVED_ARTIFACT_TABLE
    for rule in FT.E_OWN_PROOF_FAMILY_RULES:
        assert ("E", rule) in table, ("分派用的规则在表上没有对应行", rule)
    root, reg = _ws(tmp_path)
    for rel in ("reports/e-proof-000001.md", "manuscripts/E/e-proof-000001.md"):
        res = _write(reg, "E", rel)
        assert res.ok is False, (rel, res.to_dict())
        assert res.meta.get("kind") == KIND, (rel, res.meta)
        assert not (root / rel).exists(), f"E 写 {rel} 被拒了却仍落盘"
        assert e_own_way_out_problems(res.error) == [], (rel, res.error)


def test_b_the_old_e_dispatch_loses_the_e_own_chain(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """b（反真空）：把分派退回旧口径（只认新落点）⇒ 旧落点不再读到 E 专用那句 ⇒ a 必红。

    2026-11-22（REFUSAL-24）：通用那句现在也按族指到 E（不再指 F/D），所以"退回旧口径就
    把人指去 F/D"这半条已经不成立；但 a 判的是"E 撞自己那一族时读到的是不是 E 自己那条
    产出链"，退回旧口径后通用那句没有 `verify.run_experiment` / `exhaustionreport` /
    `manuscripts/E/` 三格 ⇒ a 仍然必红。通用那句的产出角色仍对（这是 REFUSAL-24 的新不变量）。
    """
    monkeypatch.setattr(FT, "E_OWN_PROOF_FAMILY_RULES", FT.E_OWN_PROOF_PATH_RULES)
    rel = "reports/e-proof-000002.md"
    root, reg = _ws(tmp_path)
    res = _write(reg, "E", rel)
    assert res.ok is False and res.meta.get("kind") == KIND, (rel, res.to_dict())
    assert not (root / rel).exists(), "被拒了却仍落盘"
    assert res.error != FT.E_OWN_PROOF_MESSAGE.format(path=rel), (
        "旧口径下旧落点仍读到 E 专用那句 ⇒ 这条反真空打偏了", res.error)
    assert "产出角色是 **E**" in res.error, (
        "退回旧口径后通用那句把人指去了别人（REFUSAL-24 的族注入没生效？）", res.error)
    assert e_own_way_out_problems(res.error), (
        "旧口径下的拒信仍判「指对了」⇒ a 的绿是纸面通过")


# ---------------------------------------------------------------- ② F 的稿落点从真身派生


def f_ref_problems(dirs, pattern, family_dir: str, legacy_dir: str) -> list[str]:
    """F 稿的两处落点 / 引用面与真身的一致性缺口（空清单 = 一致）。

    期望值由调用方从真身现取（`manuscriptfamily.dir_of("f-proof")` 与 `_RESERVED_DIR`），
    所以「真身搬走而读面没跟」这一档是同一份差异，不在判据里另写一套。
    """
    out: list[str] = []
    if tuple(dirs) != (family_dir, legacy_dir):
        out.append(f"落点 {tuple(dirs)!r} ≠ (族目录, 退役目录) {(family_dir, legacy_dir)!r}")
    for rel in (f"{family_dir}/f-proof-000001.md", f"{legacy_dir}/f-proof-000001.md"):
        if not pattern.search(rel):
            out.append(f"引用正则认不出真身落点 {rel!r}")
    return out


def test_c_f_manuscript_landings_are_derived_from_the_family_table(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """a：落点与引用正则都从真身现读；b：真身搬走 ⇒ 读面跟着搬（写死的那份必红）。"""
    family_dir = MF.dir_of("f-proof")
    legacy_dir = FT._RESERVED_DIR
    assert f_ref_problems(FT._f_manuscript_dirs(), FT._f_manuscript_ref(),
                          family_dir, legacy_dir) == []

    # b（反真空）：把三个真身一起搬到别处 —— 新代码必须跟着搬。
    monkeypatch.setattr(MF, "MANUSCRIPT_ROOT", "papers")
    monkeypatch.setattr(MF, "dir_of",
                        lambda fam: "papers/F" if fam == "f-proof" else MF.dir_of(fam))
    monkeypatch.setattr(FT, "_RESERVED_DIR", "old-reports")
    moved = ("papers/F", "old-reports")
    assert FT._f_manuscript_dirs() == moved, (
        "族表/退役目录搬走之后落点没跟着搬 ⇒ ② 仍是写死的那一份", FT._f_manuscript_dirs())
    assert f_ref_problems(FT._f_manuscript_dirs(), FT._f_manuscript_ref(),
                          "papers/F", "old-reports") == []
    # 行为面：候选扫描与引用识别都跟着真身走（不是只有两个常量对上了）。
    root = tmp_path / "drift"
    (root / "papers/F").mkdir(parents=True)
    (root / "papers/F/f-proof-000001.md").write_text("# 稿\n", encoding="utf-8")
    assert FT._cites_an_f_manuscript(root, "引用 `papers/F/f-proof-000001.md`") is True, (
        "真身搬走之后引用那一条认不出来了 ⇒ 候选扫描 / 引用正则有一处没跟")
    # 旧写死的那一对（改前原文）在真身搬走之后必须判红。
    assert f_ref_problems(OLD_F_DIRS, OLD_F_REF, "papers/F", "old-reports"), (
        "写死的那一份在真身搬走之后仍判一致 ⇒ 这条反真空是纸面通过")


# ---------------------------------------------------------------- ③ e-num 那句不许读反


def e_num_hint_problems(hint: str) -> list[str]:
    """`path` 说明里 e-num 那一句的可读性缺口（空清单 = 不会读反）。"""
    text = str(hint or "")
    out: list[str] = []
    if "manuscripts/E/e-num-" not in text:
        out.append("没点 `manuscripts/E/e-num-*`（这一族只有 E 自己能写）")
    if "只有 E 自己能写" not in text:
        out.append("没写「只有 E 自己能写」")
    if "只对 D 拒" in text:
        out.append("还留着会被读反的「只对 D 拒」")
    return out


def test_d_e_num_is_only_writable_by_e_and_the_hint_says_so(
        tmp_path: pathlib.Path) -> None:
    """a：说明面不会读反，且与真工具一致（E 可写、别的角色一律拒）。"""
    assert e_num_hint_problems(FT.RESERVED_PATH_HINT) == [], FT.RESERVED_PATH_HINT
    root, reg = _ws(tmp_path)
    mine = "manuscripts/E/e-num-000001.md"
    res = _write(reg, "E", mine)
    assert res.ok is True, ("E 自己的数值草稿被误伤了（它是这一族的正控）", res.to_dict())
    assert (root / mine).is_file()
    for i, role in enumerate(("A", "B", "D", "G"), start=2):
        rel = f"manuscripts/E/e-num-{i:06d}.md"
        res = _write(reg, role, rel)
        assert res.ok is False, (role, rel, "别的角色写 E 的草稿族却放行了", res.to_dict())
        assert not (root / rel).exists(), f"{role} 写 {rel} 被拒了却仍落盘"


def test_e_the_old_e_num_sentence_is_red() -> None:
    """b（反真空）：改前那句（「`e-num-` 只对 D 拒」）喂回同一判定 ⇒ 必红。"""
    assert e_num_hint_problems(OLD_E_NUM_SENTENCE), (
        "改前那句仍判「不会读反」⇒ ③ 的判据是纸面通过")


# ---------------------------------------------------------------- ④ 两个写口同一份说明面


def door_hint_problems(description: str) -> list[str]:
    """一个写口的 `path` 说明是否接上了同一份矩阵（空清单 = 接上了）。"""
    text = str(description or "")
    out = [f"说明面缺 {marker!r}"
           for marker in ("保留面（`reserved_framework_artifact`）", "manuscripts/E/e-num-")
           if marker not in text]
    if text != FT.RESERVED_PATH_HINT:
        out.append("没有与 `fs.write` 共用 `RESERVED_PATH_HINT`（说明面各写一份）")
    return out


def test_f_both_write_doors_share_one_path_matrix(tmp_path: pathlib.Path) -> None:
    """a：`fs.write` 与 `fs.edit` 的 `path` 说明是同一份矩阵（不抄第二份）。"""
    _root, reg = _ws(tmp_path)
    for name in ("fs.write", "fs.edit"):
        desc = str(reg.get(name).params["properties"]["path"]["description"])
        assert door_hint_problems(desc) == [], (name, desc)


def test_g_the_old_short_edit_hint_is_red() -> None:
    """b（反真空）：改前 `fs.edit` 的短句喂回同一判定 ⇒ 必红。"""
    assert door_hint_problems(OLD_EDIT_PATH_HINT), (
        "改前那句短句仍判「接上了」⇒ ④ 的判据是纸面通过")
