# -*- coding: utf-8 -*-
"""L6 单表整合：论文尾部只留一张 `mapping-appendix` 表＋一段短说明，＋L5 固定 AI 声明。

旧设计（2026-12-02 起）有两个同型渲染器：`render_appendix`（6 列 Output Mapping）与
`render_proof_manuscripts`（3 列 Proof manuscripts）。后者 5/5 行与前者逐字重复，并带来
`app.tex` label 前缀、Overfull、两表互相打架等 finding。2026-12-18 业主裁定按最新设计
整合、不兼容旧工作区：

- 只保留 `mapping-appendix.tex` 一张表（`doc.write_mapping` → `write_appendix`）；
- 说明段改成读者向短说明（≤600 字符；保留 `(unread)` 与「空格≠验过」两条语义）；
- `proof-manuscripts` 的渲染/写盘/工具/教法整套删除；
- 论文末尾另落固定 `ai-disclosure.tex` 并由 `appendix_input_patch` 同时补两条 `\\input`
  （见 `test_ai_disclosure_in_paper.py`）。

判据（含反真空）：
| # | 判据 | 反真空 |
|---|---|---|
| a | 单表是六列定宽；说明段 ≤600 字符且保留两条语义 | 塞回旧长说明 / 删 `(unread)` ⇒ 红 |
| b | 第二渲染器与 `doc.proof_manuscripts_table` 工具都不存在 | 名字回来 ⇒ 红 |
| c | G 的 policy 只说唯一 `mapping-appendix`，不再教 Proof manuscripts；带 AI 声明预防 | 回灌旧教法 ⇒ 红 |
| d | `write_appendix` 落一张表＋一份声明，不产出 proof-manuscripts | 产出第二份表 ⇒ 红 |
| e | 幂等；注释/删文件后自愈；缺 `\\end{document}` 追加末尾 | 旧行为被摘 ⇒ 红 |
| f | 两条 `\\input` 的顺序（mapping → ai）与只缺一条时的补法 | 顺序倒 / 漏一条 ⇒ 红 |
| g | 固定 AI 声明中英两版、无 `\\documentclass` / `\\label` | 英文版漏 CJK ⇒ 红 |
| h | H 的 policy 有「作者身份与 AI 声明」判断档（不是词表、不加扫描类/新 kind） | 摘掉新条 ⇒ 红（`test_ai_disclosure_in_paper.py` 亦守） |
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

APPENDIX_COLUMNS = ["Env", "Label", "Ledger row", "V sign-off", "Proof", "File"]
_OLD_NOTE_SENTENCE = "This paragraph itself is written by the renderer in the language of the paper"


def _note_problems(note: str, lang: str = "en") -> list[str]:
    """短说明判据：≤600 字符、读者向、保留 `(unread)` 与「空格≠验过」。"""
    out: list[str] = []
    if len(note) > 600:
        out.append(f"note 有 {len(note)} 字符，越过 600 的短说明上限")
    for bad in ("do not hand-copy", "This paragraph itself is written", "render\\_appendix",
                "render\\_proof\\_manuscripts", "不许手抄", "不许混语言"):
        if bad in note:
            out.append(f"说明里还有写给模型的制作指令：{bad!r}")
    if lang == "en":
        for need in ("rendered from \\texttt{MAPPING.json}", "``(unread)''", "never folded",
                     "An empty cell is not a verification"):
            if need not in note:
                out.append(f"英文说明缺读者语义：{need!r}")
    else:
        for need in ("MAPPING.json", "未读到", "绝不折成", "绝不等于这一行验过"):
            if need not in note:
                out.append(f"中文说明缺读者语义：{need!r}")
    return out


def _single_table_problems(policy_text: str) -> list[str]:
    """G 教法只能是「唯一 mapping-appendix 表＋AI 声明」，不能再有第二张表。"""
    out: list[str] = []
    for bad in ("doc.proof_manuscripts_table", "proof-manuscripts", "Proof manuscripts",
                "render\\_proof\\_manuscripts"):
        if bad in policy_text:
            out.append(f"G 的 policy 还留着旧第二张表的教法：{bad!r}")
    for need in ("mapping-appendix", "ai-disclosure", "不要手写", "人类研究者提供研究指导",
                 "不实的作者身份"):
        if need not in policy_text:
            out.append(f"G 的 policy 缺单表/AI 声明预防的锚点：{need!r}")
    return out


def _row(**kw) -> PM.Row:
    base = dict(kind="theorem", label="thm:main", env_no=1,
                ledger_id="stmt:000004", proof_no=1, file="main.tex")
    base.update(kw)
    return PM.Row(**base)


def _make_pkg(root: pathlib.Path) -> tuple[pathlib.Path, pathlib.Path]:
    """最小论文包：main.tex（一个 theorem 环境）＋ MAPPING.json（一行）。"""
    pkg = root / "out" / "package"
    pkg.mkdir(parents=True, exist_ok=True)
    (pkg / "main.tex").write_text(
        "\\documentclass{article}\n"
        "\\begin{document}\n"
        "\\begin{theorem}\\label{thm:main}\n"
        "A theorem.\n"
        "\\end{theorem}\n"
        "\\end{document}\n", encoding="utf-8")
    row = {"kind": "theorem", "label": "thm:main", "env_no": 1,
           "ledger_id": "stmt:000004", "proof_no": 1, "file": "main.tex"}
    (pkg / "MAPPING.json").write_text(json.dumps({"rows": [row]}), encoding="utf-8")
    return root, pkg


def _active(text: str, needle: str) -> int:
    """真会被排版的行数（注释掉的行不算）。"""
    return sum(1 for line in text.splitlines()
               if needle in line and not line.lstrip().startswith("%"))


# ==================================================================== a
def test_a_the_single_appendix_table_is_six_columns_and_the_note_is_short() -> None:
    text = PM.render_appendix([_row()], language="en")
    assert "\\begin{tabular}" in text and text.count("\\begin{tabular}") == 1, text
    header_line = next(line for line in text.splitlines()
                       if line.startswith("Env & Label & Ledger row"))
    header = [c.strip() for c in header_line.removesuffix(" \\\\").split(" & ")]
    assert header == APPENDIX_COLUMNS, header
    assert text.count("p{") == len(PM.APPENDIX_COLUMN_WIDTHS) == 6
    assert sum(PM.APPENDIX_COLUMN_WIDTHS) <= 0.94, PM.APPENDIX_COLUMN_WIDTHS
    en = str(PM._APPENDIX_TEXT[PM.PAPER_LANGUAGE_EN]["note"])
    zh = str(PM._APPENDIX_TEXT[PM.PAPER_LANGUAGE_ZH]["note"])
    assert _note_problems(en, "en") == [], _note_problems(en, "en")
    assert _note_problems(zh, "zh") == [], _note_problems(zh, "zh")
    assert len(en) <= 600 and len(zh) <= 600, (len(en), len(zh))


def test_a2_old_long_note_or_missing_unread_turns_red() -> None:
    en = str(PM._APPENDIX_TEXT[PM.PAPER_LANGUAGE_EN]["note"])
    assert _note_problems(en + " " + _OLD_NOTE_SENTENCE) != [], "旧长说明/制作指令没被判红"
    assert _note_problems(en.replace("``(unread)''", "``unread''")) != [], "删 (unread) 没被判红"
    assert _note_problems(en.replace("An empty cell is not a verification", "")) != []


# ==================================================================== b
def test_b_no_second_renderer_or_proof_manuscripts_tool_exists() -> None:
    for name in ("render_proof_manuscripts", "write_proof_manuscripts",
                 "proof_manuscripts_input_patch", "proof_manuscripts_rows",
                 "PROOF_MANUSCRIPTS_FILE_NAME", "PROOF_MANUSCRIPTS_INPUT", "PROOF_TABLE_KINDS"):
        assert not hasattr(PM, name), f"第二渲染器残留：{name}"
    reg = build_registry().registry
    names = list(reg.names())
    assert "doc.proof_manuscripts_table" not in names, [n for n in names if "proof" in n]
    assert "doc.write_mapping" in names
    assert not any("proof_manuscripts_table" in n for n in names)


# ==================================================================== c
def test_c_g_policy_teaches_one_table_and_ai_prevention_only() -> None:
    text = "\n".join(str(s) for s in G.SPEC.brief.policy)
    assert _single_table_problems(text) == [], _single_table_problems(text)
    assert "proof-manuscripts" not in text and "Proof manuscripts" not in text
    # 反真空：回灌旧的第二张表教法 ⇒ 必红
    assert _single_table_problems(text + "\n再调 `doc.proof_manuscripts_table` 出附录") != []


# ==================================================================== d
def test_d_write_appendix_writes_one_table_one_disclosure_and_no_proof_table(
        tmp_path: pathlib.Path) -> None:
    root, pkg = _make_pkg(tmp_path)
    frag = PM.write_appendix(root)
    assert frag == pkg / PM.APPENDIX_FILE_NAME
    names = {p.name for p in pkg.iterdir()}
    assert "mapping-appendix.tex" in names
    assert PM.AI_DISCLOSURE_FILE_NAME in names
    assert "proof-manuscripts.tex" not in names and "proof-manuscripts" not in " ".join(names)
    appendix = (pkg / PM.APPENDIX_FILE_NAME).read_text(encoding="utf-8")
    assert appendix.count("\\begin{tabular}") == 1
    assert "Proof manuscripts" not in appendix and "proof-manuscripts" not in appendix
    main = (pkg / "main.tex").read_text(encoding="utf-8")
    assert _active(main, PM.APPENDIX_INPUT) == 1, main
    assert _active(main, PM.AI_DISCLOSURE_INPUT) == 1, main
    assert main.index(PM.APPENDIX_INPUT) < main.index(PM.AI_DISCLOSURE_INPUT), main
    assert main.index(PM.AI_DISCLOSURE_INPUT) < main.index("\\end{document}"), main
    assert "proof-manuscripts" not in main


# ==================================================================== e
def test_e_write_appendix_is_idempotent_and_self_heals(tmp_path: pathlib.Path) -> None:
    root, pkg = _make_pkg(tmp_path)
    PM.write_appendix(root)
    main = pkg / "main.tex"
    ai = pkg / PM.AI_DISCLOSURE_FILE_NAME
    first_main = main.read_bytes()
    first_ai = ai.read_bytes()
    first_app = (pkg / PM.APPENDIX_FILE_NAME).read_bytes()
    PM.write_appendix(root)
    assert main.read_bytes() == first_main, "二次调用改了 main.tex 字节（不幂等）"
    assert ai.read_bytes() == first_ai
    assert (pkg / PM.APPENDIX_FILE_NAME).read_bytes() == first_app
    assert _active(main.read_text(encoding="utf-8"), PM.AI_DISCLOSURE_INPUT) == 1

    # 注释掉声明并删掉文件 ⇒ 再调 write_appendix 必须把真行补回、把文件重生成
    text = main.read_text(encoding="utf-8").replace(
        PM.AI_DISCLOSURE_INPUT, "% " + PM.AI_DISCLOSURE_INPUT, 1)
    main.write_text(text, encoding="utf-8")
    ai.unlink()
    PM.write_appendix(root)
    healed = main.read_text(encoding="utf-8")
    assert _active(healed, PM.AI_DISCLOSURE_INPUT) == 1, healed
    assert ai.is_file() and ai.read_bytes() == first_ai

    # 注释掉 mapping-appendix ⇒ 自愈后仍保持「附录在前、声明在后」
    text = healed.replace(PM.APPENDIX_INPUT, "% " + PM.APPENDIX_INPUT, 1)
    main.write_text(text, encoding="utf-8")
    PM.write_appendix(root)
    healed2 = main.read_text(encoding="utf-8")
    assert _active(healed2, PM.APPENDIX_INPUT) == 1, healed2
    assert _active(healed2, PM.AI_DISCLOSURE_INPUT) == 1, healed2
    assert healed2.index(PM.APPENDIX_INPUT) < healed2.index(PM.AI_DISCLOSURE_INPUT), healed2


# ==================================================================== f
def test_f_patch_orders_both_inputs_and_handles_missing_end_document() -> None:
    body = "\\documentclass{article}\n\\begin{document}\nText.\n"
    patched = PM.appendix_input_patch(body + "\\end{document}\n")
    assert patched == (body + PM.APPENDIX_INPUT + "\n" + PM.AI_DISCLOSURE_INPUT
                       + "\n\\end{document}\n"), patched
    assert PM.appendix_input_patch(patched) is None
    # 只缺哪条补哪条
    only_map = body + PM.APPENDIX_INPUT + "\n\\end{document}\n"
    assert PM.appendix_input_patch(only_map) == patched
    only_ai = body + PM.AI_DISCLOSURE_INPUT + "\n\\end{document}\n"
    assert PM.appendix_input_patch(only_ai) == patched
    # 注释的不算：仍补一条真的
    commented = body + "% " + PM.AI_DISCLOSURE_INPUT + "\n" + PM.APPENDIX_INPUT + "\n\\end{document}\n"
    got = PM.appendix_input_patch(commented)
    assert _active(got, PM.AI_DISCLOSURE_INPUT) == 1, got
    # 没有 \end{document}：追加到末尾
    half = PM.appendix_input_patch("half\n")
    assert half == "half\n" + PM.APPENDIX_INPUT + "\n" + PM.AI_DISCLOSURE_INPUT + "\n", half
    assert _active(half, PM.APPENDIX_INPUT) == 1
    assert _active(half, PM.AI_DISCLOSURE_INPUT) == 1


# ==================================================================== g
def test_g_ai_disclosure_is_a_fixed_bilingual_fragment(tmp_path: pathlib.Path) -> None:
    en = PM.render_ai_disclosure(language="en")
    zh = PM.render_ai_disclosure(language="zh")
    for text in (en, zh):
        assert "\\documentclass" not in text
        assert "\\label" not in text
        assert text.startswith(PM.AI_DISCLOSURE_BEGIN)
        assert text.rstrip().endswith(PM.AI_DISCLOSURE_END)
        assert "\\section*{" in text
    assert "\\section*{Acknowledgment: use of AI and the agentflow system}" in en
    assert "agentflow" in en and "assistance of AI" in en
    assert "Human researchers provided research guidance" in en
    assert PM._cjk_count(en) == 0, "英文论文的声明里不许有 CJK"
    assert "\\section*{致谢：AI 与 agentflow 智能体系统的使用}" in zh
    assert "agentflow" in zh and "AI 辅助" in zh and "人类研究者提供了研究指导" in zh
    # 语言跟正文走：英文包 ⇒ 英文；中文草稿 ⇒ 中文
    root, _pkg = _make_pkg(tmp_path)
    assert PM.render_ai_disclosure(project_root=root) == en
    assert PM.paper_language_of_text("\\documentclass{article}\\begin{document}Hello.\\end{document}") == "en"
    assert PM.paper_language_of_text("\\documentclass{article}\\begin{document}" + "中" * 60 + "\\end{document}") == "zh"


# ==================================================================== h
def test_h_policy_has_the_author_identity_and_ai_disclosure_judgment_dimension() -> None:
    policy = "\n".join(str(s) for s in H.SPEC.brief.policy)
    for need in ("作者身份与 AI 声明", "判断档，不是词表", "本条不属 A / B / C 三组",
                 "ai-disclosure", "review.record_finding", "overclaim", "合理表述",
                 "由人类提供研究指导", "人类研究者给出方向", "没查成"):
        assert need in policy, f"H 的 policy 缺作者身份/AI 声明判断档的锚点：{need!r}"
    assert "banned_words" in policy and "不要用 `banned_words` / G5" in policy
    # 不是词表/扫描类：七类扫描与七个 finding kind 都不增
    assert len(TEX.SCAN_KINDS) == 7, TEX.SCAN_KINDS
    assert len(S.FINDING_KINDS) == 7, S.FINDING_KINDS
    assert "overclaim" in S.FINDING_KINDS
    # 反真空：删掉这一条（按标题切掉）⇒ 锚点必缺
    bullet = next(s for s in H.SPEC.brief.policy if "作者身份与 AI 声明" in str(s))
    stripped = policy.replace(str(bullet), "", 1)
    assert "判断档，不是词表" not in stripped


# ==================================================================== i
def test_i_rendered_g_and_h_prompts_carry_the_new_surfaces() -> None:
    reg = build_registry().registry
    gtext = AP.system_prompt("G", registry=reg)
    htext = AP.system_prompt("H", registry=reg)
    assert "proof-manuscripts" not in gtext and "Proof manuscripts" not in gtext
    assert "proof_manuscripts_table" not in gtext
    assert "mapping-appendix" in gtext and "ai-disclosure" in gtext
    assert "作者身份与 AI 声明" in htext and "判断档，不是词表" in htext
    assert "ai-disclosure" in htext


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
