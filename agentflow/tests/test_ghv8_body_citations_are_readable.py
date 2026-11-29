# -*- coding: utf-8 -*-
"""GHV8-8 判据：正文里的台账记号对读侧可见（`\\allowbreak` 形态 / 六位号不截断）。

## 现场（`temp/ghv8/REPORT.md` ①1.6，本路复算在 `temp/fixghv8/`）

G 在真机正文里的写法是 `\\texttt{stmt:\\allowbreak000037}`（`projects/ode-cdc` 的
`out/package/main.tex`，9 条台账记号全是这一形态）。`\\allowbreak` 在排版里不占宽度，
但在字符流里正好夹在前缀与数字之间 ⇒ 三处读侧全部看不见：

```text
textutil.find_citations(真稿)                     → []
closing.paper_ledger_reading(真稿).result_citations → []
papermapping.paper_citations(真稿) 的正文贡献       → 0（那 7 条全来自 documents.claims）
```

`closing.paper_ledger_reading` 还另有一个错：它自己那条 `re.findall(r"(\\d{3,4})")`
把六位号截成四位（`stmt:000037` → `stmt:0000`，一个不存在的号）。

## 这一组守什么

| 判据 | 造什么 | 期望 |
|---|---|---|
| b1 | `\\texttt{stmt:\\allowbreak000037}` / `\\allowbreak{}` 变体 | `find_citations` 抽出 1 条、`code="000037"`（六位完整） |
| b2 | 负控：把抹零宽宏那一步换成恒等函数 | b1 的 `\\allowbreak` 形态必须变 0 条（红是那一步给的） |
| b3 | 收紧：`stmt:` 后跟五位号 / 未知前缀 / `\\label{exp:scan}` | 都不算台账引用（不许放宽成"任意文本都算"） |
| b4 | 真稿形态：记号全在 `Computational evidence` 一节 | `citation_count` 从 0 变 5、`check_citations` 是五条六位号 |
| b5 | `Main results` 节里写 `stmt:\\allowbreak000037` | `result_citations == ["stmt:000037"]`（不是 `stmt:0000`，不是 `[]`） |
| b6 | 同一份正文走 `papermapping.paper_citations` | 正文侧贡献非 0（另一个读侧也看得见） |

判据只落 `tmp_path`，不碰 `projects/*`。
"""
from __future__ import annotations

import pathlib
import sys

_SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from agentflow import closing as C
from agentflow import papercompile as PC
from agentflow import papermapping as PM
from agentflow import textutil as T


def _project(tmp_path: pathlib.Path, tex: str) -> pathlib.Path:
    """把一份正文摆到 `<root>/out/package/main.tex`，返回项目根。"""
    root = tmp_path / "p"
    (PC.package_dir(root)).mkdir(parents=True, exist_ok=True)
    (PC.package_dir(root) / PC.TEX_NAME).write_text(tex, encoding="utf-8", newline="\n")
    return root


def _pairs(found: list[dict]) -> list[tuple[str, str]]:
    return [(g["prefix"], g["code"]) for g in found]


# ================================================================ b1 抽取


def test_b1_allowbreak_tokens_are_extracted_with_six_full_digits() -> None:
    """b1：`\\texttt{stmt:\\allowbreak000037}` 与 `\\allowbreak{}` 变体都抽得到、号是六位。"""
    for text in (r"\texttt{stmt:\allowbreak000037}",
                 r"\texttt{stmt:\allowbreak{}000037}",
                 r"\texttt{stmt:\allowbreak 000037}"):
        got = T.find_citations(text)
        assert len(got) == 1, (text, got)
        assert got[0]["prefix"] == "stmt" and got[0]["code"] == "000037", (text, got)
        assert len(got[0]["code"]) == 6, ("六位号被截断了", text, got)
    # 裸写（没有零宽宏）照样认
    assert _pairs(T.find_citations(r"\texttt{stmt:000037}")) == [("stmt", "000037")]


# ================================================================ b2 负控


def test_b2_without_the_break_macro_step_the_reading_goes_back_to_zero(
        monkeypatch) -> None:
    """b2 反真空：把抹零宽宏换成恒等函数 ⇒ b1 的 `\\allowbreak` 形态退回 0 条。"""
    assert len(T.find_citations(r"\texttt{stmt:\allowbreak000037}")) == 1, "前提"
    monkeypatch.setattr(T, "_strip_tex_break_macros", lambda s: s)
    assert T.find_citations(r"\texttt{stmt:\allowbreak000037}") == [], (
        "摘掉那一步之后还能抽到 ⇒ b1 的红不是它给的，抽取另有一条路")
    # 但裸写不依赖那一步（不许把整条抽取判死）
    assert _pairs(T.find_citations(r"\texttt{stmt:000037}")) == [("stmt", "000037")]


# ================================================================ b3 收紧：不许放宽


def test_b3_only_ledger_shaped_tokens_count(tmp_path: pathlib.Path) -> None:
    """b3：只认台账形态（`stmt:` / `exp:` / `rel:` + 四位旧号或六位新号），其余都不算。"""
    assert T.find_citations(r"随便写点 \allowbreak 什么都没有") == []
    assert T.find_citations(r"\texttt{stmt:\allowbreak}") == []
    assert T.find_citations(r"prefix:\allowbreak000037") == []   # 未知前缀

    tex = ("\\documentclass{article}\n\\begin{document}\n"
           "\\section{Main results}\n"
           "五位号 \\texttt{stmt:\\allowbreak00037}、未知前缀 \\texttt{thm:123456}、"
           "标签名 \\label{exp:scan}、格式说明 \\texttt{prefix:number}。\n"
           "\\end{document}\n")
    reading = C.paper_ledger_reading(_project(tmp_path, tex))
    assert reading["citation_count"] == 0, (
        "这四样都不是台账引用：放宽成「任意文本都算」会让反真空失效", reading)
    assert reading["result_citations"] == [] and reading["check_citations"] == [], reading


# ================================================================ b4 真稿形态


def test_b4_the_real_manuscript_shape_is_readable(tmp_path: pathlib.Path) -> None:
    """b4：真稿形态（记号全在 `Computational evidence` 一节）⇒ 读数从 0 变 5 条六位号。

    注意 `result_citations` 在这里仍是 `[]`，原因不是抽取，而是 T3 口径把节名含
    `evidence` 的那一节算「核查章节」（`PAPER_CHECK_SECTION_WORDS`）—— 真稿的 9 条记号
    （2 `stmt:` + 3 `rel:` + 4 `lit:`）全部落在这一节里，而 `lit:` 不承载本轮结果
    （`PAPER_LEDGER_PREFIXES` 只有 stmt/exp/rel）⇒ 5 条记到 `check_citations`。
    这条判据钉的是"抽取不再假阴性"，不是要改那一格的章节口径。
    """
    tex = ("\\documentclass{article}\n\\begin{document}\n"
           "\\section{Main results}\n"
           "We prove the two results of this paper.\n"
           "\\section{Computational evidence}\n"
           "\\texttt{stmt:\\allowbreak000037} and \\texttt{stmt:\\allowbreak000038}; "
           "\\texttt{rel:\\allowbreak000022}, \\texttt{rel:\\allowbreak000023}, "
           "\\texttt{rel:\\allowbreak000024}; literature "
           "\\texttt{lit:\\allowbreak000001}.\n"
           "\\end{document}\n")
    reading = C.paper_ledger_reading(_project(tmp_path, tex))
    assert reading["citation_count"] == 5, reading
    assert reading["check_citations"] == [
        "rel:000022", "rel:000023", "rel:000024", "stmt:000037", "stmt:000038"], reading
    assert all(len(c.split(":")[1]) == 6 for c in reading["check_citations"]), reading
    assert reading["result_citations"] == [], (
        "这一条钉的是 T3 的章节口径：真稿的记号全在证据节里，不是抽取丢了", reading)


# ================================================================ b5 结果节里六位号不截断


def test_b5_result_section_citations_keep_all_six_digits(tmp_path: pathlib.Path) -> None:
    """b5：`Main results` 节里的 `stmt:\\allowbreak000037` ⇒ `result_citations` 非空且六位完整。"""
    tex = ("\\documentclass{article}\n\\begin{document}\n"
           "\\section{Main results}\n"
           "By \\texttt{stmt:\\allowbreak000037} and \\texttt{exp:\\allowbreak{}000001} "
           "we obtain the bound.\n"
           "\\section{Computational evidence}\n"
           "See \\texttt{rel:\\allowbreak000022}.\n"
           "\\end{document}\n")
    reading = C.paper_ledger_reading(_project(tmp_path, tex))
    assert reading["result_citations"] == ["exp:000001", "stmt:000037"], (
        "六位号被截成四位时这里会是 ['exp:0000', 'stmt:0000']", reading)
    assert reading["check_citations"] == ["rel:000022"], reading
    assert reading["citation_count"] == 3, reading
    # 反向钉死截断：结果里不许出现四位号
    assert not any(len(c.split(":")[1]) == 4 for c in reading["result_citations"]), reading


# ================================================================ b6 另一个读侧


def test_b6_papermapping_sees_the_body_tokens_too(tmp_path: pathlib.Path) -> None:
    """b6：`papermapping.paper_citations` 的正文侧也看得见 —— 不只 `textutil` 一个调用点。"""
    tex = ("\\documentclass{article}\n\\begin{document}\n"
           "By \\texttt{stmt:\\allowbreak000037} we get it.\n"
           "\\end{document}\n")
    root = _project(tmp_path, tex)
    got = PM.paper_citations(root)
    from_body = [g for g in got if g.get("source") == "paper source"]
    assert _pairs(from_body) == [("stmt", "000037")], (
        "正文贡献仍是 0 ⇒ 这一处读侧没被修到", got)
    assert from_body[0]["code"] == "000037", from_body[0]
