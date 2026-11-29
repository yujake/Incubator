# -*- coding: utf-8 -*-
"""判据（第 ④ 条）：`fs.write` / `fs.edit` 的保留面与 `RESERVED_ARTIFACT_TABLE` 同源。

## 现场（2026-11-22 TOOLFACE-CLEAN 之后）

工具面的渲染真身是 `toolface.face_text`（能力 / 场景 / 例 / 代码四段）。`fs.write` 的
summary 只剩一句「证明稿 / 研究稿的拒写面按你的角色，见 path」；逐角色 × 逐族的矩阵
住在两个写口共用的 `path` 参数说明（`RESERVED_PATH_HINT`）里。D 的内容闸口径
（`D_PROOF_BODY_RULE`）住在正文拒信（`D_PROOF_BODY_MESSAGE`）与 D 的角色说明
（`specs/d.py` 的 policy）里 —— 这是路名搬家，不是判据放宽：判据跟着真身走，仍然
「读两处 + 调真工具」，只是「两处」换成了今天真正承载教法的那两处。

## 判据

| 判据 | 它要证明的事 |
|---|---|
| 正控（表 ↔ 说明面） | 两个写口的 `path` 说明是同一份 `RESERVED_PATH_HINT`；四族逐名且计作「四族」，A/B 四族全拒、E/G/L 前三族、`manuscripts/E/e-num-*` 只有 E、D 的另拒面、G 的正文锚都在；这些说法与表的实际判定一致 |
| 反真空一 | 改前那句（`RESEARCH.md` 对 F/D/M 拒写）/ 「这三族」/ 少了某一族 / 少了 G 锚 ⇒ 必红 |
| 反真空二 | 表漂了（G 的正文锚被摘、E 的 e-num 正控被表拦掉）而说明面没跟 ⇒ 必红 |
| 内容闸逐案 | `D_PROOF_BODY_RULE` 只有一处（拒信逐字读它），D 的角色说明教同一条例外；`_d_proof_body_refusal` 与真工具逐案与它一致 |

这一组只读两处 + 调真工具，零模型、只落一个临时工作区。
"""
from __future__ import annotations

import hashlib
import pathlib
import re
import sys
from typing import Sequence

import pytest

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow import agent_prompts as AP
from agentflow import manuscriptfamily as MF
from agentflow.conductor import calling_as
from agentflow.store import Store
from agentflow.tools import build_registry
from agentflow.tools import fs_tools as FT

#: 受控码（与保留表同一档）。
KIND = "reserved_framework_artifact"

#: 工具面矩阵里的四族（`path` 说明按这四族读；G 的论文正文另有一行锚）。
#: 这里是族名（`manuscriptfamily` 的键），说明面里的写法是族名 + `-`。
FAMILIES = ("f-proof", "b-proof", "e-proof", "e-num")

#: 走查 D8 的旧句（逐字；反真空一用）。
OLD_WRITE_SUMMARY = (
    "写文本文件（原子落盘；默认不覆盖已有文件）。reports/ 下框架产物（`f-proof-*` / "
    "`RESEARCH.md` / `*-research.md`）对 F / D / M 拒写（reserved_framework_artifact），"
    "改走各自的渲染动作。")


def claimed_roles(table: Sequence[tuple[str, str]], *,
                  shapes: Sequence[str]) -> list[str]:
    """从保留表现算"这些形状对哪些角色拒写"（只取具体角色行；`*` / `@` 不是角色面）。"""
    out = set()
    for role, rule in table:
        if role in ("*", "@"):
            continue
        for shape in shapes:
            if rule == shape:
                out.add(role)
    return sorted(out)


def _canonical(family: str) -> str:
    """一族手稿的规范落点（目录取自 `manuscriptfamily.dir_of` 这个唯一真身）。"""
    return f"{MF.dir_of(family)}/{family}-000001.md"


def reserved_face_problems(hint: str,
                           table: Sequence[tuple[str, str]]) -> list[str]:
    """`RESERVED_PATH_HINT` 与保留表/实现是否说同一件事（空清单 = 一致）。

    期望值的两半都从真身现算，不在这里写死角色名：
    - 表那一半：族的落点取自 `manuscriptfamily.dir_of`，`_reserved_artifact_rule`
      是保留表 + 落点闸的唯一判定入口；
    - 说明面那一半：读的是 `path` 说明里今天真写着的那几句（summary 只剩指针）。
    """
    out: list[str] = []
    text = str(hint or "")

    # ---- 四族：逐名 + 计数
    for fam in FAMILIES:
        if f"`{fam}-`" not in text:
            out.append(f"`path` 说明没点名 {fam + '-'!r} 这一族（保留表里有它）")
    if "四族" not in text:
        out.append("`path` 说明没把保留面写成「四族」—— 逐名但不计数，"
                   "读起来仍像可以随便挑一族")
    if "这三族" in text:
        out.append("`path` 说明还在说「这三族」—— 矩阵少算一族")
    if "保留面（`reserved_framework_artifact`）" not in text:
        out.append("`path` 说明没把这一档写成 `reserved_framework_artifact`"
                   "（与表的受控码分家）")

    # ---- 说明面声称的三档角色面（缺一句，读的人就不知道该拒谁）
    for anchor, why in (
        ("四族全拒", "逐角色矩阵：A/B/D/F/G/L/M 四族全拒"),
        ("E 拒", "E 的那三族（`e-num-` 是它自己的族）"),
        ("只有 E 自己能写", "`manuscripts/E/e-num-*` 只有 E 自己能写"),
        ("D 另拒", "D 的另拒面"),
    ):
        if anchor not in text:
            out.append(f"`path` 说明没写 {anchor!r}（{why}）")

    # ---- 表 → 说明面（说明面说的每一档都拿表的判定核一次）
    for role in ("A", "B"):
        for fam in FAMILIES:
            if FT._reserved_artifact_rule(_canonical(fam), role) is None:
                out.append(f"表/实现里 {role} 不再拒 {_canonical(fam)}，"
                           "而说明面仍写「对 A/B 一律拒」")
    if FT._reserved_artifact_rule("manuscripts/E/e-num-000001.md", "E") is not None:
        out.append("表/实现把 E 自己的 `manuscripts/E/e-num-*` 也拒了，"
                   "而说明面写「只有 E 自己能写」")
    if not any(role == "G" and rule in FT.G_MANUSCRIPT_PATH_RULES
               for role, rule in table):
        out.append("表里没有 G 的论文正文锚 —— 说明面的 G 那一句失去对象")
    if f"{FT.G_MANUSCRIPT_DIR}/" not in text:
        out.append(f"`path` 说明没点名 G 的论文正文目录 "
                   f"{FT.G_MANUSCRIPT_DIR + '/'!r}（G 自己也不许手写）")
    if "不许手写" not in text:
        out.append("`path` 说明没写「G 的正文自己也不许手写」—— G 锚只剩目录名")

    # ---- 旧错说法必须消失（D8 那一句 / 三族）
    if re.search(r"RESEARCH\.md[^。；]{0,40}对 F ?/ ?D ?/ ?M ?拒写", text):
        out.append("说明面把 `RESEARCH.md` 说成对 F/D/M 拒写（旧说法）")
    if "`RESEARCH.md` / `*-research.md`）对" in text:
        out.append("说明面还是旧句：`RESEARCH.md` 与 `*-research.md` 并列算拒写")
    return out


def content_rule_problems(rule: str, message: str, d_face: str) -> list[str]:
    """内容闸口径的单源判据：拒信逐字读它，D 的角色说明教同一条例外。

    改前的形态（2026-11-05 D3）是 summary 说"照拒"、实现对"引用 F 的稿"放行。
    2026-11-22 之后 summary 不再承担这一格，教法搬到 D 的角色说明（`specs/d.py`）
    与正文拒信里：所以判据也跟过去，但仍然三处对齐 —— 口径句本身、拒信、D 的面。
    """
    out: list[str] = []
    body = str(message or "")
    face = str(d_face or "")
    if rule not in body:
        out.append("正文拒信没逐字读同一处口径句（`D_PROOF_BODY_RULE`）")
    if "任何路径" not in str(rule):
        out.append("口径句不再说「任何路径」—— 内容闸又不按目录了")
    for needle, why in (
        ("`## 证明`", "没写「## 证明」这一档"),
        ("只许是引用/转载", "没写例外（只许引用/转载 F 的稿）"),
        ("manuscripts/F/f-proof-", "没点名 F 稿的落点"),
        ("sha256", "没写 sha256 这一种引用方式"),
        ("盘上的", "没写「点名盘上的」—— 盘上不存在的稿不算引用"),
        ("reserved_framework_artifact", "没写受控码"),
    ):
        if needle not in face:
            out.append(f"D 的角色说明{why}")
    return out


def _registry(tmp_path: pathlib.Path):
    store = Store(tmp_path / "ws")
    store.init()
    return build_registry(store=store, workspace_root=tmp_path / "ws").registry


def test_the_two_summaries_and_the_table_say_the_same_thing(
        tmp_path: pathlib.Path) -> None:
    """正控：两个写口的说明面与 `RESERVED_ARTIFACT_TABLE` 逐格一致。

    先把表读数本身钉住（否则"两处一致"可能一致在空集上）：证明稿形状对 D/F/M 拒、
    `*-research.md` 对 D/M 拒、`RESEARCH.md` 只有 M 拒（D 那一行已按 2026-11-04 裁定
    删掉，D 的研究手稿是既有交付物）、G 的论文正文有一行锚。
    """
    table = FT.RESERVED_ARTIFACT_TABLE
    # 2026-11-23（PERM-MATRIX-FIX）：`f-proof-` 这两条形状不再只对 D/F/M 拒 —— 名字级族锚
    # 按 `PRODUCER_OF_FAMILY` 生成之后，除产出角色 F 之外每个"按角色分行"的角色都有一行
    # （A/B 走 `manuscript:*` 名字档，不在这一批里）。期望值从同一个常量现读，不另抄一份。
    assert set(claimed_roles(table, shapes=("prefix:f-proof-", "suffix:-proof.md"))) == set(
        FT.FAMILY_NAME_RULE_ROLES), "表读数变了 ⇒ 下面那几条『从表现算』的期望值也跟着变"
    assert claimed_roles(table, shapes=("suffix:-research.md",)) == ["D", "M"]
    assert not any(role == "D" and "RESEARCH" in rule for role, rule in table), (
        "表里又出现了 D 的 `RESEARCH` 行 —— 先确认这是裁定要的，再同步说明面")
    assert ("G", f"prefix:{FT.G_MANUSCRIPT_DIR}/") in table, (
        "G 的论文正文锚不在了 —— 说明面那一句会失去对象")

    reg = _registry(tmp_path)
    write, edit = reg.get("fs.write"), reg.get("fs.edit")
    hints = []
    for spec in (write, edit):
        hints.append(str((spec.params.get("properties") or {})
                         .get("path", {}).get("description") or ""))
    # ④ 两个写口共用同一份矩阵（不抄第二份）。
    assert hints[0] == hints[1] == FT.RESERVED_PATH_HINT, (
        "两个写口的 `path` 说明不是同一份 `RESERVED_PATH_HINT`（说明面各写一份）")
    # summary 只剩指针：它必须把读的人送到矩阵所在的那一格。
    assert re.search(r"见\s*`?path`?", str(write.summary)), write.summary
    problems = reserved_face_problems(FT.RESERVED_PATH_HINT, table)
    assert problems == [], ("`path` 说明与保留表对不上", problems)

    # ---- 行为面：说明面的三句主张各调一次真工具（说法与判定不许分家）
    for role in ("A", "B"):
        for fam in FAMILIES:
            with calling_as(f"t-rule-{role}", role):
                got = reg.call("fs.write", role=role, path=_canonical(fam),
                               content="x", overwrite=True)
            assert got.ok is False, (role, fam, "四族全拒被放宽")
            assert got.meta.get("kind") == KIND, (role, fam, got.meta)
    # E 写自己的 e-num 是草稿正控（说明面「只有 E 自己能写」的另一半）。
    with calling_as("t-rule-e", "E"):
        mine = reg.call("fs.write", role="E", path="manuscripts/E/e-num-000001.md",
                        content="x", overwrite=True)
    assert mine.ok is True, ("E 自己的数值草稿被误伤", mine.error)
    # D 拒 `f-proof-*`（任何路径上都是这一族），但能写自己的研究手稿。
    with calling_as("t-rule-d", "D"):
        d_proof = reg.call("fs.write", role="D", path="manuscripts/D/f-proof-000002.md",
                           content="x", overwrite=True)
        d_research = reg.call("fs.write", role="D", path="manuscripts/D/RESEARCH.md",
                              content="# 研究手稿\n\n## 成果概述\n\n收录 F 侧成果。\n",
                              overwrite=True)
    assert d_proof.ok is False and d_proof.meta.get("kind") == KIND, d_proof
    assert d_research.ok is True, ("D 的研究手稿被当成保留面", d_research.error)
    # G 的论文正文：G 自己手写也拒（G-ANCHOR）。
    with calling_as("t-rule-g", "G"):
        g_doc = reg.call("fs.write", role="G", path=f"{FT.G_MANUSCRIPT_DIR}/000001.md",
                         content="# 论文\n", overwrite=True)
    assert g_doc.ok is False and g_doc.meta.get("kind") == KIND, g_doc


def test_the_old_sentence_is_red(tmp_path: pathlib.Path) -> None:
    """反真空一：改前那句（`RESEARCH.md` 对 F/D/M 拒写）与各种残缺面 ⇒ 必红。"""
    table = FT.RESERVED_ARTIFACT_TABLE
    problems = reserved_face_problems(OLD_WRITE_SUMMARY, table)
    assert problems, "旧句仍被判一致 ⇒ 判据对说明面那一半是真空"
    assert any("旧" in p or "RESEARCH.md" in p for p in problems), (
        "旧句红的地方不是「RESEARCH.md 对 D 拒写」那一格", problems)

    # 把旧说法塞回一份今天的说明面 ⇒ 同样红（说明面不许两头都占）。
    reopened = FT.RESERVED_PATH_HINT + "（`RESEARCH.md` 对 F / D / M 拒写）"
    assert reserved_face_problems(reopened, table), (
        "把「RESEARCH.md 对 F / D / M 拒写」塞回去仍判一致 ⇒ 反真空失效")

    # 每一族被删 ⇒ 红（逐族各发一次：只数名字、不看是哪几族会漏）。
    for fam in FAMILIES:
        token = f"`{fam}-`"
        assert token in FT.RESERVED_PATH_HINT, (fam, "夹具前提：说明里有这一族")
        assert reserved_face_problems(
            FT.RESERVED_PATH_HINT.replace(token, ""), table), (
            f"删掉 {fam} 仍判一致 ⇒ 那一族没有被判据读到")

    # G 的正文锚被删 ⇒ 红（目录或「不许手写」任一处）。
    assert reserved_face_problems(
        FT.RESERVED_PATH_HINT.replace(f"{FT.G_MANUSCRIPT_DIR}/", ""), table)
    assert reserved_face_problems(
        FT.RESERVED_PATH_HINT.replace("不许手写", ""), table)

    # 改回「三族」/ 出现「这三族」⇒ 红。
    assert reserved_face_problems(
        FT.RESERVED_PATH_HINT.replace("四族", "三族"), table)
    assert reserved_face_problems(FT.RESERVED_PATH_HINT + "这三族", table)


def test_table_drift_is_red(tmp_path: pathlib.Path,
                            monkeypatch: pytest.MonkeyPatch) -> None:
    """反真空二：表变了而说明面没跟 ⇒ 必红（两个方向各一发）。

    ① 表里摘掉 G 的论文正文锚（G 重新变成"自己也能手写"）；
    ② 表里把 E 自己的 `manuscripts/E/e-num-*` 也拦掉（E 的草稿正控被表吃掉）。
    这两条都是"说明面那句话变成假的"，而说明面本身一个字没改 —— 红的必须来自
    表 ↔ 说明面的比对，不是来自说明面的字面。`_reserved_artifact_rule` 读的是模块级
    那张表，所以这里用 monkeypatch 改表（打桩点与产品读的是同一处）。
    """
    table = tuple(FT.RESERVED_ARTIFACT_TABLE)
    live = FT.RESERVED_PATH_HINT

    without_g = tuple(row for row in table
                      if not (row[0] == "G"
                              and row[1] in FT.G_MANUSCRIPT_PATH_RULES))
    assert len(without_g) == len(table) - len(FT.G_MANUSCRIPT_PATH_RULES), (
        "摘 G 的正文锚时摘错了行 ⇒ 打桩点在核一个空集")
    monkeypatch.setattr(FT, "RESERVED_ARTIFACT_TABLE", without_g, raising=True)
    assert reserved_face_problems(live, without_g), (
        "表里摘掉 G 的正文锚、说明面仍说 G 不许手写，却判一致 ⇒ 表那一半是真空")
    monkeypatch.undo()

    e_barred = table + (("E", f"prefix:{MF.dir_of('e-num')}/e-num-"),)
    monkeypatch.setattr(FT, "RESERVED_ARTIFACT_TABLE", e_barred, raising=True)
    assert FT._reserved_artifact_rule("manuscripts/E/e-num-000001.md", "E") is not None, (
        "夹具前提：打桩后的表真的把 E 自己的 e-num 拦住了")
    assert reserved_face_problems(live, e_barred), (
        "表里把 E 自己的 e-num 也拦了、说明面仍说「只有 E 自己能写」，"
        "却判一致 ⇒ 表那一半是真空")


def test_the_summary_and_the_content_gate_agree_case_by_case(
        tmp_path: pathlib.Path) -> None:
    """同源（D3）：内容闸的口径句、拒信与 D 的角色说明逐案对齐。

    读的同一处事实是 `FT.D_PROOF_BODY_RULE`（`D_PROOF_BODY_MESSAGE` 逐字拼它，
    `specs/d.py` 的 policy 教同一条例外）。每一案同时核三处：① 口径句在不在拒信
    与 D 的角色说明里；② 直接调内容闸 `_d_proof_body_refusal` 的结论；③ 经 registry
    的真工具结论。改前 summary 说"照拒"而实现对"引用 F 的稿"放行 ⇒ D3 就是这一格；
    2026-11-22 之后这一格从 summary 搬到 D 的角色说明，判据跟着搬，强度不变。
    """
    root = tmp_path / "ws"
    store = Store(root)
    store.init()
    reg = build_registry(store=store, workspace_root=root).registry

    # 盘上落一份 F 的证明稿（框架那一侧写的，直接落盘绕过 fs 闸）。
    f_rel = "manuscripts/F/f-proof-000001.md"
    target = root / f_rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("# F 的证明手稿\n\n## 证明\n\n1. 由定义直接得到。\n", encoding="utf-8")
    f_sha = hashlib.sha256(target.read_bytes()).hexdigest()

    plain = "# 研究手稿\n\n## 成果概述\n\n收录 F 侧成果。\n"
    own = "# 随手记\n\n## 证明\n\n1. 我自己写完了。\n"
    with_cite = plain + f"\n## 证明\n\n（转载 F 的 `{f_rel}`，sha256={f_sha}）\n"
    with_sha = plain + f"\n## 证明\n\n（转载 F 的稿，sha256={f_sha}）\n"
    with_air = plain + "\n## 证明\n\n（引用 `manuscripts/F/f-proof-999999.md`）\n"
    with_heading_idea = plain + "\n## 证明思路\n\n先引 `stmt:000000`。\n"

    cases = [
        ("notes/x.md", own, True),
        # 旧落点也仍然走内容闸：落点闸排在内容闸之后（更具体的拒信先说话），
        # 所以 `reports/x.md` 上这一条读到的还是 CONTENT 那一档（见下一条断言）。
        ("reports/x.md", own, True),
        ("out/proofs/x.md", own, True),
        # 2026-11-22（B2b-1）：D 的研究手稿可写的那几格跟到新落点 `manuscripts/D/`
        # （`reports/` 退役）。被内容闸拒的那几格（`with_air`）也一起跟过去 ——
        # 它测的是"引用一份不存在的 F 稿不算引用"，与落在哪个目录无关。
        ("manuscripts/D/RESEARCH.md", with_cite, False),
        ("manuscripts/D/RESEARCH.md", with_sha, False),
        ("manuscripts/D/RESEARCH.md", with_air, True),
        ("manuscripts/D/RESEARCH.md", plain, False),
        ("manuscripts/D/RESEARCH.md", with_heading_idea, False),
    ]

    # ① 口径句只有一处：拒信逐字读它；D 的角色说明教同一条例外（不是另写一份）。
    rule = FT.D_PROOF_BODY_RULE
    message = FT.D_PROOF_BODY_MESSAGE.format(path="x")
    d_face = AP.system_prompt("D", registry=reg, task="审计用任务（判据）",
                              workspace_root=str(root))
    problems = content_rule_problems(rule, message, d_face)
    assert problems == [], problems
    # 反真空：删掉口径句 / 把例外改成"可以随便写" ⇒ 同一条判据必须红。
    assert content_rule_problems(rule, message.replace(rule, ""), d_face), (
        "把 RULE 从拒信里删掉却没红 ⇒ 单源判据没在看那一格")
    assert content_rule_problems(
        rule, message, d_face.replace("只许是引用/转载", "可以随便写")), (
        "把 D 面里的例外改成『可以随便写』却没红 ⇒ 「教的是同一条例外」是纸面通过")

    for rel, body, refused in cases:
        direct = FT._d_proof_body_refusal(rel, "D", body, root)
        assert (direct is not None) is refused, (rel, "直调内容闸的结论与期望不符", direct)
        with calling_as("t-probe-rule", "D"):
            res = reg.call("fs.write", role="D", path=rel, content=body, overwrite=True)
        assert (res.ok is False) is refused, (rel, body[:40], res)
        if refused:
            assert res.meta.get("kind") == KIND, (rel, res.meta)
