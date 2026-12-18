# -*- coding: utf-8 -*-
"""L5：论文末尾固定 AI / agentflow 使用声明 —— 自动生成、两条 `\\input`、幂等、判断档非词表。

业主 2026-12-18 需求：论文必须声明「采用 agentflow 智能体系统、由 AI 辅助完成」，且不得出现
「本论文由人类撰写 / 证明是人类手写的」这类不实作者身份表述；H 要有一条“判断档”
（不是禁用词表、不加扫描类/新 finding kind）。

落点（见 `temp/audit20261218/L5.md` §3–§4、`L6.md` §4–§6）：
- `papermapping.write_appendix` → 落 `out/package/ai-disclosure.tex`（固定中英常量，
  `render_ai_disclosure`），并让 `appendix_input_patch` 同时补
  `\\input{mapping-appendix}`、`\\input{ai-disclosure}`（mapping 在前、声明在后；幂等、
  注释自愈、无 `\\end{document}` 追加末尾）；
- `specs/h.py` 新增独立判断档 bullet（不是 A/B/C 三组之一，不用 `banned_words`/G5，不新增
  `review.scan` kind、不新增 `FINDING_KINDS`）；
- `specs/g.py` 加 G 的预防文案（声明不手写、不写不实作者身份、允许「人类研究者提供研究指导」）。

判据（含反真空）：
| # | 判据 | 反真空 |
|---|---|---|
| a | `write_package` 自动落 `ai-disclosure.tex`、补两条 `\\input`（mapping→ai） | 把 ai 那行摘掉 ⇒ 本文件判据红 |
| b | 幂等；注释/删文件后自愈 | 二次调用改字节 / 不补回 ⇒ 红 |
| c | 无 `\\end{document}` 追加末尾；中英语言跟正文 | 缺行 / 混语言 ⇒ 红 |
| d | H 判断档在 policy 与渲染面；不是词表（SCAN_KINDS/FINDING_KINDS 仍 7） | 摘掉 bullet ⇒ 红 |
| e | G 预防文案在 policy 与渲染面 | 摘掉 ⇒ 红 |
"""
from __future__ import annotations

import json
import pathlib
import re

import pytest

from agentflow import agent_prompts as AP
from agentflow import papermapping as PM
from agentflow import schema as S
from agentflow import texaudit as TEX
from agentflow.specs import g as G
from agentflow.specs import h as H
from agentflow.tools import build_registry


def _main_tex(chinese: bool = False) -> str:
    body = ("本文研究一个组合问题，并给出完整证明。" * 12) if chinese else "A theorem is proved here."
    return (
        "\\documentclass{article}\n\\begin{document}\n"
        "\\begin{theorem}\\label{thm:main}\n" + body + "\n\\end{theorem}\n"
        "\\end{document}\n"
    )


def _row() -> PM.Row:
    return PM.Row(kind="theorem", label="thm:main", env_no=1,
                  ledger_id="stmt:000004", proof_no=1, file="main.tex")


def _pkg(tmp_path: pathlib.Path, *, chinese: bool = False,
         end_document: bool = True) -> tuple[pathlib.Path, pathlib.Path]:
    root = tmp_path
    pkg = root / "out" / "package"
    pkg.mkdir(parents=True, exist_ok=True)
    tex = _main_tex(chinese)
    if not end_document:
        tex = tex.replace("\\end{document}\n", "")
    (pkg / "main.tex").write_text(tex, encoding="utf-8")
    return root, pkg


def _active(text: str, needle: str) -> int:
    return sum(1 for line in text.splitlines()
               if needle in line and not line.lstrip().startswith("%"))


def _disclosure_problems(main: str, ai_path: pathlib.Path) -> list[str]:
    """声明与两条 `\\input` 的判据（a 的本体；反真空也靠它）。"""
    out: list[str] = []
    if not ai_path.is_file():
        out.append("ai-disclosure.tex 没落盘")
    if _active(main, PM.AI_DISCLOSURE_INPUT) != 1:
        out.append(f"main.tex 里真 \\input{{ai-disclosure}} 不是 1 条")
    if _active(main, PM.APPENDIX_INPUT) != 1:
        out.append("main.tex 里真 \\input{mapping-appendix} 不是 1 条")
    if "\\input{proof-manuscripts}" in main or "Proof manuscripts" in main:
        out.append("旧第二张表 proof-manuscripts 又回来了")
    a = main.find(PM.APPENDIX_INPUT)
    b = main.find(PM.AI_DISCLOSURE_INPUT)
    end = main.rfind("\\end{document}")
    if a >= 0 and b >= 0 and not (a < b < (end if end >= 0 else len(main))):
        out.append("两条 input 顺序不对（应为 mapping-appendix → ai-disclosure → \\end{document}）")
    if ai_path.is_file():
        text = ai_path.read_text(encoding="utf-8")
        if "\\documentclass" in text or "\\label" in text:
            out.append("声明片段里有 \\documentclass / \\label")
    return out


# ==================================================================== a
def test_a_write_package_auto_generates_the_disclosure_and_both_inputs(
        tmp_path: pathlib.Path) -> None:
    root, pkg = _pkg(tmp_path)
    out = PM.write_package(root, [_row()])
    assert len(out) == 3, "write_package 的返回形状不变（仍是 json/md/appendix 三元组）"
    main = (pkg / "main.tex").read_text(encoding="utf-8")
    ai = pkg / PM.AI_DISCLOSURE_FILE_NAME
    assert _disclosure_problems(main, ai) == [], _disclosure_problems(main, ai)
    text = ai.read_text(encoding="utf-8")
    assert text.startswith(PM.AI_DISCLOSURE_BEGIN)
    assert "\\section*{Acknowledgment: use of AI and the agentflow system}" in text
    assert "agentflow" in text and "assistance of AI" in text
    assert "Human researchers provided research guidance" in text
    assert PM._cjk_count(text) == 0, "英文论文的声明里不许有 CJK"
    # 反真空：把 ai input 摘掉 / 删掉文件 ⇒ 判据必红
    assert _disclosure_problems(main.replace(PM.AI_DISCLOSURE_INPUT, ""), ai) != []
    assert _disclosure_problems(main, pkg / "no-such-disclosure.tex") != []


# ==================================================================== b
def test_b_idempotent_and_self_heals_a_commented_or_deleted_disclosure(
        tmp_path: pathlib.Path) -> None:
    root, pkg = _pkg(tmp_path)
    PM.write_package(root, [_row()])
    main_path = pkg / "main.tex"
    ai = pkg / PM.AI_DISCLOSURE_FILE_NAME
    first_main, first_ai = main_path.read_bytes(), ai.read_bytes()

    PM.write_package(root, [_row()])
    assert main_path.read_bytes() == first_main, "二次 write_package 改了 main.tex 字节（不幂等）"
    assert ai.read_bytes() == first_ai
    assert _active(main_path.read_text(encoding="utf-8"), PM.AI_DISCLOSURE_INPUT) == 1

    text = main_path.read_text(encoding="utf-8").replace(
        PM.AI_DISCLOSURE_INPUT, "% " + PM.AI_DISCLOSURE_INPUT, 1)
    main_path.write_text(text, encoding="utf-8")
    ai.unlink()
    PM.write_package(root, [_row()])
    healed = main_path.read_text(encoding="utf-8")
    assert _disclosure_problems(healed, ai) == [], _disclosure_problems(healed, ai)
    assert ai.read_bytes() == first_ai
    assert "% " + PM.AI_DISCLOSURE_INPUT in healed, "被注释的原行应保留（不静默删）"


# ==================================================================== c
def test_c_no_end_document_appends_and_language_follows_the_paper(
        tmp_path: pathlib.Path) -> None:
    root, pkg = _pkg(tmp_path / "half", end_document=False)
    PM.write_package(root, [_row()])
    main = (pkg / "main.tex").read_text(encoding="utf-8")
    assert _active(main, PM.APPENDIX_INPUT) == 1 and _active(main, PM.AI_DISCLOSURE_INPUT) == 1
    # 两条都追加到末尾（没有 \end{document} 锚）；顺序仍是 appendix → ai
    assert main.rstrip().endswith(PM.AI_DISCLOSURE_INPUT), main[-200:]
    assert main.index(PM.APPENDIX_INPUT) < main.index(PM.AI_DISCLOSURE_INPUT)

    # 中文论文 ⇒ 中文声明
    root_zh, pkg_zh = _pkg(tmp_path / "zh", chinese=True)
    PM.write_package(root_zh, [_row()])
    zh = (pkg_zh / PM.AI_DISCLOSURE_FILE_NAME).read_text(encoding="utf-8")
    assert "\\section*{致谢：AI 与 agentflow 智能体系统的使用}" in zh
    assert "agentflow" in zh and "AI 辅助" in zh and "人类研究者提供了研究指导" in zh


# ==================================================================== d
def test_d_h_has_a_judgment_dimension_not_a_wordlist() -> None:
    policy = "\n".join(str(s) for s in H.SPEC.brief.policy)
    bullet = next((s for s in H.SPEC.brief.policy if "作者身份与 AI 声明" in str(s)), "")
    assert bullet, "H 的 policy 里没有「作者身份与 AI 声明」判断档"
    text = str(bullet)
    for need in ("判断档，不是词表", "本条不属 A / B / C 三组", "ai-disclosure",
                 "review.record_finding", "overclaim", "合理表述",
                 "由人类提供研究指导", "人类研究者给出方向", "没查成",
                 "不按 B③ 过程词", "不算 C① 换序"):
        assert need in text, f"H 判断档缺锚点：{need!r}"
    assert "不要用 `banned_words` / G5" in text and "不要加扫描类" in text
    # 非词表/非机械：七类扫描与七个 finding kind 一个不增
    assert len(TEX.SCAN_KINDS) == 7, TEX.SCAN_KINDS
    assert len(S.FINDING_KINDS) == 7, S.FINDING_KINDS
    assert "overclaim" in S.FINDING_KINDS
    # 反真空：把这一条从 policy 摘掉 ⇒ 锚点消失
    assert "判断档，不是词表" not in policy.replace(text, "", 1)


# ==================================================================== e
def test_e_g_has_the_ai_disclosure_prevention_text() -> None:
    policy = "\n".join(str(s) for s in G.SPEC.brief.policy)
    for need in ("AI / agentflow 声明由框架自动生成", "不要手写", "ai-disclosure",
                 "不实的作者身份", "人类研究者提供研究指导"):
        assert need in policy, f"G 的 policy 缺 AI 声明预防锚点：{need!r}"
    assert "proof-manuscripts" not in policy and "Proof manuscripts" not in policy
    # 反真空：摘掉那一条（按标题切掉）⇒ 锚点消失
    bullet = next(s for s in G.SPEC.brief.policy if "AI / agentflow 声明由框架自动生成" in str(s))
    assert "不要手写" not in policy.replace(str(bullet), "", 1)
    # 渲染面真的带到了（不是只躺在源码里）
    reg = build_registry().registry
    gtext = AP.system_prompt("G", registry=reg)
    htext = AP.system_prompt("H", registry=reg)
    assert "AI / agentflow 声明由框架自动生成" in gtext and "ai-disclosure" in gtext
    assert "作者身份与 AI 声明" in htext and "判断档，不是词表" in htext


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
