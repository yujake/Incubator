# -*- coding: utf-8 -*-
"""G-ANCHOR 判据：保留表补上 G 的论文正文（`manuscripts/G/<doc_id>.md`）。

## 缺口（E-ANCHOR 上报 / 本路改前实测，2026-11-22）

```text
G  fs.write("manuscripts/G/000000.md")  ⇒ ok=True   （改前；`_reserved_artifact_rule` 返回 None）
```

`manuscripts/G/` 是 G 自己的角色目录，落点闸（`_landing_refusal`）对它放行；而保留表里
没有任何一行接住这一族。它由 `doc.build_document`（写 `documents` 行 + 渲染 markdown）与
`G.revise` / `G.refresh_markdown`（同一份渲染函数的改稿与重画）产出 —— 手写它等于把行、
`content_sha256`、断言与依赖表一起跳过，而盘上那份文件看起来完全合法。

## 教法与锚同一笔

只加锚不改教法会造出「教法说能写、拒信说你不能」两个窗口：`tools/doc_tools.py` 里有两处
文案在教 G 手写正文（覆盖守卫的拒信、`out_path` 参数的 description）。本路与锚同一笔把它们
改成「主稿由 `doc.build_document` 渲染；你只改它要的输入（claims / sections），别手写正文」
—— 那两处都不在十一格提示词摘要里（参数 description 不进 system prompt：`agent_prompts.
tools_lines` 只印 summary 与键名），所以不动 p317。

## 判据 a–d

| 判据 | 造什么 | 期望 |
|---|---|---|
| a | G 写（`fs.write` 与 `fs.edit` 两条写口）`manuscripts/G/000000.md` | 受控拒 `reserved_framework_artifact`、零写入，拒信指 G 的渲染链（`doc.build_document` / `G.revise` / `G.refresh_markdown`） |
| b | G 调 `doc.build_document` | 正常产出 `manuscripts/G/000000.md`（正控：渲染这条路不受锚影响）；G 仍能 `fs.read` 它 |
| c | A / F / D / E 写 `manuscripts/G/000000.md` | 各自 `not_your_role_directory`（落点闸那一档，一个字没变） |
| c2 | G 写 `manuscripts/G/figure.txt` | 放行 —— 锚只收 `.md`，"G 什么都不能写"不是这一笔的意思 |
| d | 摘掉 G 那一行 | a 必须变红（写成 ok=True 并落盘）—— 绿来自这一行本身 |
| e | 两处教法文案 | 拒信与声明都不再教 `fs.edit` / `fs.write` 写主稿，改教 `doc.build_document`（反真空：旧句必红） |
| f | `fs.write` 的 `path` description（`RESERVED_PATH_HINT`）逐族点名 | 「产出角色自己也不可手写」的族（现算四族：`f-proof` / `b-proof` / `e-proof` / G 的论文正文）一族都不能少 —— 表补了 `("G", "prefix:manuscripts/G/")` 而说明面还停在「四族」，这一条就是那个缺口 |
| f2 | 从说明里删掉任一族 | f 必红（逐族各发一次；`e-num` 不在这条判据里 —— E 写自己的草稿是正控） |
| g | 装配后 `fs.write` 的 `path` description | 就是 `RESERVED_PATH_HINT` 且点到 `manuscripts/G/`：参数 description 进工具声明、不进 system prompt（`agent_prompts.tools_lines` 只印 summary 与键名） |
"""
from __future__ import annotations

import inspect
import pathlib
import sys

import pytest

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow import schema as S
from agentflow.conductor import calling_as
from agentflow.store import Store
from agentflow.tools import build_registry
from agentflow.tools import doc_tools as DT
from agentflow.tools import fs_tools as FT

#: 受控码（与保留表同一档）。
KIND = "reserved_framework_artifact"

#: 落点闸那一档的受控码（`manuscripts/` 的第二段不是调用者自己的角色）。
LANDING_KIND = "not_your_role_directory"

#: G 的那条锚（本路补的那一行；反真空摘的正是它）。
G_ROW = ("G", f"prefix:{FT.G_MANUSCRIPT_DIR}/")

#: 改前的两句教法（逐字；判据 e 的反真空用）。
OLD_CLOBBER = "要写主稿请用 `fs.edit` / `fs.write`"
OLD_DESCRIPTION = "要改主稿请用 `fs.edit`"


def _ws(base: pathlib.Path):
    """一个空工作区 + 装配好的工具面（与真机同一条装配入口）。"""
    root = base / "ws"
    store = Store(root)
    store.init()
    reg = build_registry(store=store, workspace_root=root).registry
    return root, store, reg


def _write(reg, role: str, rel: str):
    """按某个角色的身份调一次 `fs.write`（"我是谁"由 `calling_as` 挂上）。"""
    with calling_as("t-g-anchor", role):
        return reg.call("fs.write", role=role, path=rel, content="## 命题\n\n手写的一笔\n")


def _statement(store: Store, stmt_id: str = "000000") -> None:
    """一行有效地基（`proof_text` 非空 ⇒ 成文门放行，`doc.build_document` 走得通）。"""
    stmt = S.Statement(
        stmt_id=stmt_id, origin="own_result", kind="theorem", label=f"Theorem {stmt_id}",
        statement_text="命题短版", statement_full="若假设 A 成立，则结论 B 成立",
        proof_text="Proof. 由定义直接得到。", quote_verified=True,
        quote_reason="逐字比对通过", evidence_kind="cross_check", status="active",
        created_at="2026-11-22T20:05:00+08:00")
    stmt.validate()
    with store.tx("statements", actor="test", note="stmt probe") as tx:
        tx.upsert("statements", stmt.to_dict(), note="stmt probe")


def _claims():
    return [{"text": "两族闭式的坐标型推导在交叉验证下成立", "citations": ["stmt:000000"],
             "evidence_kind": "cross_check", "section": "1",
             "disclaimer": "数值交叉验证，不构成证明"}]


# ---------------------------------------------------------------- a：G 的论文正文


def test_a_g_cannot_hand_write_its_own_manuscript(tmp_path: pathlib.Path) -> None:
    """a：G 写 `manuscripts/G/000000.md` ⇒ 受控拒、零写入、拒信给 G 的正路（两条写口）。"""
    rel = "manuscripts/G/000000.md"
    assert FT._reserved_artifact_rule(rel, "G") in FT.G_MANUSCRIPT_PATH_RULES, (
        "表里没有接住 G 自己那一族 ⇒ a 这一条在核一个空判据")
    root, _store, reg = _ws(tmp_path)
    res = _write(reg, "G", rel)
    assert res.ok is False, ("改前 ok=True（缺口）；改后必须受控拒", res.to_dict())
    assert res.meta.get("kind") == KIND, res.meta
    assert res.meta.get("role") == "G", res.meta
    assert not (root / rel).exists(), "被拒了却仍落盘"
    error = str(res.error or "")
    for hint in ("doc.build_document", "G.revise", "G.refresh_markdown", "别手写正文"):
        assert hint in error, f"拒信没给 G 的出路 {hint!r}：{error}"


def test_a2_the_edit_mouth_is_closed_too(tmp_path: pathlib.Path) -> None:
    """a2：`fs.edit` 是同一条保留表（教法里点名的第二条写口）⇒ 同样受控拒。"""
    rel = "manuscripts/G/000000.md"
    root, _store, reg = _ws(tmp_path)
    (root / "manuscripts" / "G").mkdir(parents=True, exist_ok=True)
    target = root / rel
    target.write_text("## 命题\n\n原来的一笔\n", encoding="utf-8")
    with calling_as("t-g-anchor", "G"):
        res = reg.call("fs.edit", role="G", path=rel,
                       old_string="原来的一笔", new_string="手写改掉的一笔")
    assert res.ok is False, ("`fs.edit` 还能改主稿 ⇒ 教法里那条路仍是开的", res.to_dict())
    assert res.meta.get("kind") == KIND, res.meta
    assert "原来的一笔" in target.read_text(encoding="utf-8"), "被拒了却改动了内容"


# ---------------------------------------------------------------- b：框架渲染这条路


def test_b_build_document_still_renders_the_manuscript(tmp_path: pathlib.Path) -> None:
    """b（正控）：G 调 `doc.build_document` ⇒ 照旧产出；G 仍读得到那份稿。"""
    root, store, reg = _ws(tmp_path)
    _statement(store)
    with calling_as("t-g-anchor", "G"):
        built = reg.call("doc.build_document", role="G", kind="note",
                         title="研究手稿", claims=_claims())
    assert built.ok is True, (built.error, built.meta)
    rel = str((built.data or {}).get("markdown_path") or "")
    assert rel == "manuscripts/G/000000.md", rel
    assert (root / rel).is_file(), "渲染这条路被锚误伤了"
    assert len(store.rows("documents")) == 1, store.rows("documents")
    # 锚只管"手写"，不管"读"：G 仍要读得回自己那份稿（它是审校的输入）。
    with calling_as("t-g-anchor", "G"):
        read = reg.call("fs.read", role="G", path=rel)
    assert read.ok is True, read.to_dict()


# ---------------------------------------------------------------- c：别人的角色目录


@pytest.mark.parametrize("role", ("A", "F", "D", "E"))
def test_c_other_roles_are_still_refused_by_the_landing_gate(
        tmp_path: pathlib.Path, role: str) -> None:
    """c：别的角色写 `manuscripts/G/…` ⇒ 仍是落点闸那一档（受控码不变）。"""
    rel = "manuscripts/G/000000.md"
    root, _store, reg = _ws(tmp_path)
    res = _write(reg, role, rel)
    assert res.ok is False, (role, res.to_dict())
    assert res.meta.get("kind") == LANDING_KIND, (role, res.meta)
    assert not (root / rel).exists(), f"{role} 写 {rel} 被拒了却仍落盘"


# ---------------------------------------------------------------- c2：锚的边界


def test_c2_the_anchor_only_covers_markdown(tmp_path: pathlib.Path) -> None:
    """c2：同一目录下的非 `.md` 仍可写 —— 锚只收渲染产物那一族，不是"G 什么都不能写"。"""
    rel = "manuscripts/G/figure.txt"
    root, _store, reg = _ws(tmp_path)
    assert FT._reserved_artifact_rule(rel, "G") is None, (
        "锚把 `manuscripts/G/` 下所有文件都收进去了（保留了 `_reserved_artifact_rule` 的"
        " `.md` 口径）")
    res = _write(reg, "G", rel)
    assert res.ok is True, ("G 在自己目录下的非正文文件被误伤了", res.to_dict())
    assert (root / rel).is_file()


# ---------------------------------------------------------------- d：反真空


def test_d_dropping_the_g_row_turns_a_red(
        tmp_path: pathlib.Path, monkeypatch) -> None:
    """d（反真空）：摘掉 G 那一行 ⇒ a 那一条必须变红（写得进去、真落盘）。

    打桩点是那张表本身（`fs_tools.RESERVED_ARTIFACT_TABLE`），不是匹配器：于是
    "G 写自己那一族被拒"的来源精确地是这一行，而不是落点闸或别处顺手写的判断
    （`manuscripts/G/` 是 G 自己的目录，落点闸对它放行 —— 这一条就是那个对照）。
    """
    kept = tuple(row for row in FT.RESERVED_ARTIFACT_TABLE if row != G_ROW)
    assert len(kept) == len(FT.RESERVED_ARTIFACT_TABLE) - 1, (
        "G 那一行没找齐 ⇒ 这条反真空在核一个空集")
    monkeypatch.setattr(FT, "RESERVED_ARTIFACT_TABLE", kept)
    rel = "manuscripts/G/000000.md"
    root, _store, reg = _ws(tmp_path)
    res = _write(reg, "G", rel)
    assert res.ok is True, ("G 那一行被摘掉了却还是拒绝 ⇒ a 的绿不来自它", res.to_dict())
    assert (root / rel).is_file(), "摘掉锚之后应该真的落盘"


# ---------------------------------------------------------------- e：教法与拒信同窗


def _teaching_problems(text: str) -> list[str]:
    """一段模型可见文案有没有在教 G 手写主稿（空清单 = 教的是渲染那条路）。"""
    out: list[str] = []
    if "主稿由 `doc.build_document` 渲染" not in text:
        out.append("没教「主稿由 `doc.build_document` 渲染」")
    if "别手写正文" not in text:
        out.append("没写「别手写正文」")
    for old in ("fs.edit", "fs.write"):
        if old in text:
            out.append(f"仍在教 G 用 `{old}` 写主稿")
    return out


def test_e_the_teaching_and_the_anchor_moved_together(tmp_path: pathlib.Path) -> None:
    """e：两处教法文案与锚同窗（拒信 = 真调用读；声明 = 工具面读）。"""
    root, store, reg = _ws(tmp_path)
    # ① 覆盖守卫的拒信：真调一次（`out_path` 指到一份既有的、不是任何 documents 行的文件）。
    _statement(store)
    (root / "notes").mkdir(parents=True, exist_ok=True)
    (root / "notes" / "x.md").write_text("手写的正文\n", encoding="utf-8")
    with calling_as("t-g-anchor", "G"):
        res = reg.call("doc.build_document", role="G", kind="note", title="研究手稿",
                       claims=_claims(), out_path="notes/x.md")
    assert res.ok is False and res.meta.get("kind") == "out_path_would_clobber", res.to_dict()
    message = str(res.error or "")
    assert _teaching_problems(message) == [], ("拒信还在教手写主稿", _teaching_problems(message))
    # ② `out_path` 参数的 description（模型看得到的那一格；不进 system prompt，但进工具声明）。
    spec = reg.get("doc.build_document")
    description = str(spec.params["properties"]["out_path"]["description"])
    assert _teaching_problems(description) == [], (
        "`out_path` 的 description 还在教手写主稿", _teaching_problems(description))
    # ③ 反真空：改前那两句必红（否则 _teaching_problems 是纸面通过）。
    for old in (OLD_CLOBBER, OLD_DESCRIPTION):
        assert _teaching_problems(old), f"改前的旧句仍判合格：{old!r}"
    # ④ 锚的规则串只有一处真身：目录与产出函数的缺省值对拍（`doc.build_document` 的
    #    `default_subdir`）。两处各写一份目录表就会在"搬落点"时静默分家。
    params = inspect.signature(DT.build_document).parameters
    assert params["default_subdir"].default == FT.G_MANUSCRIPT_DIR, (
        params["default_subdir"].default, FT.G_MANUSCRIPT_DIR)
    assert FT.G_MANUSCRIPT_PATH_RULES == (f"prefix:{FT.G_MANUSCRIPT_DIR}/",), (
        FT.G_MANUSCRIPT_PATH_RULES)


def test_the_g_row_is_one_row_for_the_whole_family_and_the_old_rows_survived() -> None:
    """读数：G 只多一行（路径级、不是逐文件白名单），旧落点那三行一个字没动。"""
    table = FT.RESERVED_ARTIFACT_TABLE
    g_rows = [rule for who, rule in table if who == "G"]
    assert set(FT.G_MANUSCRIPT_PATH_RULES) <= set(g_rows), g_rows
    assert len(FT.G_MANUSCRIPT_PATH_RULES) == 1, "一族一个锚，不是逐文件列白名单"
    for fam in ("f-proof", "b-proof", "e-proof"):
        assert (("G", f"prefix:reports/{fam}-")) in table, (
            f"旧落点 {fam} 那一行被搬走了 ⇒ 老盘上的稿不再按同一条判据拒")


# ---------------------------------------------------------------- f：说明面覆盖逐族
#
# HINT-TAIL（2026-11-22）：G-ANCHOR 把 `("G", "prefix:manuscripts/G/")` 加进了保留表
# （51 行），而 `fs.write` 的 `path` description（`RESERVED_PATH_HINT`）还停在「四族」
# ⇒ 说明面比表少一族。下面这几条把「说明面逐族覆盖」钉住：期望值从表现算（不写死族名），
# 反真空逐族各发一次。


def _producer_barred_families() -> dict[str, str]:
    """`{族: 说明面必须点到的锚}` —— 只收「产出角色自己也不可手写」的族（现算）。

    期望值全部从表现算，不在这里写死族名 / 角色名：

    - 四族的目录取自 `manuscriptfamily.DIR_OF`（目录的唯一真身），产出角色 = 目录第二段；
    - 「产出角色自己也不可手写」= 拿该族的规范名当路径真探一次保留表
      （`_reserved_artifact_rule(规范名, 产出角色)` 不是 `None`）—— 探的是表，不是注释。
      `e-num` 因此不在里面：`manuscripts/E/e-num-*` 是 E 的草稿正控（判据 b 的既有口径），
      产出者本人可写；
    - G 的论文正文不是 `manuscriptfamily` 的四族之一（它是 `documents` 的渲染产物）：
      锚是 `G_MANUSCRIPT_DIR`，产出角色 G，同一条探法。
    """
    from agentflow import manuscriptfamily as MF

    out: dict[str, str] = {}
    for fam, directory in MF.DIR_OF.items():
        role = directory.split("/")[1]
        token = MF.FAMILIES[fam].prefix
        probe = f"{directory}/{token}000001.md"
        if FT._reserved_artifact_rule(probe, role) is not None:
            out[fam] = token
    probe = f"{FT.G_MANUSCRIPT_DIR}/000000.md"
    if FT._reserved_artifact_rule(probe, "G") is not None:
        out["g-manuscript"] = f"{FT.G_MANUSCRIPT_DIR}/"
    return out


def _hint_coverage_problems(hint: str, cases: dict[str, str] | None = None) -> list[str]:
    """说明面的逐族覆盖缺口（空清单 = 每一族都点到了）。"""
    cases = _producer_barred_families() if cases is None else cases
    return [f"{fam}：`path` 说明没点 {token!r}" for fam, token in cases.items()
            if token not in hint]


def test_f_the_path_hint_covers_every_family_the_producer_itself_cannot_write() -> None:
    """f：`path` 说明逐族覆盖（缺一族 ⇒ 必红）。

    为什么钉在说明面上：保留表是判据（改行为由 `a` / `d` 抓），而 `path` 的 description
    是读工具面的人唯一看得到的那份族名单（`summary` 只留一句指路）。G-ANCHOR 补了
    `("G", "prefix:manuscripts/G/")` 那一行而说明面还停在「四族」⇒ 读的人会漏。
    """
    cases = _producer_barred_families()
    assert set(cases) >= {"f-proof", "b-proof", "e-proof", "g-manuscript"}, (
        f"族读数变了（现在是 {sorted(cases)}）⇒ 先确认表，再改这条判据的期望")
    problems = _hint_coverage_problems(FT.RESERVED_PATH_HINT, cases)
    assert problems == [], (
        "保留表里这些族的产出者自己也写不了，但 `path` 说明没点到它们", problems)


def test_f2_each_family_missing_from_the_hint_turns_it_red() -> None:
    """f2（反真空）：从说明里删掉任一族 ⇒ f 必须红（逐族各发一次）。"""
    cases = _producer_barred_families()
    for fam, token in cases.items():
        stripped = FT.RESERVED_PATH_HINT.replace(token, "")
        assert stripped != FT.RESERVED_PATH_HINT, (
            f"{fam} 的锚 {token!r} 不在说明里 ⇒ 这条反真空在核空气")
        problems = _hint_coverage_problems(stripped, cases)
        assert any(fam in problem for problem in problems), (
            f"删掉 {fam} 之后说明面仍判覆盖 ⇒ 这一族没有被判据读到", problems)


def test_g_the_live_path_description_is_the_hint(tmp_path: pathlib.Path) -> None:
    """g：装配后 `fs.write` 的 `path` description 就是 `RESERVED_PATH_HINT`。

    补充「进不进摘要」的证据面：参数 description 进的是工具声明（这里从 registry
    读回），不进 system prompt（`agent_prompts.tools_lines` 只印 summary 与参数键名），
    所以改这一格不动十一格摘要、也不抬 `PROMPT_VERSION`。
    """
    _root, _store, reg = _ws(tmp_path)
    spec = reg.get("fs.write")
    desc = str(spec.params["properties"]["path"]["description"])
    assert desc == FT.RESERVED_PATH_HINT, desc
    assert f"{FT.G_MANUSCRIPT_DIR}/" in desc, desc
